#!/usr/bin/env python3
"""
JalDrishti Phase 1 — USGS Water Services Ingestion Job
=======================================================
Cloud Run job: fetches real-time data from the USGS NWIS Instantaneous Values API.

Design invariants (real-data-only policy, TRD §15):
  - All config is driven by sources/usgs_streamflow.yaml — no hardcoded URLs/params.
  - Raw payload is written verbatim to GCS; no transformation happens here.
  - Every run (success OR failure) is logged to jaldrishti.ingestion_lineage.
  - Idempotency: re-running for an already-fetched GCS window is a no-op.
  - On 429/5xx: exponential backoff (base 2 s, max 5 attempts) before logging FAILED.

Environment variables (never hardcoded):
  GCS_BUCKET   — e.g. jaldrishti-raw-newproject-491717
  BQ_PROJECT   — e.g. newproject-491717
  BQ_DATASET   — default: jaldrishti
  CONFIG_PATH  — default: sources/usgs_streamflow.yaml
"""

import hashlib
import json
import logging
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import requests
import yaml

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("jaldrishti.ingestion.usgs")

# ── Environment (never hardcoded) ────────────────────────────────────────────
GCS_BUCKET = os.environ["GCS_BUCKET"]
BQ_PROJECT = os.environ["BQ_PROJECT"]
BQ_DATASET = os.environ.get("BQ_DATASET", "jaldrishti")
CONFIG_PATH = Path(os.environ.get("CONFIG_PATH", "sources/usgs_streamflow.yaml"))

# ── Retry constants (TRD §4: base 2s, max 5 retries) ─────────────────────────
MAX_RETRIES = 5
BACKOFF_BASE_S = 2
RETRY_STATUS_CODES = {429, 500, 502, 503, 504}


# ── Config ────────────────────────────────────────────────────────────────────

def load_config(path: Path) -> dict:
    with open(path, "r") as f:
        cfg = yaml.safe_load(f)
    assert "source_id" in cfg, "Config missing source_id"
    assert "base_url" in cfg, "Config missing base_url"
    assert "station_ids" in cfg, "Config missing station_ids"
    return cfg


# ── HTTP with exponential backoff ─────────────────────────────────────────────

def get_with_backoff(url: str, params: dict) -> requests.Response:
    """
    GET request with exponential backoff on HTTP 429/5xx.
    Raises on non-retriable errors or after MAX_RETRIES exhausted.
    Never silently returns empty/fake data on failure.
    """
    last_exc = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, params=params, timeout=30)
            if resp.status_code in RETRY_STATUS_CODES:
                wait_s = BACKOFF_BASE_S ** attempt
                log.warning(
                    f"HTTP {resp.status_code} on attempt {attempt}/{MAX_RETRIES}; "
                    f"retrying in {wait_s}s"
                )
                time.sleep(wait_s)
                continue
            resp.raise_for_status()
            return resp
        except requests.exceptions.RequestException as exc:
            last_exc = exc
            if attempt == MAX_RETRIES:
                break
            wait_s = BACKOFF_BASE_S ** attempt
            log.warning(f"Request error (attempt {attempt}/{MAX_RETRIES}): {exc}; retrying in {wait_s}s")
            time.sleep(wait_s)
    raise RuntimeError(
        f"All {MAX_RETRIES} attempts failed for {url}. Last error: {last_exc}"
    )


# ── GCS helpers ───────────────────────────────────────────────────────────────

def _gcs_client():
    from google.cloud import storage
    return storage.Client(project=BQ_PROJECT)


def gcs_object_exists(client, bucket_name: str, blob_name: str) -> bool:
    return client.bucket(bucket_name).blob(blob_name).exists()


def write_raw_to_gcs(client, bucket_name: str, blob_name: str, raw_bytes: bytes) -> str:
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(blob_name)
    blob.upload_from_string(raw_bytes, content_type="application/json")
    return f"gs://{bucket_name}/{blob_name}"


# ── BigQuery helpers ──────────────────────────────────────────────────────────

def _bq_client():
    from google.cloud import bigquery
    return bigquery.Client(project=BQ_PROJECT)


def write_lineage_row(bq_client, row: dict):
    table_ref = f"{BQ_PROJECT}.{BQ_DATASET}.ingestion_lineage"
    errors = bq_client.insert_rows_json(table_ref, [row])
    if errors:
        # Log but don't raise — a lineage write failure must not mask the real ingestion status
        log.error(f"ingestion_lineage insert errors: {errors}")


# ── Per-station fetch ─────────────────────────────────────────────────────────

def fetch_station(
    config: dict,
    station_id: str,
    gcs_client,
    bq_client,
) -> dict:
    """
    Fetch one USGS station, write raw payload to GCS, log to ingestion_lineage.
    Returns a summary dict with status, blob path, and SHA-256 hash.
    """
    run_id = str(uuid.uuid4())
    now_utc = datetime.now(timezone.utc)
    fetch_date = now_utc.strftime("%Y-%m-%d")
    fetch_timestamp = now_utc.strftime("%Y%m%dT%H%M%SZ")
    run_started_at = now_utc.isoformat()

    blob_name = config["gcs_path_template"].format(
        station_id=station_id,
        fetch_date=fetch_date,
        fetch_timestamp=fetch_timestamp,
    )

    # ── Idempotency check (TRD §4) ────────────────────────────────────────────
    # Re-runs within the same fetch_timestamp window are no-ops.
    if gcs_object_exists(gcs_client, GCS_BUCKET, blob_name):
        log.info(f"[{station_id}] Already fetched for this window; skipping (blob={blob_name})")
        return {"station_id": station_id, "status": "SKIPPED", "blob": blob_name}

    # Base lineage row — will be updated before writing
    lineage = {
        "run_id": run_id,
        "source_id": config["source_id"],
        "window_start": run_started_at,
        "window_end": None,
        "status": "FAILED",
        "rows_ingested": 0,
        "error_message": None,
        "run_started_at": run_started_at,
        "run_finished_at": None,
    }

    try:
        # ── Build request from config (no hardcoded params) ───────────────────
        params = {**config.get("params", {}), "sites": station_id}
        url = config["base_url"]
        log.info(f"[{station_id}] GET {url} params={params}")

        resp = get_with_backoff(url, params)
        raw_bytes = resp.content
        payload_hash = hashlib.sha256(raw_bytes).hexdigest()

        # ── Validate response shape ───────────────────────────────────────────
        data = resp.json()
        time_series = data.get("value", {}).get("timeSeries", [])
        if not time_series:
            raise ValueError(
                f"USGS returned empty timeSeries for station {station_id}. "
                "This may be a transient gap — logging as MISSING, not FAILED."
            )

        # ── Write raw payload verbatim to GCS ─────────────────────────────────
        gcs_uri = write_raw_to_gcs(gcs_client, GCS_BUCKET, blob_name, raw_bytes)
        log.info(
            f"[{station_id}] Written to {gcs_uri} | "
            f"SHA-256: {payload_hash[:12]}... | timeSeries count: {len(time_series)}"
        )

        finished = datetime.now(timezone.utc).isoformat()
        lineage.update({
            "status": "SUCCESS",
            "rows_ingested": len(time_series),
            "window_end": finished,
            "run_finished_at": finished,
        })
        write_lineage_row(bq_client, lineage)

        return {
            "station_id": station_id,
            "status": "SUCCESS",
            "blob": blob_name,
            "gcs_uri": gcs_uri,
            "sha256": payload_hash,
            "timeseries_count": len(time_series),
        }

    except ValueError as exc:
        # Empty timeSeries = MISSING (gap in real telemetry, not an error)
        finished = datetime.now(timezone.utc).isoformat()
        lineage.update({
            "status": "MISSING",
            "error_message": str(exc)[:1024],
            "window_end": finished,
            "run_finished_at": finished,
        })
        write_lineage_row(bq_client, lineage)
        log.warning(f"[{station_id}] {exc}")
        return {"station_id": station_id, "status": "MISSING", "error": str(exc)}

    except Exception as exc:
        finished = datetime.now(timezone.utc).isoformat()
        lineage.update({
            "status": "FAILED",
            "error_message": str(exc)[:1024],
            "window_end": finished,
            "run_finished_at": finished,
        })
        write_lineage_row(bq_client, lineage)
        log.error(f"[{station_id}] Ingestion failed: {exc}")
        return {"station_id": station_id, "status": "FAILED", "error": str(exc)}


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    config = load_config(CONFIG_PATH)
    log.info(
        f"Starting ingestion: source_id={config['source_id']}, "
        f"stations={config['station_ids']}"
    )

    gcs_client = _gcs_client()
    bq_client = _bq_client()

    results = [
        fetch_station(config, sid, gcs_client, bq_client)
        for sid in config["station_ids"]
    ]

    succeeded = [r for r in results if r["status"] == "SUCCESS"]
    failed = [r for r in results if r["status"] == "FAILED"]
    missing = [r for r in results if r["status"] == "MISSING"]
    skipped = [r for r in results if r["status"] == "SKIPPED"]

    log.info(
        f"Run complete — "
        f"SUCCESS={len(succeeded)}, FAILED={len(failed)}, "
        f"MISSING={len(missing)}, SKIPPED={len(skipped)}"
    )

    if failed:
        log.error(f"Failed stations: {[r['station_id'] for r in failed]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
