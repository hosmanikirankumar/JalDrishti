#!/usr/bin/env python3
"""
JalDrishti — Composite Water Security Risk Score Model
======================================================
Computes a 0-100 risk score combining:
  - Reservoir drawdown (30% weight)
  - Rainfall deficit (30% weight)
  - Groundwater state (20% weight)
  - Census 2011 population served (20% weight)

Cites demographics from Census of India 2011.
Writes results to jaldrishti.model_predictions.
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
MODEL_NAME = "district_risk_score"
MODEL_VERSION = "v1"

THRESHOLDS_PATH = "sources/reference_thresholds.yaml"

def load_thresholds() -> dict:
    with open(THRESHOLDS_PATH) as f:
        return yaml.safe_load(f)

def get_latest_features(bq_client: bigquery.Client) -> pd.DataFrame:
    """Load latest feature record per station."""
    query = f"""
        WITH ranked AS (
            SELECT *,
                   ROW_NUMBER() OVER(PARTITION BY station_id ORDER BY feature_date DESC) as rn
            FROM `{PROJECT}.{DATASET}.features_daily`
        )
        SELECT station_id, feature_date, reservoir_level_m, rolling_7d_drawdown_rate,
               rainfall_deficit_pct, groundwater_trend_class, quality_anomaly_score
        FROM ranked
        WHERE rn = 1
    """
    res = bq_client.query(query).result()
    rows = [dict(r) for r in res]
    if not rows:
        return pd.DataFrame(columns=[
            "station_id", "feature_date", "reservoir_level_m", 
            "rolling_7d_drawdown_rate", "rainfall_deficit_pct", 
            "groundwater_trend_class", "quality_anomaly_score"
        ])
    df = pd.DataFrame(rows)
    df["feature_date"] = pd.to_datetime(df["feature_date"])
    return df

def compute_composite_risk(row: pd.Series, thresholds: dict) -> dict:
    """Compute 0-100 risk score and rank top contributing factors."""
    station_id = row["station_id"]
    
    # 1. Fetch population weight (Census 2011)
    pop_cfg = thresholds.get("district_populations", {}).get(station_id, {})
    population = pop_cfg.get("population", 500000) # Default nominal if not in list
    pop_citation = pop_cfg.get("source_citation", "Nominal default population estimate")
    
    # Scale population logarithmically between 100k and 10M
    pop_score = float(np.clip((np.log10(population) - 5) / (7 - 5) * 100, 0, 100))
    
    # 2. Drawdown component (negative drawdown = decline)
    dd_rate = row.get("rolling_7d_drawdown_rate")
    if pd.isna(dd_rate) or dd_rate >= 0:
        dd_score = 0.0
    else:
        # Scale drawdown up to 2m/day decline
        dd_score = float(np.clip(abs(dd_rate) / 2.0 * 100, 0, 100))
        
    # 3. Rainfall deficit component
    deficit = row.get("rainfall_deficit_pct")
    if pd.isna(deficit):
        deficit_score = 0.0
    else:
        # positive deficit indicates shortage
        deficit_score = float(np.clip(deficit, 0, 100))
        
    # 4. Groundwater class component
    gw_class = row.get("groundwater_trend_class")
    gw_map = {
        "Safe": 10.0,
        "Semi-Critical": 40.0,
        "Critical": 80.0,
        "Over-Exploited": 100.0
    }
    gw_score = gw_map.get(gw_class, 20.0)

    # 5. Composite Score Calculation
    # Weights: drawdown (30%), deficit (30%), groundwater (20%), population (20%)
    score = (dd_score * 0.30) + (deficit_score * 0.30) + (gw_score * 0.20) + (pop_score * 0.20)
    score = float(round(score, 1))

    # Identify contributing factors
    factors = []
    if dd_score > 30:
        factors.append(f"Water drawdown rate ({round(dd_score, 1)}%)")
    if deficit_score > 30:
        factors.append(f"Rainfall deficit ({round(deficit_score, 1)}%)")
    if gw_score > 50:
        factors.append(f"Groundwater state is {gw_class} ({gw_score}%)")
    if pop_score > 50:
        factors.append(f"Large population served: {population:,} (Census 2011)")

    if not factors:
        factors.append("Baseline nominal conditions")
        
    rationale = f"Composite risk score: {score}. Factors: " + ", ".join(factors) + f" (Census citation: {pop_citation})"

    return {
        "station_id": station_id,
        "prediction_date": row["feature_date"].date(),
        "predicted_value": score,
        "confidence_interval_low": float(max(score - 10.0, 0.0)),
        "confidence_interval_high": float(min(score + 10.0, 100.0)),
        "rationale": rationale
    }

def main():
    os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)
    bq = bigquery.Client(project=PROJECT)
    
    thresholds = load_thresholds()
    print("Loading latest station features...")
    df = get_latest_features(bq)
    
    if df.empty:
        print("No latest features found. Exiting.")
        sys.exit(0)
        
    predictions = []
    computed_at = datetime.now(timezone.utc)
    
    for _, row in df.iterrows():
        res = compute_composite_risk(row, thresholds)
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
        print(f"Risk Score for {res['station_id']}: {res['predicted_value']}. Rationale: {res['rationale']}")

    if not predictions:
        print("No risk score predictions generated.")
        sys.exit(0)

    print(f"Writing {len(predictions)} risk scores to BigQuery...")
    table_ref = f"{PROJECT}.{DATASET}.model_predictions"
    errors = bq.insert_rows_json(table_ref, predictions)
    if errors:
        print(f"Errors writing risk scores: {errors}")
        sys.exit(1)
        
    print("Risk scores successfully written.")

if __name__ == "__main__":
    main()
