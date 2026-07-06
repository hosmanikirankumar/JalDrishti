#!/usr/bin/env python3
"""
JalDrishti — Advisory Agent (sa-agent-advisory)
===============================================
Generates water advisories grounded in real policy SOP documents.
Writes draft recommendations to BQ allocation_recommendations (approved_by_human=False).
"""

import uuid
from datetime import datetime, timezone
from framework import BaseAgent, GroundingEngine, PROJECT, DATASET

class AdvisoryAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Advisory Agent",
            service_account="sa-agent-advisory",
            system_instruction=(
                "You are the Advisory Agent. Your role is to formulate water advisories "
                "grounded strictly in the retrieved policy manuals. You must cite your source documents."
            )
        )
        self.rag = GroundingEngine()
        
    def query_policy_corpus(self, query: str) -> list[dict]:
        """Search the local grounding corpus."""
        return self.rag.query(query, top_k=2)
        
    def draft_recommendation(self, basin_id: str, scenario: str, splits: dict, rationale: str) -> dict:
        """Writes a draft allocation recommendation to BigQuery."""
        self.check_permissions("allocation_recommendations", "write")
        
        recommendation_id = str(uuid.uuid4())
        generated_at = datetime.now(timezone.utc)
        
        row = {
            "recommendation_id": recommendation_id,
            "basin_id": basin_id,
            "generated_at": generated_at.isoformat(),
            "scenario": scenario,
            "domestic_share_pct": float(splits.get("domestic_pct", 0.0)),
            "agriculture_share_pct": float(splits.get("agricultural_pct", 0.0)),
            "industrial_share_pct": float(splits.get("industrial_pct", 0.0)),
            "rationale_text": rationale,
            "approved_by_human": False,
            "approved_at": None
        }
        
        table_ref = f"{PROJECT}.{DATASET}.allocation_recommendations"
        errors = self.bq.insert_rows_json(table_ref, [row])
        if errors:
            raise RuntimeError(f"Failed to write recommendation: {errors}")
            
        print(f"[{self.name}] Written DRAFT recommendation {recommendation_id} to BQ (approved_by_human=False)")
        return row
