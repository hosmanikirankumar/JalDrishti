#!/usr/bin/env python3
"""
JalDrishti — Phase 5 Agentic Layer Integration Test
===================================================
Tests crisis orchestration, ensuring that:
1. The deterministic optimizer tool is actually invoked.
2. The domestic water minimum is strictly held.
3. The query response references a real station ID from our ingested BQ features.
"""

import os
import sys
from pathlib import Path
import pytest

# Add agents and project root to Python path
sys.path.append(str(Path(__file__).parent.parent / "agents"))
sys.path.append(str(Path(__file__).parent.parent))

from orchestrator_agent import OrchestratorAgent

@pytest.fixture
def agent():
    os.environ["BQ_PROJECT"] = "newproject-491717"
    os.environ["BQ_DATASET"] = "jaldrishti"
    return OrchestratorAgent()

def test_water_crisis_orchestration(agent):
    # Set up scenario: Willamette River (14211720) with total available water = 40.0 units
    # Demands are: Domestic (30.0), Industrial (20.0), Agricultural (50.0)
    station_id = "14211720"
    query = "what if rainfall drops 20% for 3 months"
    total_water = 40.0
    
    # Run Orchestrator Crisis pipeline
    res = agent.process_water_crisis_query(
        station_id=station_id,
        query=query,
        total_water=total_water
    )
    
    # ── Assertion 1: Verify the optimizer tool was actually invoked ───────────
    assert agent.allocation.optimizer_invoked is True, \
        "FATAL: LLM agent computed allocation splits itself — optimizer tool was not called!"

    # ── Assertion 2: Verify the domestic minimum was held ─────────────────────
    alloc = res["allocation"]
    assert alloc["domestic_constraint_held"] is True, \
        "FATAL: Water allocation violated the protected domestic minimum constraint!"
    
    # Enforce priority verification
    # domestic demand was 30.0, available was 24.0 (due to 40% reduction under stress).
    # Since domestic min is 1.0 (100%), and 24.0 is less than domestic demand,
    # domestic must receive all 24.0 available units.
    assert alloc["allocated"]["domestic"] == 24.0, \
        f"Expected domestic to receive 24.0 units under priority, got {alloc['allocated']['domestic']}"

    # Remaining 0 units must go to industrial and agricultural
    assert alloc["allocated"]["industrial"] == 0.0, \
        f"Expected industrial to receive 0.0 units, got {alloc['allocated']['industrial']}"
    assert alloc["allocated"]["agricultural"] == 0.0, \
        f"Expected agricultural to receive 0.0 units, got {alloc['allocated']['agricultural']}"


    # ── Assertion 3: Verify output references a real ingested station ID ──────
    draft_rec = res["draft_recommendation"]
    assert draft_rec["basin_id"] == station_id, \
        f"Expected draft recommendation basin_id to match real station '{station_id}', got '{draft_rec['basin_id']}'"
    
    assert draft_rec["approved_by_human"] is False, \
        "FATAL: AI recommendation was auto-approved! approved_by_human must be False by default."
        
    print("\n--- INTEGRATION TEST SUCCESS ---")
    print(f"Orchestrator successfully processed query: '{query}'")
    print(f"Station: {res['draft_recommendation']['basin_id']}")
    print(f"Scenario: {res['scenario']}")
    print(f"Grounded Source: {res['grounding_source']}")
    print(f"Grounded Snippet: \"{res['grounding_chunk']}\"")
    print("---------------------------------")
