#!/usr/bin/env python3
"""
JalDrishti — Orchestrator Agent (sa-agent-orchestrator)
=======================================================
Routes user query requests to specific specialists (forecasting, anomaly, advisory, allocation).
"""

from framework import BaseAgent
from forecasting_agent import ForecastingAgent
from anomaly_agent import AnomalyAgent
from groundwater_agent import GroundwaterAgent
from allocation_agent import AllocationAgent
from advisory_agent import AdvisoryAgent
from research_agent import ResearchAgent

class OrchestratorAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Orchestrator Agent",
            service_account="sa-agent-orchestrator",
            system_instruction=(
                "You are the Orchestrator Agent. Your role is to coordinate and delegate "
                "tasks to specific specialist sub-agents (forecasting, anomaly, advisory, allocation, research)."
            )
        )
        self.forecast = ForecastingAgent()
        self.anomaly = AnomalyAgent()
        self.groundwater = GroundwaterAgent()
        self.allocation = AllocationAgent()
        self.advisory = AdvisoryAgent()
        self.research = ResearchAgent()

        
    def process_water_crisis_query(self, station_id: str, query: str, total_water: float) -> dict:
        """
        Coordinates full advisory workflow:
        1. Fetch current forecasts & anomalies.
        2. Execute the deterministic allocation simulation (with what-if stress inputs).
        3. Match guidelines via RAG (policy search).
        4. Produce and write a grounded draft water policy advisory.
        """
        print(f"\n[{self.name}] Initiating crisis orchestration for station={station_id}...")
        
        # 1. Fetch telemetry & forecasts
        forecast_res = self.forecast.get_station_depletion_forecast(station_id)
        anomaly_res = self.anomaly.get_latest_anomalies(station_id)
        
        # 2. Get baseline or stressed demands
        # Simulate demands (e.g. domestic, industrial, agricultural)
        domestic_demand = 30.0
        industrial_demand = 20.0
        agricultural_demand = 50.0
        
        # If query has stress keywords like 'what-if' or 'deficit'
        is_stress = "drops" in query.lower() or "deficit" in query.lower() or "what if" in query.lower()
        if is_stress:
            # what-if scenario: reduce available water by 40%
            water_avail = total_water * 0.60
            scenario = "what_if:rainfall_drops_20_percent"
        else:
            water_avail = total_water
            scenario = "baseline"
            
        # 3. Call allocation optimizer tool
        alloc_res = self.allocation.simulate_allocation(
            total_available=water_avail,
            domestic_demand=domestic_demand,
            industrial_demand=industrial_demand,
            agricultural_demand=agricultural_demand,
            domestic_min_pct=1.0 # Protect 100% of domestic minimum
        )
        
        # 4. Search policy corpus (RAG)
        rag_query = "water priorities domestic minimum LPCD drought triggers"
        rag_matches = self.advisory.query_policy_corpus(rag_query)
        
        # Build grounded rationale
        grounded_source = "None"
        grounded_text = "No policy guidelines matched."
        if rag_matches:
            grounded_source = rag_matches[0]["source"]
            grounded_text = rag_matches[0]["content"]
            
        # 4b. Consult Research Agent for live location data if keywords present
        live_data = None
        if any(w in query.lower() for w in ["potomac", "willamette", "delhi", "bangalore", "mumbai", "portland", "location", "lat", "lon"]):
            live_data = self.research.resolve_location(query)
            
        # Build rationale including Research Agent telemetry
        research_citation = ""
        if live_data:
            research_citation = (
                f"\n[Real-Time Live Feed] Location: {live_data['location_name']}. "
                f"Metric: {live_data['metric_name']} = {live_data['metric_value']} {live_data['metric_unit']}. "
                f"Source: {live_data['source']} at {live_data['timestamp']}."
            )

            
        rationale = (
            f"Under scenario '{scenario}', total water available is {water_avail:.1f} units. "
            f"Allocated: Domestic {alloc_res['allocated']['domestic']:.1f} units (satisfaction: {alloc_res['satisfaction_pct']['domestic_pct']:.1f}%), "
            f"Industrial {alloc_res['allocated']['industrial']:.1f} units ({alloc_res['satisfaction_pct']['industrial_pct']:.1f}%), "
            f"Agricultural {alloc_res['allocated']['agricultural']:.1f} units ({alloc_res['satisfaction_pct']['agricultural_pct']:.1f}%). "
            f"Domestic minimum priority held: {alloc_res['domestic_constraint_held']}. "
            f"Grounded policy citation ({grounded_source}): \"{grounded_text}\""
            f"{research_citation}"
        )

        
        # 5. Write draft recommendation to BQ
        draft_row = self.advisory.draft_recommendation(
            basin_id=station_id,
            scenario=scenario,
            splits=alloc_res["satisfaction_pct"],
            rationale=rationale
        )
        
        return {
            "orchestration_status": "SUCCESS",
            "scenario": scenario,
            "forecast": forecast_res,
            "anomalies": anomaly_res,
            "allocation": alloc_res,
            "grounding_chunk": grounded_text,
            "grounding_source": grounded_source,
            "draft_recommendation": draft_row
        }
