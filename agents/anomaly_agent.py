#!/usr/bin/env python3
"""
JalDrishti — Anomaly & Quality Agent (sa-agent-anomaly)
========================================================
Retrieves water quality anomalies and tags their likely cause.
"""

from framework import BaseAgent, PROJECT, DATASET

class AnomalyAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Anomaly Agent",
            service_account="sa-agent-anomaly",
            system_instruction=(
                "You are the Anomaly Agent. Your role is to look up water quality anomaly "
                "scores and explain their tagged likely causes (runoff, discharge, sewage)."
            )
        )
        
    def get_latest_anomalies(self, station_id: str) -> list[dict]:
        """Retrieve recent anomalies for a given station."""
        self.check_permissions("features_daily", "read")
        query = f"""
            SELECT f.station_id, f.feature_date, f.quality_anomaly_score, f.quality_likely_cause,
                   p.predicted_value as is_anomaly
            FROM `{PROJECT}.{DATASET}.features_daily` f
            LEFT JOIN `{PROJECT}.{DATASET}.model_predictions` p
              ON f.station_id = p.station_id AND f.feature_date = p.prediction_date
             AND p.model_name = 'quality_anomaly'
            WHERE f.station_id = '{station_id}'
            ORDER BY f.feature_date DESC
            LIMIT 5
        """

        res = list(self.bq.query(query).result())
        out = []
        for r in res:
            row = dict(r)
            row["feature_date"] = str(row["feature_date"])
            out.append(row)
        return out
