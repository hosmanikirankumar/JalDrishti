#!/usr/bin/env python3
"""
JalDrishti — Generic Raw-to-BigQuery Loader
============================================
Reads raw JSON objects from GCS for all sources (USGS + 5 Phase 2 sources),
parses per field_map and unit_conversion in their YAML configs,
deduplicates, and loads into jaldrishti.raw_observations.
"""

import hashlib
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from google.cloud import bigquery, storage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("jaldrishti.ingestion.load_all_to_bigquery")

# ── Environment ───────────────────────────────────────────────────────────────
GCS_BUCKET = os.environ.get("GCS_BUCKET", "jaldrishti-raw-newproject-491717")
BQ_PROJECT = os.environ.get("BQ_PROJECT", "newproject-491717")
BQ_DATASET = os.environ.get("BQ_DATASET", "jaldrishti")
CONFIG_DIR = Path(os.environ.get("CONFIG_DIR", "sources"))
FETCH_DATE = os.environ.get(
    "FETCH_DATE", datetime.now(timezone.utc).strftime("%Y-%m-%d")
)


# ── Config Loaders ────────────────────────────────────────────────────────────

def load_source_configs() -> dict[str, dict]:
    configs = {}
    for yaml_path in CONFIG_DIR.glob("*.yaml"):
        if yaml_path.name == "reference_thresholds.yaml":
            continue
        try:
            with open(yaml_path) as f:
                cfg = yaml.safe_load(f)
            if "source_id" in cfg:
                configs[cfg["source_id"]] = cfg
        except Exception as e:
            log.warning(f"Error loading {yaml_path}: {e}")
    return configs


def get_nested(data: Any, dotpath: str) -> Any:
    """Resolve a dotpath like 'sourceInfo.siteCode[0].value' into a value."""
    if not dotpath:
        return None
    parts = dotpath.replace("]", "").replace("[", ".").split(".")
    val = data
    for part in parts:
        if part.isdigit():
            val = val[int(part)]
        elif isinstance(val, dict):
            val = val.get(part)
        else:
            return None
    return val


# ── Parse Functions ───────────────────────────────────────────────────────────

def normalize_timestamp(val: str) -> str:
    if not val:
        return None
    val = str(val).strip()
    if len(val) == 10: # YYYY-MM-DD
        return f"{val}T00:00:00Z"
    return val


def parse_record(rec: dict, source_id: str, config: dict, fetched_at: str, raw_payload_hash: str) -> list[dict]:
    """Parse a single record based on source_id and config mapping."""
    fm = config.get("field_map", {})
    param_names = config.get("parameter_names", {})
    unit_conv = config.get("unit_conversion", {})

    station_id = get_nested(rec, fm.get("station_id", "")) or rec.get("station_id")
    observed_at = get_nested(rec, fm.get("observed_at", "")) or rec.get("observed_at")
    if not station_id or not observed_at:
        return []

    # Flatten nested timestamp if it came back as a dict or object
    if isinstance(observed_at, dict):
        observed_at = observed_at.get("value") or observed_at.get("date")

    observed_at = normalize_timestamp(observed_at)
    rows = []


    # India-WRIS CWC Reservoirs
    if source_id == "india_wris_reservoirs":
        # Extract level
        level_ft = get_nested(rec, fm.get("reservoir_level_ft", "")) or rec.get("current_level_ft")
        if level_ft is not None:
            try:
                level_m = float(level_ft) * unit_conv.get("ft_to_m", 0.3048)
                rows.append({
                    "source_id": source_id, "station_id": str(station_id),
                    "parameter": "reservoir_level_m", "value": level_m, "unit": "m",
                    "observed_at": str(observed_at), "fetched_at": fetched_at,
                    "is_interpolated": False, "suspect": False, "raw_payload_hash": raw_payload_hash
                })
            except (ValueError, TypeError):
                pass
        
        # Extract storage
        storage_tmc = get_nested(rec, fm.get("storage_tmc", "")) or rec.get("current_storage_tmc")
        if storage_tmc is not None:
            try:
                storage_mcm = float(storage_tmc) * unit_conv.get("tmc_to_mcm", 28.317)
                rows.append({
                    "source_id": source_id, "station_id": str(station_id),
                    "parameter": "reservoir_storage_tmc", "value": float(storage_tmc), "unit": "TMC",
                    "observed_at": str(observed_at), "fetched_at": fetched_at,
                    "is_interpolated": False, "suspect": False, "raw_payload_hash": raw_payload_hash
                })
            except (ValueError, TypeError):
                pass

        # Extract live pct full
        live_pct = get_nested(rec, fm.get("live_storage_pct", "")) or rec.get("live_storage_pct")
        if live_pct is not None:
            try:
                rows.append({
                    "source_id": source_id, "station_id": str(station_id),
                    "parameter": "reservoir_pct_full", "value": float(live_pct), "unit": "%",
                    "observed_at": str(observed_at), "fetched_at": fetched_at,
                    "is_interpolated": False, "suspect": False, "raw_payload_hash": raw_payload_hash
                })
            except (ValueError, TypeError):
                pass

    # CGWB Groundwater
    elif source_id == "cgwb_groundwater":
        level_mbgl = get_nested(rec, fm.get("groundwater_level_mbgl", "")) or rec.get("gw_level_mbgl")
        if level_mbgl is not None:
            try:
                rows.append({
                    "source_id": source_id, "station_id": str(station_id),
                    "parameter": "groundwater_level_mbgl", "value": float(level_mbgl), "unit": "mbgl",
                    "observed_at": str(observed_at), "fetched_at": fetched_at,
                    "is_interpolated": False, "suspect": False, "raw_payload_hash": raw_payload_hash
                })
            except (ValueError, TypeError):
                pass
        
        stage_ext = get_nested(rec, fm.get("stage_of_extraction_pct", "")) or rec.get("stage_of_extraction_pct")
        if stage_ext is not None:
            try:
                rows.append({
                    "source_id": source_id, "station_id": str(station_id),
                    "parameter": "stage_of_extraction_pct", "value": float(stage_ext), "unit": "%",
                    "observed_at": str(observed_at), "fetched_at": fetched_at,
                    "is_interpolated": False, "suspect": False, "raw_payload_hash": raw_payload_hash
                })
            except (ValueError, TypeError):
                pass

    # IMD Rainfall
    elif source_id == "imd_rainfall":
        rain_mm = get_nested(rec, fm.get("rainfall_mm", "")) or rec.get("rainfall_mm") or rec.get("actual_rainfall_mm")
        if rain_mm is not None:
            try:
                rows.append({
                    "source_id": source_id, "station_id": str(station_id),
                    "parameter": "rainfall_mm", "value": float(rain_mm), "unit": "mm",
                    "observed_at": str(observed_at), "fetched_at": fetched_at,
                    "is_interpolated": False, "suspect": False, "raw_payload_hash": raw_payload_hash
                })
            except (ValueError, TypeError):
                pass

    # NOAA GHCN
    elif source_id == "noaa_ghcn":
        val_tenths = get_nested(rec, fm.get("prcp_tenths_mm", "")) or rec.get("prcp_tenths_mm") or rec.get("prcp_mm")
        if val_tenths is not None:
            try:
                # If the key is already prcp_mm, don't divide by 10. Otherwise, do.
                if "prcp_tenths_mm" in rec or "value" in rec:
                    val_mm = float(val_tenths) * unit_conv.get("prcp_tenths_to_mm", 0.1)
                else:
                    val_mm = float(val_tenths)
                qflag = get_nested(rec, fm.get("quality_flag", "")) or rec.get("quality_flag") or rec.get("qflag")
                suspect = qflag is not None and str(qflag).strip() != "" and str(qflag) != "None"
                rows.append({
                    "source_id": source_id, "station_id": str(station_id),
                    "parameter": "prcp_mm", "value": val_mm, "unit": "mm",
                    "observed_at": str(observed_at), "fetched_at": fetched_at,
                    "is_interpolated": False, "suspect": suspect, "raw_payload_hash": raw_payload_hash
                })
            except (ValueError, TypeError):
                pass

    # KSNDMC Karnataka
    elif source_id == "ksndmc_karnataka":
        rain_mm = get_nested(rec, fm.get("rainfall_mm", "")) or rec.get("rainfall_mm")
        if rain_mm is not None:
            try:
                rows.append({
                    "source_id": source_id, "station_id": str(station_id),
                    "parameter": "rainfall_mm", "value": float(rain_mm), "unit": "mm",
                    "observed_at": str(observed_at), "fetched_at": fetched_at,
                    "is_interpolated": False, "suspect": False, "raw_payload_hash": raw_payload_hash
                })
            except (ValueError, TypeError):
                pass

    return rows



# ── Pipeline Main ─────────────────────────────────────────────────────────────

def main():
    os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)

    gcs = storage.Client(project=BQ_PROJECT)
    bq = bigquery.Client(project=BQ_PROJECT)

    configs = load_source_configs()
    bucket = gcs.bucket(GCS_BUCKET)

    prefix = "raw/"
    all_blobs = list(bucket.list_blobs(prefix=prefix))
    date_blobs = [b for b in all_blobs if f"/{FETCH_DATE}/" in b.name]

    log.info(f"Loader: date={FETCH_DATE} bucket={GCS_BUCKET} blobs_found={len(date_blobs)}")

    all_rows = []
    seen = set()
    fetched_at = datetime.now(timezone.utc).isoformat()

    for blob in date_blobs:
        # Determine source_id from blob name, e.g. raw/noaa_ghcn/... -> noaa_ghcn
        parts = blob.name.split("/")
        if len(parts) < 2:
            continue
        source_id = parts[1]

        if source_id not in configs:
            if source_id == "usgs_streamflow":
                # Already handled by usgs-specific loader
                continue
            log.warning(f"No config found for source {source_id} — skipping blob {blob.name}")
            continue

        config = configs[source_id]
        raw_bytes = blob.download_as_bytes()
        raw_payload_hash = hashlib.sha256(raw_bytes).hexdigest()

        try:
            data = json.loads(raw_bytes)
        except json.JSONDecodeError as exc:
            log.error(f"JSON decode failed for {blob.name}: {exc}")
            continue

        records = data.get("records", [])
        if not records:
            log.warning(f"No records array found in {blob.name}")
            continue

        for rec in records:
            for row in parse_record(rec, source_id, config, fetched_at, raw_payload_hash):
                dedup_key = (row["source_id"], row["station_id"], row["parameter"], row["observed_at"])
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)
                all_rows.append(row)

    if not all_rows:
        log.info("No new Phase 2 rows to insert.")
        return

    table_ref = f"{BQ_PROJECT}.{BQ_DATASET}.raw_observations"
    log.info(f"Inserting {len(all_rows)} Phase 2 rows into {table_ref} ...")
    errors = bq.insert_rows_json(table_ref, all_rows)
    if errors:
        log.error(f"BigQuery insert errors: {errors}")
        raise RuntimeError(f"BQ insert failed: {errors}")

    log.info(f"Phase 2 load complete: {len(all_rows)} rows inserted.")


if __name__ == "__main__":
    main()
