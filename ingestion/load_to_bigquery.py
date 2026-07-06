#!/usr/bin/env python3
"""
JalDrishti Phase 1 — USGS Raw-to-BigQuery Loader
=================================================
Reads raw JSON objects from GCS (written by usgs_streamflow.py),
parses per field_map in sources/usgs_streamflow.yaml, deduplicates,
and loads into jaldrishti.raw_observations.

Design invariants:
  - All parsing is driven by the YAML field_map — no hardcoded JSON paths.
  - No-data sentinel values (-999999) are dropped, never inserted.
  - Deduplication on (source_id, station_id, parameter, observed_at) before insert.
  - is_interpolated=False always (USGS IV are real telemetry, not gap-filled).
  - suspect=True when qualifier != 'A' (Approved); 'P' (Provisional) is suspect.
  - Raw payload hash is preserved for lineage traceability.

Environment variables:
  GCS_BUCKET   — e.g. jaldrishti-raw-newproject-491717
  BQ_PROJECT   — e.g. newproject-491717
  BQ_DATASET   — default: jaldrishti
  CONFIG_PATH  — default: sources/usgs_streamflow.yaml
  FETCH_DATE   — default: today UTC (YYYY-MM-DD)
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

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("jaldrishti.ingestion.load_to_bigquery")

# ── Environment ───────────────────────────────────────────────────────────────
GCS_BUCKET = os.environ["GCS_BUCKET"]
BQ_PROJECT = os.environ["BQ_PROJECT"]
BQ_DATASET = os.environ.get("BQ_DATASET", "jaldrishti")
CONFIG_PATH = Path(os.environ.get("CONFIG_PATH", "sources/usgs_streamflow.yaml"))
FETCH_DATE = os.environ.get(
    "FETCH_DATE", datetime.now(timezone.utc).strftime("%Y-%m-%d")
)


# ── Config ────────────────────────────────────────────────────────────────────

def load_config(path: Path) -> dict:
    with open(path, "r") as f:
        return yaml.safe_load(f)


# ── Field-map resolver ────────────────────────────────────────────────────────

def get_nested(data: dict, dotpath: str) -> Any:
    """
    Resolve a dotpath like 'sourceInfo.siteCode[0].value' into a value.
    Handles integer array indices expressed as [N] notation.
    """
    parts = dotpath.replace("]", "").replace("[", ".").split(".")
    val = data
    for part in parts:
        if part.isdigit():
            val = val[int(part)]
        elif isinstance(val, dict):
            val = val[part]
        else:
            raise KeyError(f"Cannot traverse '{part}' on type {type(val).__name__}")
    return val


# ── TimeSeries parser ─────────────────────────────────────────────────────────

def parse_timeseries_to_rows(
    ts: dict,
    config: dict,
    fetched_at: str,
    raw_payload_hash: str,
) -> list[dict]:
    """
    Parse one USGS timeSeries element into raw_observations row(s).
    Returns an empty list if the value is the no-data sentinel or unparseable.
    """
    fm = config["field_map"]
    param_names = config.get("parameter_names", {})
    unit_conv = config.get("unit_conversion", {})

    try:
        no_data_value = float(get_nested(ts, fm["no_data_value"]))
    except (KeyError, TypeError, ValueError):
        no_data_value = -999999.0

    # ── Extract raw value — return empty if missing or sentinel ───────────────
    try:
        raw_value_str = get_nested(ts, fm["observed_value"])
        raw_value = float(raw_value_str)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        log.debug(f"Skipping timeSeries entry — no numeric value: {exc}")
        return []

    if raw_value == no_data_value:
        log.debug("Skipping timeSeries entry — no-data sentinel value")
        return []

    # ── Extract all other fields ───────────────────────────────────────────────
    try:
        station_id = str(get_nested(ts, fm["station_id"]))
        parameter_cd = str(get_nested(ts, fm["parameter_cd"]))
        unit = str(get_nested(ts, fm["unit"]))
        observed_at = str(get_nested(ts, fm["observed_at"]))
    except (KeyError, IndexError) as exc:
        log.warning(f"Skipping timeSeries entry — missing required field: {exc}")
        return []

    try:
        quality_flag = str(get_nested(ts, fm["quality_flag"]))
    except (KeyError, IndexError):
        quality_flag = "U"  # Unknown

    # ── Map parameter code to canonical name ──────────────────────────────────
    parameter = param_names.get(parameter_cd, f"usgs_{parameter_cd}")

    # ── Convert to SI ─────────────────────────────────────────────────────────
    if unit == "ft3/s":
        converted_value = raw_value * unit_conv.get("flow_cfs_to_cms", 0.0283168)
        converted_unit = "m3/s"
    elif unit == "ft":
        converted_value = raw_value * unit_conv.get("ft_to_m", 0.3048)
        converted_unit = "m"
    else:
        converted_value = raw_value
        converted_unit = unit
        log.warning(f"Unknown unit '{unit}' for station {station_id} — stored unconverted")

    # ── 'suspect' = not Approved (P=Provisional, U=Unknown, e=estimated, etc.) ─
    suspect = quality_flag not in ("A",)

    return [{
        "source_id": config["source_id"],
        "station_id": station_id,
        "parameter": parameter,
        "value": converted_value,
        "unit": converted_unit,
        "observed_at": observed_at,
        "fetched_at": fetched_at,
        "is_interpolated": False,
        "suspect": suspect,
        "raw_payload_hash": raw_payload_hash,
    }]


# ── GCS → BigQuery pipeline ───────────────────────────────────────────────────

def load_date(config: dict, fetch_date: str) -> int:
    """
    Load all raw GCS objects for fetch_date into raw_observations.
    Returns total rows inserted.
    """
    from google.cloud import bigquery, storage

    source_id = config["source_id"]
    gcs_client = storage.Client(project=BQ_PROJECT)
    bq_client = bigquery.Client(project=BQ_PROJECT)

    table_ref = f"{BQ_PROJECT}.{BQ_DATASET}.raw_observations"
    prefix = f"raw/{source_id}/"
    bucket = gcs_client.bucket(GCS_BUCKET)

    all_blobs = list(bucket.list_blobs(prefix=prefix))
    date_blobs = [b for b in all_blobs if f"/{fetch_date}/" in b.name]
    log.info(
        f"Found {len(date_blobs)} raw objects for source={source_id}, date={fetch_date}"
    )

    if not date_blobs:
        log.warning("No raw objects found for this date — nothing to load.")
        return 0

    all_rows: list[dict] = []
    seen: set[tuple] = set()  # (source_id, station_id, parameter, observed_at)
    fetched_at = datetime.now(timezone.utc).isoformat()

    for blob in date_blobs:
        raw_bytes = blob.download_as_bytes()
        raw_payload_hash = hashlib.sha256(raw_bytes).hexdigest()

        try:
            data = json.loads(raw_bytes)
        except json.JSONDecodeError as exc:
            log.error(f"JSON parse failed for {blob.name}: {exc} — skipping blob")
            continue

        time_series_list = data.get("value", {}).get("timeSeries", [])
        if not time_series_list:
            log.warning(f"Empty timeSeries in {blob.name}")
            continue

        for ts in time_series_list:
            for row in parse_timeseries_to_rows(ts, config, fetched_at, raw_payload_hash):
                dedup_key = (
                    row["source_id"],
                    row["station_id"],
                    row["parameter"],
                    row["observed_at"],
                )
                if dedup_key in seen:
                    log.debug(f"Duplicate skipped: {dedup_key}")
                    continue
                seen.add(dedup_key)
                all_rows.append(row)

    if not all_rows:
        log.warning("All timeSeries entries were no-data or duplicate — 0 rows inserted.")
        return 0

    log.info(f"Inserting {len(all_rows)} rows into {table_ref}")
    errors = bq_client.insert_rows_json(table_ref, all_rows)
    if errors:
        log.error(f"BigQuery streaming insert errors: {errors}")
        # Surface the error but don't swallow it
        raise RuntimeError(f"BigQuery insert had {len(errors)} error(s): {errors[0]}")

    log.info(f"Load complete: {len(all_rows)} rows inserted into {table_ref}")
    return len(all_rows)


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    config = load_config(CONFIG_PATH)
    log.info(
        f"Starting loader: source_id={config['source_id']}, "
        f"date={FETCH_DATE}, bucket={GCS_BUCKET}"
    )
    rows = load_date(config, FETCH_DATE)
    log.info(f"Loader finished: {rows} rows inserted for {FETCH_DATE}")


if __name__ == "__main__":
    main()
