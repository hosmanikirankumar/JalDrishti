"""Quick prerequisite check script for Phase 3."""
import os, sys

# Clear the bad Firebase credentials env var that's poisoning ADC
if "GOOGLE_APPLICATION_CREDENTIALS" in os.environ:
    bad = os.environ["GOOGLE_APPLICATION_CREDENTIALS"]
    print(f"Clearing bad GOOGLE_APPLICATION_CREDENTIALS={bad}")
    del os.environ["GOOGLE_APPLICATION_CREDENTIALS"]

project = "newproject-491717"

print(f"\n=== 1. BigQuery ADC check ===")
try:
    from google.cloud import bigquery
    bq = bigquery.Client(project=project)
    result = list(bq.query(
        "SELECT id, date, value FROM `bigquery-public-data.ghcn_d.ghcnd_2025` "
        "WHERE id='IN022021900' AND element='PRCP' LIMIT 3"
    ).result())
    print(f"NOAA GHCN live BQ: OK — {len(result)} rows")
    for r in result:
        print(f"  station={r['id']} date={r['date']} prcp_tenths_mm={r['value']}")
except Exception as e:
    print(f"NOAA GHCN live BQ: FAILED — {e}")

print(f"\n=== 2. BigQuery dataset check ===")
try:
    datasets = list(bq.list_datasets())
    names = [d.dataset_id for d in datasets]
    print(f"Datasets: {names}")
    if "jaldrishti" in names:
        tables = list(bq.list_tables("jaldrishti"))
        print(f"  jaldrishti tables: {[t.table_id for t in tables]}")
    else:
        print("  'jaldrishti' dataset NOT found — terraform apply needed")
except Exception as e:
    print(f"Dataset check: FAILED — {e}")

print(f"\n=== 3. GCS bucket check ===")
try:
    from google.cloud import storage
    gcs = storage.Client(project=project)
    buckets = [b.name for b in gcs.list_buckets()]
    jd_bucket = [b for b in buckets if "jaldrishti" in b]
    print(f"GCS jaldrishti buckets: {jd_bucket or 'NONE — terraform apply needed'}")
except Exception as e:
    print(f"GCS check: FAILED — {e}")

print(f"\n=== 4. Fixture CSV check ===")
from pathlib import Path
fixtures = {
    "india_wris_reservoirs": Path("sources/fixtures/india_wris_reservoirs/cwc_reservoirs.csv"),
    "cgwb_groundwater": Path("sources/fixtures/cgwb_groundwater/cgwb_dynamic_gw_2022.csv"),
    "imd_rainfall": Path("sources/fixtures/imd_rainfall/imd_district_rainfall.csv"),
    "ksndmc_karnataka": Path("sources/fixtures/ksndmc_karnataka/ksndmc_rainfall_2023.csv"),
}
for name, path in fixtures.items():
    status = f"EXISTS ({path.stat().st_size:,} bytes)" if path.exists() else "MISSING — download required"
    print(f"  {name}: {status}")

print(f"\n=== 5. GPU quota check ===")
try:
    import subprocess
    r = subprocess.run(
        ["gcloud", "compute", "project-info", "describe",
         "--project", project, "--format=json(quotas)"],
        capture_output=True, text=True, timeout=15
    )
    import json
    data = json.loads(r.stdout)
    gpu_quotas = [q for q in data.get("quotas", []) if "GPU" in q.get("metric","") or "NVIDIA" in q.get("metric","")]
    print(f"GPU quotas: {gpu_quotas}")
except Exception as e:
    print(f"GPU quota: {e}")
