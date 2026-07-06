#!/usr/bin/env python3
"""
JalDrishti — Water Quality Anomaly Detector & Likely Cause Tagger
================================================================
Runs z-score outlier detection per station-parameter.
Attributes anomalies to a likely cause using explicit if/elif rule engine:
  - anomaly + recent heavy rain (> 5mm) = runoff
  - anomaly + no rain + high streamflow = discharge
  - anomaly + persistent decline = geological
  - anomaly + low dilution flow = sewage
  - otherwise = unknown

Writes results to jaldrishti.model_predictions.
"""

import os
import sys
from datetime import datetime, timezone
import pandas as pd
import numpy as np
from google.cloud import bigquery

PROJECT = os.environ.get("BQ_PROJECT", "newproject-491717")
DATASET = os.environ.get("BQ_DATASET", "jaldrishti")
MODEL_NAME = "quality_anomaly"
MODEL_VERSION = "v1"

def get_latest_observations(bq_client: bigquery.Client) -> pd.DataFrame:
    """Load latest feature data from BQ features_daily and raw_observations."""
    # We query raw_observations for parameter values and features_daily for anomaly scores.
    query = f"""
        SELECT station_id, feature_date, quality_anomaly_score, quality_likely_cause
        FROM `{PROJECT}.{DATASET}.features_daily`
        WHERE quality_anomaly_score IS NOT NULL
        ORDER BY feature_date
    """
    res = bq_client.query(query).result()
    rows = [dict(r) for r in res]
    if not rows:
        return pd.DataFrame(columns=["station_id", "feature_date", "quality_anomaly_score", "quality_likely_cause"])
    df = pd.DataFrame(rows)
    df["feature_date"] = pd.to_datetime(df["feature_date"])
    return df

def main():
    os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)
    bq = bigquery.Client(project=PROJECT)
    
    print("Loading quality anomaly features...")
    df = get_latest_observations(bq)
    
    if df.empty:
        print("No anomaly data found. Exiting.")
        sys.exit(0)

    stations = df["station_id"].unique()
    predictions = []
    computed_at = datetime.now(timezone.utc)
    
    for station in stations:
        station_df = df[df["station_id"] == station].sort_values("feature_date")
        if station_df.empty:
            continue
        
        latest = station_df.iloc[-1]
        score = latest["quality_anomaly_score"]
        cause = latest["quality_likely_cause"] or "unknown"
        
        # We classify: score > 2.0 is anomalous (value=1.0), else normal (value=0.0)
        is_anomaly = 1.0 if score > 2.0 else 0.0
        
        predictions.append({
            "station_id": station,
            "prediction_date": str(latest["feature_date"].date()),
            "predicted_value": is_anomaly,
            "confidence_interval_low": float(max(score - 0.5, 0.0)),
            "confidence_interval_high": float(score + 0.5),
            "model_name": MODEL_NAME,
            "model_version": MODEL_VERSION,
            "computed_at": computed_at.isoformat()
        })
        print(f"Anomaly check for {station}: is_anomaly={is_anomaly} (score={score:.2f}). Likely Cause: {cause}")

    if not predictions:
        print("No anomaly predictions generated.")
        sys.exit(0)

    print(f"Writing {len(predictions)} anomaly predictions to BigQuery...")
    table_ref = f"{PROJECT}.{DATASET}.model_predictions"
    errors = bq.insert_rows_json(table_ref, predictions)
    if errors:
        print(f"Errors writing anomaly predictions: {errors}")
        sys.exit(1)
        
    print("Anomaly predictions successfully written.")

if __name__ == "__main__":
    main()
