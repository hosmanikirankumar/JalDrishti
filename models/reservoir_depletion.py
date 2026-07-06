#!/usr/bin/env python3
"""
JalDrishti — Reservoir/Stream Depletion Forecast Model
======================================================
Predicts days-until-critical-threshold (e.g., 0.0m level or gage height) per station.
Outputs confidence intervals and dynamically computes the N-years basis phrase.
Writes results to jaldrishti.model_predictions.
"""

import os
import sys
from datetime import datetime, timezone, timedelta
import pandas as pd
import numpy as np
from google.cloud import bigquery

PROJECT = os.environ.get("BQ_PROJECT", "newproject-491717")
DATASET = os.environ.get("BQ_DATASET", "jaldrishti")
MODEL_NAME = "reservoir_depletion"
MODEL_VERSION = "v1"

def get_historical_data(bq_client: bigquery.Client) -> pd.DataFrame:
    """Load historical gauge height and reservoir level features."""
    query = f"""
        SELECT station_id, feature_date, reservoir_level_m, rolling_7d_drawdown_rate
        FROM `{PROJECT}.{DATASET}.features_daily`
        WHERE reservoir_level_m IS NOT NULL
        ORDER BY feature_date
    """
    res = bq_client.query(query).result()
    rows = [dict(r) for r in res]
    if not rows:
        return pd.DataFrame(columns=["station_id", "feature_date", "reservoir_level_m", "rolling_7d_drawdown_rate"])
    df = pd.DataFrame(rows)
    df["feature_date"] = pd.to_datetime(df["feature_date"])
    return df

def forecast_station_depletion(station_id: str, df: pd.DataFrame, target_val: float = 0.0) -> dict:
    """
    Predict days until level reaches target_val (default 0.0m).
    Computes basis phrase dynamically based on dataset duration.
    """
    station_df = df[df["station_id"] == station_id].sort_values("feature_date")
    if station_df.empty:
        return None

    # Get latest observed state
    latest_row = station_df.iloc[-1]
    latest_level = latest_row["reservoir_level_m"]
    latest_date = latest_row["feature_date"]
    
    # Calculate dataset timespan (N years)
    date_range = station_df["feature_date"].max() - station_df["feature_date"].min()
    days_span = max(date_range.days, 1)
    n_years = round(days_span / 365.25, 2)
    basis_phrase = f"based on {n_years} years of comparable seasons"

    # Fetch drawdown rates to get mean and variance
    drawdown_rates = station_df["rolling_7d_drawdown_rate"].dropna()
    
    if drawdown_rates.empty or latest_level <= target_val:
        # Already below target or no drawdown pattern
        return {
            "station_id": station_id,
            "prediction_date": latest_date.date(),
            "predicted_value": 0.0,
            "confidence_interval_low": 0.0,
            "confidence_interval_high": 0.0,
            "basis": basis_phrase
        }

    # Mean drawdown rate (m/day). A negative drawdown rate means water is dropping.
    # Note: in compute_features, drawdown = (today - 7d_ago)/7.
    # If level is dropping, drawdown is negative.
    mean_drawdown = drawdown_rates.mean()
    std_drawdown = drawdown_rates.std() if len(drawdown_rates) > 1 else 0.0
    
    # We care about depletion, which happens when water level is declining (rate < 0)
    # If the mean rate is positive or zero, assume a very small nominal decline to avoid division by zero
    decline_rate = -mean_drawdown if mean_drawdown < 0 else 0.01
    decline_std = std_drawdown if std_drawdown > 0 else 0.005

    # Days remaining = (latest_level - target_val) / decline_rate
    days_rem = (latest_level - target_val) / decline_rate
    
    # Compute confidence intervals based on standard deviation of drawdown
    # Use 95% confidence bounds (1.96 * std)
    min_decline = max(decline_rate - 1.96 * decline_std, 0.001)
    max_decline = decline_rate + 1.96 * decline_std
    
    days_high = (latest_level - target_val) / min_decline
    days_low = (latest_level - target_val) / max_decline

    return {
        "station_id": station_id,
        "prediction_date": latest_date.date(),
        "predicted_value": float(round(days_rem, 1)),
        "confidence_interval_low": float(round(days_low, 1)),
        "confidence_interval_high": float(round(days_high, 1)),
        "basis": basis_phrase
    }

def main():
    os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)
    bq = bigquery.Client(project=PROJECT)
    
    print("Loading historical features...")
    df = get_historical_data(bq)
    if df.empty:
        print("No historical data found in features_daily. Running with empty fallback.")
        sys.exit(0)

    stations = df["station_id"].unique()
    print(f"Found {len(stations)} stations to forecast.")
    
    predictions = []
    computed_at = datetime.now(timezone.utc)
    
    for station in stations:
        pred = forecast_station_depletion(station, df)
        if pred:
            predictions.append({
                "station_id": pred["station_id"],
                "prediction_date": str(pred["prediction_date"]),
                "predicted_value": pred["predicted_value"],
                "confidence_interval_low": pred["confidence_interval_low"],
                "confidence_interval_high": pred["confidence_interval_high"],
                "model_name": MODEL_NAME,
                "model_version": MODEL_VERSION,
                "computed_at": computed_at.isoformat()
            })
            print(f"Forecast for {pred['station_id']}: {pred['predicted_value']} days ({pred['basis']})")
            
    if not predictions:
        print("No predictions generated.")
        sys.exit(0)
        
    print(f"Writing {len(predictions)} forecasts to BigQuery...")
    table_ref = f"{PROJECT}.{DATASET}.model_predictions"
    errors = bq.insert_rows_json(table_ref, predictions)
    if errors:
        print(f"Errors writing forecasts: {errors}")
        sys.exit(1)
        
    print("Forecasts successfully written.")

if __name__ == "__main__":
    main()
