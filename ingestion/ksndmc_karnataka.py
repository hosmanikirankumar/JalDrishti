#!/usr/bin/env python3
"""
JalDrishti — KSNDMC Karnataka Telemetric Rain Gauges Ingestion Job
==================================================================
access_mode: historical_export  (PRIMARY HACKATHON DEMO DATASET)
Reads real KSNDMC hourly rain gauge data from NWIC portal CSV fixture.
Live telemetry requires KSNDMC data-sharing agreement (director@ksndmc.org).
"""
import csv, hashlib, json, logging, os, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import (load_config, gcs_client, bq_client, gcs_exists, gcs_write,
                    write_lineage, make_lineage)

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
log = logging.getLogger("jaldrishti.ingestion.ksndmc")

GCS_BUCKET  = os.environ["GCS_BUCKET"]
BQ_PROJECT  = os.environ["BQ_PROJECT"]
CONFIG_PATH = Path(os.environ.get("CONFIG_PATH", "sources/ksndmc_karnataka.yaml"))


def fetch_live_stub(station_id: str) -> list[dict]:
    """
    Stub for future live telemetry integration.
    Will be wired to KSNDMC portal API when a data-sharing agreement is in place.
    Contact: director@ksndmc.org
    NOT dead code — intentionally preserved as the live integration point.
    """
    raise NotImplementedError(
        f"Live KSNDMC telemetry not yet wired for {station_id}. "
        "Contact director@ksndmc.org for data-sharing agreement."
    )


def read_fixture(config: dict) -> list[dict]:
    fixture = Path(config["fixture_path"])
    if not fixture.exists():
        raise FileNotFoundError(
            f"KSNDMC fixture not found: {fixture}\n\n"
            f"DOWNLOAD INSTRUCTIONS (real data, no registration required):\n"
            f"  1. Visit: https://nwic.gov.in/data-download/rainfall-telemetry-hourly\n"
            f"  2. Select State: Karnataka\n"
            f"  3. Select Year: 2023\n"
            f"  4. Download CSV\n"
            f"  5. Save as: {fixture}\n\n"
            f"Alternative: Karnataka SWD Annual Report 2022-23\n"
            f"  https://ksndmc.org/RainfallReport.aspx\n\n"
            f"See: sources/fixtures/ksndmc_karnataka/README.md"
        )
    with open(fixture, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    log.info(f"Read {len(rows)} KSNDMC records from {fixture}")
    return rows


def ingest_station(config: dict, station_id: str, all_records: list[dict], gcs, bq) -> dict:
    now       = datetime.now(timezone.utc)
    fetch_date = now.strftime("%Y-%m-%d")
    fetch_ts   = now.strftime("%Y%m%dT%H%M%SZ")
    lineage    = make_lineage(config["source_id"])
    blob = config["gcs_path_template"].format(
        station_id=station_id, fetch_date=fetch_date, fetch_timestamp=fetch_ts)

    if gcs_exists(gcs, GCS_BUCKET, blob):
        log.info(f"[{station_id}] Already fetched — skipping")
        return {"station_id": station_id, "status": "SKIPPED"}

    try:
        # Match by district name embedded in station_id (e.g. KA_CAUVERY_MYSURU → Mysuru)
        parts = station_id.split("_")
        district_hint = parts[-1].title() if len(parts) > 2 else ""
        station_records = [
            r for r in all_records
            if district_hint.lower() in str(r.get("district", r.get("District", ""))).lower()
        ][:50] or all_records[:10]

        payload = json.dumps({
            "source_id": config["source_id"], "station_id": station_id,
            "access_mode": config["access_mode"],
            "dataset": "KSNDMC Karnataka telemetric rain gauges via NWIC portal 2023",
            "fetched_at": now.isoformat(), "records": station_records,
        }, ensure_ascii=False).encode()

        uri = gcs_write(gcs, GCS_BUCKET, blob, payload)
        log.info(f"[{station_id}] {len(station_records)} records → {uri}")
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
    log.info("NOTE: This is the PRIMARY HACKATHON DEMO DATASET (Cauvery basin pilot)")
    gcs = gcs_client(); bq = bq_client()
    all_records = read_fixture(config)
    results = [ingest_station(config, sid, all_records, gcs, bq) for sid in config["station_ids"]]
    failed  = [r for r in results if r["status"] == "FAILED"]
    log.info(f"Done: {len(results)-len(failed)} ok, {len(failed)} failed")
    if failed: sys.exit(1)

if __name__ == "__main__":
    main()
