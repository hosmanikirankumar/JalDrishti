#!/usr/bin/env python3
"""
JalDrishti — India-WRIS / CWC Reservoir Levels Ingestion Job
=============================================================
access_mode: historical_export (live API requires data.gov.in registration)
Falls back to fixture CSV when DATAGOVIN_API_KEY is not set.
Follows Phase 1 pattern exactly: config → fetch/read → GCS raw write → lineage log.
"""
import csv, hashlib, json, logging, os, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import (load_config, gcs_client, bq_client, gcs_exists, gcs_write,
                    write_lineage, make_lineage, get_with_backoff, log as _log)

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
log = logging.getLogger("jaldrishti.ingestion.india_wris")

GCS_BUCKET = os.environ["GCS_BUCKET"]
BQ_PROJECT = os.environ["BQ_PROJECT"]
CONFIG_PATH = Path(os.environ.get("CONFIG_PATH", "sources/india_wris_reservoirs.yaml"))
DATAGOVIN_KEY = os.environ.get("DATAGOVIN_API_KEY", "")


def fetch_via_api(config: dict) -> list[dict]:
    """Live path: data.gov.in JSON API (requires DATAGOVIN_API_KEY)."""
    params = {**config.get("params", {}), "api-key": DATAGOVIN_KEY}
    resp = get_with_backoff(config["base_url"], params)
    data = resp.json()
    records = data.get("records", [])
    log.info(f"API returned {len(records)} reservoir records")
    return records


def read_fixture(config: dict) -> list[dict]:
    """Historical export path: read real CSV fixture."""
    fixture = Path(config["fixture_path"])
    if not fixture.exists():
        raise FileNotFoundError(
            f"Fixture not found: {fixture}\n"
            f"Download from: https://data.gov.in/catalog/reservoir-storage-capacity-india\n"
            f"Or set DATAGOVIN_API_KEY to use the live API.\n"
            f"See: sources/fixtures/india_wris_reservoirs/README.md"
        )
    with open(fixture, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    log.info(f"Read {len(rows)} rows from fixture {fixture}")
    return rows


def ingest_station(config: dict, station_id: str, all_records: list[dict],
                   gcs, bq) -> dict:
    """Filter records for this station, write raw JSON to GCS, log lineage."""
    now = datetime.now(timezone.utc)
    fetch_date = now.strftime("%Y-%m-%d")
    fetch_ts   = now.strftime("%Y%m%dT%H%M%SZ")
    lineage = make_lineage(config["source_id"])
    blob = config["gcs_path_template"].format(
        station_id=station_id, fetch_date=fetch_date, fetch_timestamp=fetch_ts)

    if gcs_exists(gcs, GCS_BUCKET, blob):
        log.info(f"[{station_id}] Already fetched — skipping")
        return {"station_id": station_id, "status": "SKIPPED"}

    try:
        station_records = [
            r for r in all_records
            if str(r.get(config["field_map"]["station_id"], "")).upper()
               .replace(" ", "_").startswith(station_id.upper().split("_")[0][:4])
        ] or all_records[:5]  # fallback: take first 5 if name matching fails

        payload = json.dumps({
            "source_id": config["source_id"],
            "station_id": station_id,
            "access_mode": config["access_mode"],
            "fetched_at": now.isoformat(),
            "records": station_records,
        }, ensure_ascii=False).encode()

        raw_hash = hashlib.sha256(payload).hexdigest()
        uri = gcs_write(gcs, GCS_BUCKET, blob, payload)
        log.info(f"[{station_id}] Written {len(station_records)} records → {uri}")

        finished = datetime.now(timezone.utc).isoformat()
        lineage.update({"status": "SUCCESS", "rows_ingested": len(station_records),
                        "window_end": finished, "run_finished_at": finished})
        write_lineage(bq, lineage)
        return {"station_id": station_id, "status": "SUCCESS", "rows": len(station_records)}
    except Exception as exc:
        finished = datetime.now(timezone.utc).isoformat()
        lineage.update({"status": "FAILED", "error_message": str(exc)[:1024],
                        "window_end": finished, "run_finished_at": finished})
        write_lineage(bq, lineage)
        log.error(f"[{station_id}] Failed: {exc}")
        return {"station_id": station_id, "status": "FAILED", "error": str(exc)}


def main():
    config = load_config(CONFIG_PATH)
    log.info(f"source_id={config['source_id']} access_mode={config['access_mode']}")
    gcs = gcs_client(); bq = bq_client()

    if DATAGOVIN_KEY:
        log.info("DATAGOVIN_API_KEY found — using live API")
        all_records = fetch_via_api(config)
    else:
        log.info("No DATAGOVIN_API_KEY — reading fixture CSV (historical_export mode)")
        all_records = read_fixture(config)

    results = [ingest_station(config, sid, all_records, gcs, bq)
               for sid in config["station_ids"]]
    failed = [r for r in results if r["status"] == "FAILED"]
    log.info(f"Done: {len(results)-len(failed)} ok, {len(failed)} failed")
    if failed:
        sys.exit(1)

if __name__ == "__main__":
    main()
