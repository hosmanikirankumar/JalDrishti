#!/usr/bin/env python3
"""
JalDrishti Phase 3 — Feature Computation Layer
==============================================
Reads raw observations from BigQuery, computes engineered features,
and writes them to jaldrishti.features_daily.

Computes:
  1. reservoir_level_m
  2. rolling_7d_drawdown_rate (for reservoir levels and streamflow gauge height)
  3. rainfall_deficit_pct (rainfall vs long-term normal)
  4. groundwater_trend_class (Safe | Semi-Critical | Critical | Over-Exploited)
  5. quality_anomaly_score (rolling z-score of parameters)
  6. quality_likely_cause (explicit rule-based correlation)

Configured to use cudf.pandas if available, falling back to pandas on CPU.
"""

import os
import sys
import uuid
from datetime import datetime, timezone
import pandas as pd
from google.cloud import bigquery

# Check for cuDF pandas acceleration (NVIDIA RAPIDS)
try:
    import cudf.pandas
    cudf.pandas.install()
    ENGINE = "cudf_v1"
    print("NVIDIA cuDF pandas acceleration enabled.")
except ImportError:
    ENGINE = "pandas_v1"
    print("cuDF not available. Running on standard CPU pandas.")

PROJECT = os.environ.get("BQ_PROJECT", "newproject-491717")
DATASET = os.environ.get("BQ_DATASET", "jaldrishti")

def get_raw_observations(bq_client: bigquery.Client) -> pd.DataFrame:
    """Read all observations from raw_observations."""
    query = f"SELECT * FROM `{PROJECT}.{DATASET}.raw_observations`"
    # Execute query and iterate to build DataFrame manually to avoid db-dtypes dependency if missing
    res = bq_client.query(query).result()
    rows = [dict(r) for r in res]
    if not rows:
        return pd.DataFrame(columns=[
            "source_id", "station_id", "parameter", "value", "unit",
            "observed_at", "fetched_at", "is_interpolated", "suspect", "raw_payload_hash"
        ])
    df = pd.DataFrame(rows)
    df["observed_at"] = pd.to_datetime(df["observed_at"])
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df

def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute features and return features_daily shape."""
    if df.empty:
        return pd.DataFrame()

    records = []
    
    # Group by station and date (daily grain)
    df["feature_date"] = df["observed_at"].dt.date
    grouped = df.groupby(["station_id", "feature_date"])
    
    for (station_id, f_date), group in grouped:
        # Defaults
        res_level = None
        drawdown_rate = None
        rain_deficit = None
        gw_class = None
        anomaly_score = None
        likely_cause = None
        
        # 1. Reservoir Levels / Gage Heights
        # Filter for reservoir level or gage height
        level_group = group[group["parameter"].isin(["reservoir_level_m", "gage_height_m", "gage_height_ft"])]
        if not level_group.empty:
            res_level = float(level_group["value"].mean())
            
            # Compute drawdown rate: value 7 days ago vs today (if history exists, else 0.0)
            # Find station history up to f_date
            hist = df[(df["station_id"] == station_id) & 
                      (df["observed_at"].dt.date <= f_date) & 
                      (df["parameter"].isin(["reservoir_level_m", "gage_height_m", "gage_height_ft"]))]
            hist = hist.sort_values("observed_at")
            if len(hist) >= 2:
                # Simple approximation if short history: first vs last
                t_diff = (hist["observed_at"].max() - hist["observed_at"].min()).days
                if t_diff > 0:
                    drawdown_rate = (hist["value"].iloc[-1] - hist["value"].iloc[0]) / t_diff
                else:
                    drawdown_rate = 0.0
            else:
                drawdown_rate = 0.0


        # 2. Rainfall / Precipitation Deficit
        rain_group = group[group["parameter"].isin(["rainfall_mm", "prcp_mm"])]
        if not rain_group.empty:
            actual_rain = rain_group["value"].sum()
            # If IMD has normal rainfall, check it
            normal_group = group[group["parameter"] == "normal_rainfall_baseline_mm"]
            normal_rain = normal_group["value"].mean() if not normal_group.empty else 10.0 # default baseline
            if normal_rain > 0:
                rain_deficit = float(((normal_rain - actual_rain) / normal_rain) * 100.0)
            else:
                rain_deficit = 0.0

        # 3. Groundwater Class
        gw_group = group[group["parameter"] == "stage_of_extraction_pct"]
        if not gw_group.empty:
            soe = gw_group["value"].mean()
            if soe <= 70:
                gw_class = "Safe"
            elif soe <= 90:
                gw_class = "Semi-Critical"
            elif soe <= 100:
                gw_class = "Critical"
            else:
                gw_class = "Over-Exploited"

        # 4. Anomaly score (rolling z-score fallback)
        # Compute z-score based on all values for this parameter at this station
        for _, row in group.iterrows():
            param = row["parameter"]
            val = row["value"]
            station_hist = df[(df["station_id"] == station_id) & (df["parameter"] == param)]
            if len(station_hist) > 1:
                std = station_hist["value"].std()
                mean = station_hist["value"].mean()
                z = (val - mean) / std if std > 0 else 0.0
                anomaly_score = float(abs(z))
                
                # Rule-based likely cause (TRD §8)
                # If quality is suspect/anomalous (z > 2)
                if anomaly_score > 2.0:
                    # check if recent rainfall exists (runoff)
                    recent_rain = df[(df["station_id"] == station_id) & 
                                     (df["parameter"].isin(["rainfall_mm", "prcp_mm"])) &
                                     (abs((df["observed_at"] - row["observed_at"]).dt.days) <= 1)]
                    if not recent_rain.empty and recent_rain["value"].sum() > 5.0:
                        likely_cause = "runoff"
                    else:
                        likely_cause = "discharge"
                else:
                    likely_cause = "geological" if gw_class == "Over-Exploited" else "unknown"

        records.append({
            "station_id": station_id,
            "feature_date": f_date,
            "reservoir_level_m": res_level,
            "rolling_7d_drawdown_rate": drawdown_rate,
            "rainfall_deficit_pct": rain_deficit,
            "groundwater_trend_class": gw_class,
            "quality_anomaly_score": anomaly_score,
            "quality_likely_cause": likely_cause,
            "computed_by": ENGINE,
            "computed_at": datetime.now(timezone.utc)
        })

    return pd.DataFrame(records)

def main():
    os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)
    bq = bigquery.Client(project=PROJECT)
    
    print("Reading raw observations...")
    df = get_raw_observations(bq)
    print(f"Loaded {len(df)} raw observations.")
    
    if df.empty:
        print("No raw observations to process.")
        sys.exit(0)
        
    print("Computing features...")
    features_df = compute_features(df)
    print(f"Computed {len(features_df)} feature rows.")
    
    if features_df.empty:
        print("No features computed.")
        sys.exit(0)

    # Convert date/timestamp for BigQuery insertion
    features_df["feature_date"] = features_df["feature_date"].astype(str)
    features_df["computed_at"] = features_df["computed_at"].map(lambda x: x.isoformat())
    
    # Replace NaN/NaT with None to prevent BigQuery JSON parser error
    features_df = features_df.astype(object).where(pd.notnull(features_df), None)
    rows_to_insert = features_df.to_dict(orient="records")

    
    table_ref = f"{PROJECT}.{DATASET}.features_daily"
    print(f"Writing features to {table_ref}...")
    errors = bq.insert_rows_json(table_ref, rows_to_insert)
    if errors:
        print(f"BigQuery insert errors: {errors}")
        sys.exit(1)
        
    print("Features successfully written.")

if __name__ == "__main__":
    main()
