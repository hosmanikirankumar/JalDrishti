"""
Bootstrap JalDrishti BQ tables + GCS bucket using Python client
(Terraform not installed — using SDK directly).
Run: python scripts/bootstrap_gcp_infra.py
"""
import os
os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)

from google.cloud import bigquery, storage

PROJECT = "newproject-491717"
DATASET = "jaldrishti"
REGION  = "asia-south1"
BUCKET  = f"jaldrishti-raw-{PROJECT}"

bq  = bigquery.Client(project=PROJECT)
gcs = storage.Client(project=PROJECT)

# ── GCS bucket ────────────────────────────────────────────────────────────────
print(f"Creating GCS bucket {BUCKET} ...")
try:
    bucket = gcs.create_bucket(BUCKET, location=REGION)
    print(f"  Created gs://{BUCKET}/")
except Exception as e:
    if "409" in str(e) or "already" in str(e).lower():
        print(f"  Already exists — ok")
    else:
        print(f"  ERROR: {e}")

ds_ref = f"{PROJECT}.{DATASET}"

# ── Table schemas ─────────────────────────────────────────────────────────────
tables = {
    "raw_observations": (
        [
            bigquery.SchemaField("source_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("station_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("parameter", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("value", "FLOAT64"),
            bigquery.SchemaField("unit", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("observed_at", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("fetched_at", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("is_interpolated", "BOOL"),
            bigquery.SchemaField("suspect", "BOOL"),
            bigquery.SchemaField("raw_payload_hash", "STRING"),
        ],
        bigquery.TimePartitioning(field="observed_at"),
        ["source_id", "station_id"],
    ),
    "ingestion_lineage": (
        [
            bigquery.SchemaField("run_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("source_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("window_start", "TIMESTAMP"),
            bigquery.SchemaField("window_end", "TIMESTAMP"),
            bigquery.SchemaField("status", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("rows_ingested", "INT64"),
            bigquery.SchemaField("error_message", "STRING"),
            bigquery.SchemaField("run_started_at", "TIMESTAMP"),
            bigquery.SchemaField("run_finished_at", "TIMESTAMP"),
        ],
        None, [],
    ),
    "features_daily": (
        [
            bigquery.SchemaField("station_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("feature_date", "DATE", mode="REQUIRED"),
            bigquery.SchemaField("reservoir_level_m", "FLOAT64"),
            bigquery.SchemaField("rolling_7d_drawdown_rate", "FLOAT64"),
            bigquery.SchemaField("rainfall_deficit_pct", "FLOAT64"),
            bigquery.SchemaField("groundwater_trend_class", "STRING"),
            bigquery.SchemaField("quality_anomaly_score", "FLOAT64"),
            bigquery.SchemaField("quality_likely_cause", "STRING"),
            bigquery.SchemaField("computed_by", "STRING"),
            bigquery.SchemaField("computed_at", "TIMESTAMP"),
        ],
        bigquery.TimePartitioning(field="feature_date"),
        ["station_id"],
    ),
    "allocation_recommendations": (
        [
            bigquery.SchemaField("recommendation_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("basin_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("generated_at", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("scenario", "STRING"),
            bigquery.SchemaField("domestic_share_pct", "FLOAT64"),
            bigquery.SchemaField("agriculture_share_pct", "FLOAT64"),
            bigquery.SchemaField("industrial_share_pct", "FLOAT64"),
            bigquery.SchemaField("rationale_text", "STRING"),
            bigquery.SchemaField("approved_by_human", "BOOL"),
            bigquery.SchemaField("approved_at", "TIMESTAMP"),
        ],
        None, [],
    ),
    "benchmark_runs": (
        [
            bigquery.SchemaField("run_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("engine", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("rows", "INT64"),
            bigquery.SchemaField("cpu_wall_s", "FLOAT64"),
            bigquery.SchemaField("gpu_wall_s", "FLOAT64"),
            bigquery.SchemaField("rows_per_s", "FLOAT64"),
            bigquery.SchemaField("run_at", "TIMESTAMP", mode="REQUIRED"),
        ],
        bigquery.TimePartitioning(field="run_at"),
        [],
    ),
}

for table_id, (schema, time_part, clustering) in tables.items():
    full = f"{ds_ref}.{table_id}"
    ref = bigquery.TableReference.from_string(full)
    tbl = bigquery.Table(ref, schema=schema)
    if time_part:
        tbl.time_partitioning = time_part
    if clustering:
        tbl.clustering_fields = clustering
    try:
        bq.create_table(tbl)
        print(f"  Created {table_id}")
    except Exception as e:
        if "Already Exists" in str(e):
            print(f"  {table_id}: already exists — ok")
        else:
            print(f"  {table_id}: ERROR {e}")

print("\nDone. Run: bq ls newproject-491717:jaldrishti to verify")
