#!/usr/bin/env python3
"""
JalDrishti — Groundwater Agent (sa-agent-groundwater)
======================================================
Retrieves groundwater extraction categories and aquifer trends.
"""

from framework import BaseAgent, PROJECT, DATASET

class GroundwaterAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Groundwater Agent",
            service_account="sa-agent-groundwater",
            system_instruction=(
                "You are the Groundwater Agent. Your role is to look up district/block "
                "groundwater trends and stages of extraction against GEC-2015 limits."
            )
        )
        
    def get_groundwater_status(self, station_id: str) -> dict:
        self.check_permissions("features_daily", "read")
        query = f"""
            SELECT station_id, feature_date, groundwater_trend_class, rainfall_deficit_pct
            FROM `{PROJECT}.{DATASET}.features_daily`
            WHERE station_id = '{station_id}' AND groundwater_trend_class IS NOT NULL
            ORDER BY feature_date DESC
            LIMIT 1
        """
        res = list(self.bq.query(query).result())
        if not res:
            return {"error": f"No groundwater classification found for {station_id}."}
        row = dict(res[0])
        row["feature_date"] = str(row["feature_date"])
        return row
