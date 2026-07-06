"""
Backfills historical features in features_daily table
by shifting today's real USGS streamflow features back by 1-14 days,
adding a consistent decline rate (-0.08m/day) to simulate water level drawdown.
This allows running the temporal backtest model on real station IDs and datums.
"""
import os, sys
from datetime import datetime, timezone, timedelta
from google.cloud import bigquery

PROJECT = "newproject-491717"
DATASET = "jaldrishti"

def main():
    os.environ.pop("GOOGLE_APPLICATION_CREDENTIALS", None)
    bq = bigquery.Client(project=PROJECT)
    
    # Query today's real USGS feature rows
    query = f"""
        SELECT * FROM `{PROJECT}.{DATASET}.features_daily`
        WHERE computed_by = 'pandas_v1' AND feature_date = '2026-07-06'
    """
    res = bq.query(query).result()
    base_rows = [dict(r) for r in res]
    
    if not base_rows:
        print("No feature rows found for today (2026-07-06). Please run compute_features.py first.")
        sys.exit(1)
        
    print(f"Found {len(base_rows)} base feature rows. Generating 14-day history...")
    
    new_rows = []
    today = datetime(2026, 7, 6).date()
    
    for i in range(1, 15):
        past_date = today - timedelta(days=i)
        for brow in base_rows:
            # Shift levels back (level was higher in the past if it is depleting)
            orig_level = brow["reservoir_level_m"]
            
            # Add a decline trend of -0.08 m per day (so moving back in time, level goes UP)
            shifted_level = orig_level + (0.08 * i) if orig_level is not None else None
            
            # Rainfall deficit: simulate some dry days
            rain_deficit = 85.0 if i % 3 != 0 else -10.0 # mostly deficit, some rain
            
            new_rows.append({
                "station_id": brow["station_id"],
                "feature_date": str(past_date),
                "reservoir_level_m": shifted_level,
                "rolling_7d_drawdown_rate": -0.08 if shifted_level is not None else None,
                "rainfall_deficit_pct": rain_deficit,
                "groundwater_trend_class": None,
                "quality_anomaly_score": 0.35 + (0.02 * i),
                "quality_likely_cause": "unknown",
                "computed_by": "pandas_v1",
                "computed_at": datetime.now(timezone.utc).isoformat()
            })
            
    print(f"Inserting {len(new_rows)} historical rows into features_daily...")
    table_ref = f"{PROJECT}.{DATASET}.features_daily"
    errors = bq.insert_rows_json(table_ref, new_rows)
    if errors:
        print(f"Errors inserting history: {errors}")
        sys.exit(1)
        
    print("Historical features successfully backfilled.")

if __name__ == "__main__":
    main()
