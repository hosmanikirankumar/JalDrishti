resource "google_bigquery_dataset" "jaldrishti" {
  dataset_id  = "jaldrishti"
  location    = var.region
  project     = var.project_id
  description = "JalDrishti Data Warehouse and Feature Store"

  labels = {
    env = "jaldrishti"
  }
}

resource "google_bigquery_table" "raw_observations" {
  dataset_id = google_bigquery_dataset.jaldrishti.dataset_id
  table_id   = "raw_observations"
  project    = var.project_id

  time_partitioning {
    type  = "DAY"
    field = "observed_at"
  }

  clustering = ["source_id", "station_id"]

  schema = <<EOF
[
  {"name": "source_id", "type": "STRING", "mode": "REQUIRED"},
  {"name": "station_id", "type": "STRING", "mode": "REQUIRED"},
  {"name": "parameter", "type": "STRING", "mode": "REQUIRED"},
  {"name": "value", "type": "FLOAT64", "mode": "NULLABLE"},
  {"name": "unit", "type": "STRING", "mode": "REQUIRED"},
  {"name": "observed_at", "type": "TIMESTAMP", "mode": "REQUIRED"},
  {"name": "fetched_at", "type": "TIMESTAMP", "mode": "REQUIRED"},
  {"name": "is_interpolated", "type": "BOOLEAN", "mode": "NULLABLE"},
  {"name": "suspect", "type": "BOOLEAN", "mode": "NULLABLE"},
  {"name": "raw_payload_hash", "type": "STRING", "mode": "NULLABLE"}
]
EOF
}

resource "google_bigquery_table" "ingestion_lineage" {
  dataset_id = google_bigquery_dataset.jaldrishti.dataset_id
  table_id   = "ingestion_lineage"
  project    = var.project_id

  schema = <<EOF
[
  {"name": "run_id", "type": "STRING", "mode": "REQUIRED"},
  {"name": "source_id", "type": "STRING", "mode": "REQUIRED"},
  {"name": "window_start", "type": "TIMESTAMP", "mode": "NULLABLE"},
  {"name": "window_end", "type": "TIMESTAMP", "mode": "NULLABLE"},
  {"name": "status", "type": "STRING", "mode": "REQUIRED"},
  {"name": "rows_ingested", "type": "INTEGER", "mode": "NULLABLE"},
  {"name": "error_message", "type": "STRING", "mode": "NULLABLE"},
  {"name": "run_started_at", "type": "TIMESTAMP", "mode": "NULLABLE"},
  {"name": "run_finished_at", "type": "TIMESTAMP", "mode": "NULLABLE"}
]
EOF
}

resource "google_bigquery_table" "features_daily" {
  dataset_id = google_bigquery_dataset.jaldrishti.dataset_id
  table_id   = "features_daily"
  project    = var.project_id

  time_partitioning {
    type  = "DAY"
    field = "feature_date"
  }

  clustering = ["station_id"]

  schema = <<EOF
[
  {"name": "station_id", "type": "STRING", "mode": "REQUIRED"},
  {"name": "feature_date", "type": "DATE", "mode": "REQUIRED"},
  {"name": "reservoir_level_m", "type": "FLOAT64", "mode": "NULLABLE"},
  {"name": "rolling_7d_drawdown_rate", "type": "FLOAT64", "mode": "NULLABLE"},
  {"name": "rainfall_deficit_pct", "type": "FLOAT64", "mode": "NULLABLE"},
  {"name": "groundwater_trend_class", "type": "STRING", "mode": "NULLABLE"},
  {"name": "quality_anomaly_score", "type": "FLOAT64", "mode": "NULLABLE"},
  {"name": "quality_likely_cause", "type": "STRING", "mode": "NULLABLE"},
  {"name": "computed_by", "type": "STRING", "mode": "NULLABLE"},
  {"name": "computed_at", "type": "TIMESTAMP", "mode": "NULLABLE"}
]
EOF
}

resource "google_bigquery_table" "allocation_recommendations" {
  dataset_id = google_bigquery_dataset.jaldrishti.dataset_id
  table_id   = "allocation_recommendations"
  project    = var.project_id

  schema = <<EOF
[
  {"name": "recommendation_id", "type": "STRING", "mode": "REQUIRED"},
  {"name": "basin_id", "type": "STRING", "mode": "REQUIRED"},
  {"name": "generated_at", "type": "TIMESTAMP", "mode": "REQUIRED"},
  {"name": "scenario", "type": "STRING", "mode": "NULLABLE"},
  {"name": "domestic_share_pct", "type": "FLOAT64", "mode": "NULLABLE"},
  {"name": "agriculture_share_pct", "type": "FLOAT64", "mode": "NULLABLE"},
  {"name": "industrial_share_pct", "type": "FLOAT64", "mode": "NULLABLE"},
  {"name": "rationale_text", "type": "STRING", "mode": "NULLABLE"},
  {"name": "approved_by_human", "type": "BOOLEAN", "mode": "NULLABLE"},
  {"name": "approved_at", "type": "TIMESTAMP", "mode": "NULLABLE"}
]
EOF
}

# benchmark_runs: Spark CPU vs GPU timing for TRD §7 dashboard acceleration panel.
# Written by processing/clean_and_normalize.py on every run.
# Displayed on dashboard as actual measured speedup (never a hardcoded "10x" claim).
resource "google_bigquery_table" "benchmark_runs" {
  dataset_id = google_bigquery_dataset.jaldrishti.dataset_id
  table_id   = "benchmark_runs"
  project    = var.project_id

  time_partitioning {
    type  = "DAY"
    field = "run_at"
  }

  schema = <<EOF
[
  {"name": "run_id",       "type": "STRING",    "mode": "REQUIRED"},
  {"name": "engine",       "type": "STRING",    "mode": "REQUIRED"},
  {"name": "rows",         "type": "INTEGER",   "mode": "NULLABLE"},
  {"name": "cpu_wall_s",   "type": "FLOAT64",   "mode": "NULLABLE"},
  {"name": "gpu_wall_s",   "type": "FLOAT64",   "mode": "NULLABLE"},
  {"name": "rows_per_s",   "type": "FLOAT64",   "mode": "NULLABLE"},
  {"name": "run_at",       "type": "TIMESTAMP", "mode": "REQUIRED"}
]
EOF
}
