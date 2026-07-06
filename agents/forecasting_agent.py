#!/usr/bin/env python3
"""
JalDrishti — Forecasting Agent (sa-agent-forecasting)
=====================================================
Reads reservoir level depletion countdowns and forecasts from BigQuery.
"""

from framework import BaseAgent, PROJECT, DATASET

class ForecastingAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Forecasting Agent",
            service_account="sa-agent-forecasting",
            system_instruction=(
                "You are the Forecasting Agent. Your role is to retrieve water depletion forecasts "
                "and stream depletion days remaining. You have read-only access to BQ tables."
            )
        )
        
    def get_station_depletion_forecast(self, station_id: str) -> dict:
        """Retrieve latest depletion forecast for a station."""
        self.check_permissions("features_daily", "read")
        query = f"""
            SELECT station_id, prediction_date, predicted_value as days_remaining,
                   confidence_interval_low, confidence_interval_high, computed_at
            FROM `{PROJECT}.{DATASET}.model_predictions`
            WHERE station_id = '{station_id}' AND model_name = 'reservoir_depletion'
            ORDER BY prediction_date DESC
            LIMIT 1
        """
        res = list(self.bq.query(query).result())
        if not res:
            return {"error": f"No forecast found for station {station_id}."}
        row = dict(res[0])
        row["prediction_date"] = str(row["prediction_date"])
        row["computed_at"] = row["computed_at"].isoformat()
        return row
