#!/usr/bin/env python3
"""
JalDrishti — NOAA GHCN Precipitation via BigQuery Public Dataset
=================================================================
access_mode: live_api
Queries bigquery-public-data.ghcn_d.ghcnd_{year} directly.
No API key or registration required — uses Application Default Credentials.
"""
import hashlib, json, logging, os, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from common import (load_config, gcs_client, bq_client, gcs_exists, gcs_write,
                    write_lineage, make_lineage)

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
log = logging.getLogger("jaldrishti.ingestion.noaa_ghcn")

GCS_BUCKET  = os.environ["GCS_BUCKET"]
BQ_PROJECT  = os.environ["BQ_PROJECT"]
CONFIG_PATH = Path(os.environ.get("CONFIG_PATH", "sources/noaa_ghcn.yaml"))
FETCH_YEAR  = os.environ.get("FETCH_YEAR", str(datetime.now(timezone.utc).year))


def query_station(bq_client_obj, config: dict, station_id: str, year: str) -> list[dict]:
    """
    Query GHCN-D BigQuery public dataset for a specific station and year.
    Returns records with PRCP element only.
    Values are in tenths of mm — unit_conversion applied in load_to_bigquery.py.
    """
    table = f"`bigquery-public-data.ghcn_d.ghcnd_{year}`"
    query = f"""
        SELECT
            id         AS station_id,
            CAST(date AS STRING) AS observed_at,
            element,
            value      AS prcp_tenths_mm,
            mflag      AS measurement_flag,
            qflag      AS quality_flag,
            sflag      AS source_flag
        FROM {table}
        WHERE id = @station_id
          AND element = 'PRCP'
          AND value IS NOT NULL
          AND value != -9999
        ORDER BY date DESC
        LIMIT 30
    """
    from google.cloud import bigquery as bq_lib
    job_config = bq_lib.QueryJobConfig(
        query_parameters=[
            bq_lib.ScalarQueryParameter("station_id", "STRING", station_id)
        ]
    )
    result = bq_client_obj.query(query, job_config=job_config).result()
    rows = [dict(r.items()) for r in result]
    log.info(f"[{station_id}] BQ returned {len(rows)} PRCP rows for year={year}")
    return rows


def ingest_station(config: dict, station_id: str, bq_obj, gcs_obj) -> dict:
    now       = datetime.now(timezone.utc)
    fetch_date = now.strftime("%Y-%m-%d")
    fetch_ts   = now.strftime("%Y%m%dT%H%M%SZ")
    lineage    = make_lineage(config["source_id"])
    blob = config["gcs_path_template"].format(
        station_id=station_id, fetch_date=fetch_date, fetch_timestamp=fetch_ts)

    if gcs_exists(gcs_obj, GCS_BUCKET, blob):
        log.info(f"[{station_id}] Already fetched — skipping")
        return {"station_id": station_id, "status": "SKIPPED"}

    try:
        records = query_station(bq_obj, config, station_id, FETCH_YEAR)
        if not records:
            # Try previous year if current year has no data yet (early in year)
            prev_year = str(int(FETCH_YEAR) - 1)
            log.info(f"[{station_id}] No data for {FETCH_YEAR} — trying {prev_year}")
            records = query_station(bq_obj, config, station_id, prev_year)
        if not records:
            finished = datetime.now(timezone.utc).isoformat()
            lineage.update({"status": "MISSING", "error_message": f"No PRCP data for {station_id}",
                            "window_end": finished, "run_finished_at": finished})
            write_lineage(bq_obj, lineage)
            return {"station_id": station_id, "status": "MISSING"}

        # Convert date objects to strings for JSON serialization
        for r in records:
            for k, v in r.items():
                if hasattr(v, 'isoformat'):
                    r[k] = v.isoformat()

        payload = json.dumps({
            "source_id": config["source_id"], "station_id": station_id,
            "access_mode": config["access_mode"],
            "bq_table": f"bigquery-public-data.ghcn_d.ghcnd_{FETCH_YEAR}",
            "fetched_at": now.isoformat(), "records": records,
        }, ensure_ascii=False, default=str).encode()

        uri = gcs_write(gcs_obj, GCS_BUCKET, blob, payload)
        log.info(f"[{station_id}] {len(records)} rows → {uri}")
        finished = datetime.now(timezone.utc).isoformat()
        lineage.update({"status": "SUCCESS", "rows_ingested": len(records),
                        "window_end": finished, "run_finished_at": finished})
        write_lineage(bq_obj, lineage)
        return {"station_id": station_id, "status": "SUCCESS", "rows": len(records)}

    except Exception as exc:
        finished = datetime.now(timezone.utc).isoformat()
        lineage.update({"status": "FAILED", "error_message": str(exc)[:1024],
                        "window_end": finished, "run_finished_at": finished})
        write_lineage(bq_obj, lineage)
        log.error(f"[{station_id}] Failed: {exc}")
        return {"station_id": station_id, "status": "FAILED", "error": str(exc)}


def main():
    config = load_config(CONFIG_PATH)
    log.info(f"source_id={config['source_id']} access_mode={config['access_mode']} year={FETCH_YEAR}")
    gcs_obj = gcs_client()
    bq_obj  = bq_client()
    results = [ingest_station(config, sid, bq_obj, gcs_obj) for sid in config["station_ids"]]
    failed  = [r for r in results if r["status"] == "FAILED"]
    log.info(f"Done: {len(results)-len(failed)} ok, {len(failed)} failed")
    if failed: sys.exit(1)

if __name__ == "__main__":
    main()
