#!/usr/bin/env python3
"""
JalDrishti — Shared ingestion utilities
Used by all Phase 2 ingestion scripts.
Phase 1 pattern: load config → fetch/read → GCS write → lineage log.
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
from typing import Any

import yaml

log = logging.getLogger("jaldrishti.ingestion")

# ── Shared env ────────────────────────────────────────────────────────────────
GCS_BUCKET = os.environ.get("GCS_BUCKET", "")
BQ_PROJECT = os.environ.get("BQ_PROJECT", "")
BQ_DATASET = os.environ.get("BQ_DATASET", "jaldrishti")

MAX_RETRIES = 5
BACKOFF_BASE_S = 2
RETRY_STATUS_CODES = {429, 500, 502, 503, 504}


def load_config(path: Path) -> dict:
    with open(path, "r") as f:
        cfg = yaml.safe_load(f)
    assert "source_id" in cfg, f"Config at {path} missing source_id"
    return cfg


def get_nested(data: Any, dotpath: str) -> Any:
    """Resolve 'a.b[0].c' style dotpaths."""
    parts = dotpath.replace("]", "").replace("[", ".").split(".")
    val = data
    for part in parts:
        if part.isdigit():
            val = val[int(part)]
        elif isinstance(val, dict):
            val = val[part]
        else:
            raise KeyError(f"Cannot traverse '{part}' on {type(val).__name__}")
    return val


def get_with_backoff(url: str, params: dict, headers: dict | None = None) -> "requests.Response":
    import requests as req
    last_exc = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = req.get(url, params=params, headers=headers or {}, timeout=30)
            if resp.status_code in RETRY_STATUS_CODES:
                wait = BACKOFF_BASE_S ** attempt
                log.warning(f"HTTP {resp.status_code} attempt {attempt}/{MAX_RETRIES}; retry in {wait}s")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp
        except req.exceptions.RequestException as exc:
            last_exc = exc
            if attempt == MAX_RETRIES:
                break
            wait = BACKOFF_BASE_S ** attempt
            log.warning(f"Request error attempt {attempt}/{MAX_RETRIES}: {exc}; retry in {wait}s")
            time.sleep(wait)
    raise RuntimeError(f"All {MAX_RETRIES} attempts failed for {url}. Last: {last_exc}")


def gcs_client():
    from google.cloud import storage
    return storage.Client(project=BQ_PROJECT)


def bq_client():
    from google.cloud import bigquery
    return bigquery.Client(project=BQ_PROJECT)


def gcs_exists(client, bucket: str, blob: str) -> bool:
    return client.bucket(bucket).blob(blob).exists()


def gcs_write(client, bucket: str, blob: str, data: bytes) -> str:
    b = client.bucket(bucket).blob(blob)
    b.upload_from_string(data, content_type="application/json")
    return f"gs://{bucket}/{blob}"


def write_lineage(bq, row: dict):
    table = f"{BQ_PROJECT}.{BQ_DATASET}.ingestion_lineage"
    errors = bq.insert_rows_json(table, [row])
    if errors:
        log.error(f"lineage insert errors: {errors}")


def make_lineage(source_id: str, run_id: str = None) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    return {
        "run_id": run_id or str(uuid.uuid4()),
        "source_id": source_id,
        "window_start": now,
        "window_end": None,
        "status": "FAILED",
        "rows_ingested": 0,
        "error_message": None,
        "run_started_at": now,
        "run_finished_at": None,
    }
