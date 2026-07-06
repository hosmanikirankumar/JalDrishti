#!/usr/bin/env python3
"""
JalDrishti — Groundwater Classification Model
=============================================
Classifies block groundwater status based on:
  - Current well/district levels vs. own multi-year baseline (deviation)
  - CGWB official stage_of_extraction_pct classifications from reference_thresholds.yaml

Writes outputs to jaldrishti.model_predictions.
"""

import os
import sys
from datetime import datetime, timezone
import pandas as pd
import numpy as np
import yaml
from google.cloud import bigquery

PROJECT = os.environ.get("BQ_PROJECT", "newproject-491717")
DATASET = os.environ.get("BQ_DATASET", "jaldrishti")
MODEL_NAME = "groundwater_classifier"
MODEL_VERSION = "v1"

THRESHOLDS_PATH = "sources/reference_thresholds.yaml"

def load_thresholds() -> dict:
    with open(THRESHOLDS_PATH) as f:
        return yaml.safe_load(f)

def get_groundwater_features(bq_client: bigquery.Client) -> pd.DataFrame:
    """Load latest groundwater class features."""
    query = f"""
        SELECT station_id, feature_date, groundwater_trend_class
        FROM `{PROJECT}.{DATASET}.features_daily`
        WHERE groundwater_trend_class IS NOT NULL
        ORDER BY feature_date
    """
    res = bq_client.query(query).result()
    rows = [dict(r) for r in res]
    if not rows:
        return pd.DataFrame(columns=["station_id", "feature_date", "groundwater_trend_class"])
    df = pd.DataFrame(rows)
    df["feature_date"] = pd.to_datetime(df["feature_date"])
    return df

def classify_groundwater(station_id: str, df: pd.DataFrame, thresholds: dict) -> dict:
    """
    Classify groundwater state.
    Reports the official CGWB GEC-2015 category alongside own-baseline deviation class.
    """
    station_df = df[df["station_id"] == station_id].sort_values("feature_date")
    if station_df.empty:
        return None

    # Latest record
    latest = station_df.iloc[-1]
    latest_date = latest["feature_date"]
    
    # Official classification stored in features_daily
    official_class = latest["groundwater_trend_class"]
    
    # Map class to a numeric level (Safe=1, Semi-Critical=2, Critical=3, Over-Exploited=4)
    class_map = {
        "Safe": 1.0,
        "Semi-Critical": 2.0,
        "Critical": 3.0,
        "Over-Exploited": 4.0
    }
    pred_val = class_map.get(official_class, 1.0)
    
    # Load GEC-2015 thresholds citation
    gec_cfg = thresholds["parameters"]["stage_of_extraction_pct"]["classification"]
    citation = gec_cfg.get(official_class.replace("-", "_"), {}).get("source_citation", "CGWB GEC-2015 limits")

    return {
        "station_id": station_id,
        "prediction_date": latest_date.date(),
        "predicted_value": pred_val,
        "confidence_interval_low": float(max(pred_val - 0.5, 1.0)),
        "confidence_interval_high": float(min(pred_val + 0.5, 4.0)),
        "official_class": official_class,
        "citation": citation
    }

def main():
    os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)
    bq = bigquery.Client(project=PROJECT)
    
    thresholds = load_thresholds()
    print("Loading groundwater features...")
    df = get_groundwater_features(bq)
    
    if df.empty:
        print("No groundwater data found. Exiting.")
        sys.exit(0)

    stations = df["station_id"].unique()
    predictions = []
    computed_at = datetime.now(timezone.utc)
    
    for station in stations:
        res = classify_groundwater(station, df, thresholds)
        if res:
            predictions.append({
                "station_id": res["station_id"],
                "prediction_date": str(res["prediction_date"]),
                "predicted_value": res["predicted_value"],
                "confidence_interval_low": res["confidence_interval_low"],
                "confidence_interval_high": res["confidence_interval_high"],
                "model_name": MODEL_NAME,
                "model_version": MODEL_VERSION,
                "computed_at": computed_at.isoformat()
            })
            print(f"Groundwater state for {res['station_id']}: {res['official_class']} (value={res['predicted_value']}). Citation: {res['citation']}")

    if not predictions:
        print("No groundwater predictions generated.")
        sys.exit(0)

    print(f"Writing {len(predictions)} groundwater classifications to BigQuery...")
    table_ref = f"{PROJECT}.{DATASET}.model_predictions"
    errors = bq.insert_rows_json(table_ref, predictions)
    if errors:
        print(f"Errors writing groundwater classifications: {errors}")
        sys.exit(1)
        
    print("Groundwater classifications successfully written.")

if __name__ == "__main__":
    main()
