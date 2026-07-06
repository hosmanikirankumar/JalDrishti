#!/usr/bin/env python3
"""
JalDrishti Phase 2 — Spark Clean and Normalize Job
====================================================
PySpark job: dedup → unit-normalize → range-validate → gap-log → write.

Design invariants (TRD §5, §15):
  - ALL range thresholds loaded from sources/reference_thresholds.yaml.
    NO inline magic numbers anywhere in this file.
  - Unit conversions loaded from sources/{source_id}.yaml unit_conversion block.
    NO hardcoded conversion factors.
  - Forward-fill / interpolation: NEVER silent. If applied, sets is_interpolated=True
    in a separate column. Raw and interpolated rows are NEVER merged indistinguishably.
  - Out-of-range values: flagged suspect=True, NOT dropped.
  - Missing windows: logged explicitly; no fabricated "current" values.
  - Benchmark timing: written to BigQuery benchmark_runs table for dashboard panel (TRD §7).

Run modes:
  --local   : local Spark session (no cluster; for development/testing)
  --dataproc: Dataproc Serverless (production)

Environment variables:
  BQ_PROJECT    — target BigQuery project
  BQ_DATASET    — default: jaldrishti
  CONFIG_DIR    — default: sources/
  FETCH_DATE    — default: today UTC (YYYY-MM-DD)
  SPARK_MODE    — 'local' or 'dataproc'
"""

import argparse
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("jaldrishti.processing.clean_and_normalize")

# ── Environment ───────────────────────────────────────────────────────────────
BQ_PROJECT  = os.environ.get("BQ_PROJECT", "")
BQ_DATASET  = os.environ.get("BQ_DATASET", "jaldrishti")
CONFIG_DIR  = Path(os.environ.get("CONFIG_DIR", "sources"))
FETCH_DATE  = os.environ.get("FETCH_DATE", datetime.now(timezone.utc).strftime("%Y-%m-%d"))
SPARK_MODE  = os.environ.get("SPARK_MODE", "local")


# ── Config loaders ────────────────────────────────────────────────────────────

def load_reference_thresholds() -> dict:
    """
    Load sources/reference_thresholds.yaml.
    Every threshold must have source_citation — enforced at load time.
    No inline magic numbers ever live in this Python file.
    """
    path = CONFIG_DIR / "reference_thresholds.yaml"
    with open(path) as f:
        cfg = yaml.safe_load(f)
    for param, spec in cfg.get("parameters", {}).items():
        assert "source_citation" in spec, (
            f"reference_thresholds.yaml: '{param}' missing source_citation. "
            "TRD §15.4 requires all thresholds to be cited."
        )
    log.info(f"Loaded {len(cfg['parameters'])} parameter thresholds from {path}")
    return cfg["parameters"]


def load_source_configs() -> dict[str, dict]:
    """Load all sources/{source_id}.yaml configs for unit_conversion blocks."""
    configs = {}
    for yaml_path in sorted(CONFIG_DIR.glob("*.yaml")):
        if yaml_path.name == "reference_thresholds.yaml":
            continue
        with open(yaml_path) as f:
            cfg = yaml.safe_load(f)
        if "source_id" in cfg:
            configs[cfg["source_id"]] = cfg
            log.info(f"Loaded source config: {cfg['source_id']} (access_mode={cfg.get('access_mode','?')})")
    return configs


# ── Unit conversion ───────────────────────────────────────────────────────────

def get_unit_conversion_factor(source_id: str, parameter: str,
                                source_configs: dict[str, dict]) -> float:
    """
    Look up the unit conversion factor for a given (source_id, parameter) pair
    from the source's YAML config. Returns 1.0 (no-op) if not defined.
    Never hardcodes conversion factors here.
    """
    cfg = source_configs.get(source_id, {})
    uc = cfg.get("unit_conversion", {})
    # Match parameter to its conversion key heuristically
    if parameter in ("flow_cfs", "gage_height_ft") and "ft_to_m" in uc:
        return uc["ft_to_m"] if "height" in parameter else uc.get("flow_cfs_to_cms", 1.0)
    if parameter == "prcp_mm" and "prcp_tenths_to_mm" in uc:
        return uc["prcp_tenths_to_mm"]
    if parameter == "reservoir_level_ft" and "ft_to_m" in uc:
        return uc["ft_to_m"]
    return 1.0


# ── Spark session ─────────────────────────────────────────────────────────────

def create_spark_session(mode: str):
    from pyspark.sql import SparkSession
    builder = (
        SparkSession.builder
        .appName("jaldrishti-clean-normalize")
        .config("spark.sql.adaptive.enabled", "true")
    )
    if mode == "local":
        builder = builder.master("local[*]")
        log.info("Spark mode: local[*] (development)")
    else:
        log.info("Spark mode: Dataproc Serverless (production)")
    return builder.getOrCreate()


# ── Cleaning pipeline ─────────────────────────────────────────────────────────

def run_pipeline(spark, thresholds: dict, source_configs: dict,
                 fetch_date: str) -> dict:
    """
    Main Spark pipeline:
    1. Read raw_observations from BigQuery (or local Parquet for --local)
    2. Deduplicate on (source_id, station_id, parameter, observed_at)
    3. Unit-normalize using source YAML configs (no inline factors)
    4. Range-validate against reference_thresholds.yaml (flag suspect, don't drop)
    5. Log gaps (no silent forward-fill)
    6. Write cleaned output back to BigQuery
    Returns summary statistics dict.
    """
    from pyspark.sql import functions as F
    from pyspark.sql.types import BooleanType, DoubleType

    table = f"{BQ_PROJECT}.{BQ_DATASET}.raw_observations"
    log.info(f"Reading raw_observations from {table}, date={fetch_date}")

    # ── 1. Read ───────────────────────────────────────────────────────────────
    try:
        df = (
            spark.read
            .format("bigquery")
            .option("table", table)
            .option("filter", f"DATE(observed_at) = '{fetch_date}'")
            .load()
        )
        total_raw = df.count()
        log.info(f"Loaded {total_raw} raw rows for {fetch_date}")
    except Exception as exc:
        log.error(f"Failed to read BigQuery table {table}: {exc}")
        raise

    # ── 2. Deduplicate ────────────────────────────────────────────────────────
    dedup_keys = ["source_id", "station_id", "parameter", "observed_at"]
    df = df.dropDuplicates(dedup_keys)
    after_dedup = df.count()
    log.info(f"After dedup: {after_dedup} rows (removed {total_raw - after_dedup} duplicates)")

    # ── 3. Unit normalize ─────────────────────────────────────────────────────
    # Apply per-source unit conversion factors loaded from YAML configs.
    # No magic numbers here — all factors come from source YAMLs.
    source_factor_map = {}
    for src_id, src_cfg in source_configs.items():
        uc = src_cfg.get("unit_conversion", {})
        source_factor_map[src_id] = uc

    # Broadcast conversion lookup as a UDF
    uc_broadcast = spark.sparkContext.broadcast(source_factor_map)

    @F.udf(returnType=DoubleType())
    def apply_unit_conversion(source_id: str, parameter: str, value: float) -> float:
        if value is None:
            return None
        uc = uc_broadcast.value.get(source_id, {})
        if parameter in ("flow_cfs",) and "flow_cfs_to_cms" in uc:
            return value * uc["flow_cfs_to_cms"]
        if parameter in ("gage_height_ft",) and "ft_to_m" in uc:
            return value * uc["ft_to_m"]
        if parameter in ("prcp_mm",) and "prcp_tenths_to_mm" in uc:
            return value * uc["prcp_tenths_to_mm"]
        if parameter in ("reservoir_level_ft",) and "ft_to_m" in uc:
            return value * uc["ft_to_m"]
        return value  # Already in correct unit; no conversion

    df = df.withColumn("value", apply_unit_conversion(F.col("source_id"),
                                                       F.col("parameter"),
                                                       F.col("value")))

    # ── 4. Range validate (flag suspect, NEVER drop) ──────────────────────────
    # Thresholds loaded from reference_thresholds.yaml — no inline constants.
    thresholds_broadcast = spark.sparkContext.broadcast(thresholds)

    @F.udf(returnType=BooleanType())
    def is_out_of_range(parameter: str, value: float) -> bool:
        if value is None:
            return False  # Null is handled separately
        spec = thresholds_broadcast.value.get(parameter)
        if spec is None:
            return False  # Unknown parameter — don't falsely flag
        return not (spec["min"] <= value <= spec["max"])

    df = df.withColumn(
        "suspect",
        F.col("suspect") | is_out_of_range(F.col("parameter"), F.col("value"))
    )

    # ── 5. Gap detection (log, never silently fill) ───────────────────────────
    # Read ingestion_lineage to find MISSING windows
    lineage_table = f"{BQ_PROJECT}.{BQ_DATASET}.ingestion_lineage"
    try:
        lineage_df = (
            spark.read.format("bigquery")
            .option("table", lineage_table)
            .load()
            .filter(F.col("status") == "MISSING")
        )
        missing_count = lineage_df.count()
        if missing_count > 0:
            log.warning(
                f"GAPS DETECTED: {missing_count} MISSING windows in ingestion_lineage. "
                "These are NOT forward-filled — they appear as genuine gaps in the data. "
                "See ingestion_lineage table for details."
            )
            # Log gap details (not silently swallowed)
            lineage_df.select("source_id", "window_start", "window_end", "error_message") \
                      .show(20, truncate=80)
    except Exception as exc:
        log.warning(f"Could not read lineage table for gap detection: {exc}")

    # is_interpolated stays False — we do NOT forward-fill in this job.
    # If forward-fill is ever added, it MUST write is_interpolated=True rows separately.

    # ── 6. Compute summary statistics ─────────────────────────────────────────
    total_clean = df.count()
    suspect_count = df.filter(F.col("suspect") == True).count()
    interp_count  = df.filter(F.col("is_interpolated") == True).count()

    summary = {
        "total_raw": total_raw,
        "total_after_dedup": after_dedup,
        "total_clean": total_clean,
        "suspect_count": suspect_count,
        "suspect_pct": round(100 * suspect_count / total_clean, 2) if total_clean else 0,
        "interpolated_count": interp_count,
        "interpolated_pct": round(100 * interp_count / total_clean, 2) if total_clean else 0,
    }

    # Per-source breakdown
    per_source = (
        df.groupBy("source_id")
        .agg(
            F.count("*").alias("rows"),
            F.sum(F.col("suspect").cast("int")).alias("suspect_rows"),
            F.sum(F.col("is_interpolated").cast("int")).alias("interp_rows"),
        )
        .collect()
    )
    for row in per_source:
        src = row["source_id"]
        access_mode = source_configs.get(src, {}).get("access_mode", "unknown")
        log.info(
            f"  {src:<35} rows={row['rows']:>6} "
            f"suspect={row['suspect_rows']:>4} ({100*row['suspect_rows']//max(row['rows'],1)}%) "
            f"interp={row['interp_rows']:>4}  access_mode={access_mode}"
        )

    # ── 7. Write cleaned data back to BigQuery ─────────────────────────────────
    log.info(f"Writing {total_clean} cleaned rows back to {table}")
    (
        df.write
        .format("bigquery")
        .option("table", table)
        .option("writeMethod", "indirect")   # Supports large writes
        .mode("append")
        .save()
    )
    log.info("Write complete.")

    return summary, per_source


# ── Benchmark wrapper ─────────────────────────────────────────────────────────

def write_benchmark(bq_project: str, dataset: str, engine: str,
                    rows: int, wall_s: float):
    """Write timing to benchmark_runs table for TRD §7 dashboard panel."""
    try:
        from google.cloud import bigquery
        client = bigquery.Client(project=bq_project)
        table = f"{bq_project}.{dataset}.benchmark_runs"
        row = {
            "run_id": __import__("uuid").uuid4().hex,
            "engine": engine,
            "rows": rows,
            "cpu_wall_s": wall_s if "cpu" in engine else None,
            "gpu_wall_s": wall_s if "gpu" in engine else None,
            "rows_per_s": round(rows / wall_s, 2) if wall_s > 0 else 0,
            "run_at": datetime.now(timezone.utc).isoformat(),
        }
        errors = client.insert_rows_json(table, [row])
        if errors:
            log.warning(f"benchmark_runs insert errors: {errors}")
        else:
            log.info(f"Benchmark written: engine={engine} rows={rows} wall_s={wall_s:.2f}s "
                     f"rows/s={row['rows_per_s']}")
    except Exception as exc:
        log.warning(f"Could not write benchmark: {exc}")


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="JalDrishti Spark Clean & Normalize")
    parser.add_argument("--local", action="store_true",
                        help="Run with local Spark session (no cluster)")
    parser.add_argument("--date", default=FETCH_DATE,
                        help=f"Fetch date (default: {FETCH_DATE})")
    args = parser.parse_args()

    mode = "local" if args.local else SPARK_MODE
    fetch_date = args.date

    log.info("=" * 60)
    log.info(f"JalDrishti clean_and_normalize.py — date={fetch_date} mode={mode}")
    log.info("Thresholds: sources/reference_thresholds.yaml (no inline magic numbers)")
    log.info("=" * 60)

    # Load all configs (no magic numbers live here — only in YAML files)
    thresholds   = load_reference_thresholds()
    source_cfgs  = load_source_configs()

    spark = create_spark_session(mode)
    engine_label = f"pyspark_local_v{spark.version}" if mode == "local" else f"pyspark_dataproc_v{spark.version}"

    t_start = time.perf_counter()
    try:
        summary, per_source = run_pipeline(spark, thresholds, source_cfgs, fetch_date)
        wall_s = time.perf_counter() - t_start

        log.info("=" * 60)
        log.info(f"Pipeline complete in {wall_s:.2f}s")
        log.info(f"  Raw rows:       {summary['total_raw']}")
        log.info(f"  After dedup:    {summary['total_after_dedup']}")
        log.info(f"  Clean rows:     {summary['total_clean']}")
        log.info(f"  Suspect:        {summary['suspect_count']} ({summary['suspect_pct']}%)")
        log.info(f"  Interpolated:   {summary['interpolated_count']} ({summary['interpolated_pct']}%)")
        log.info(f"  Engine:         {engine_label}")
        log.info("=" * 60)

        # Write benchmark for TRD §7 dashboard acceleration panel
        write_benchmark(BQ_PROJECT, BQ_DATASET, engine_label,
                        summary["total_clean"], wall_s)

    except Exception as exc:
        wall_s = time.perf_counter() - t_start
        log.error(f"Pipeline failed after {wall_s:.2f}s: {exc}")
        raise
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
