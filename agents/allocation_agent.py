#!/usr/bin/env python3
"""
JalDrishti — Allocation Agent (sa-agent-allocation)
====================================================
Runs constrained sector-water allocations under dry/drought conditions.
CRITICAL CONSTRAINT: The allocation splits are calculated by the deterministic
optimizer in backend/optimizer.py, NOT by LLM text logic. The agent calls this optimizer as a tool.
"""

import sys
from pathlib import Path
from framework import BaseAgent

# Add backend directory to path to import optimizer
sys.path.append(str(Path(__file__).parent.parent / "backend"))
from optimizer import optimize_allocation

class AllocationAgent(BaseAgent):
    def __init__(self):
        super().__init__(
            name="Allocation Agent",
            service_account="sa-agent-allocation",
            system_instruction=(
                "You are the Allocation Agent. Your role is to determine water distribution splits "
                "across sectors during stress. CRITICAL: You MUST use the deterministic optimizer tool "
                "to calculate all allocations. Never compute water splits using your own reasoning or text."
            )
        )
        self.optimizer_invoked = False

    def simulate_allocation(
        self,
        total_available: float,
        domestic_demand: float,
        industrial_demand: float,
        agricultural_demand: float,
        domestic_min_pct: float = 1.0
    ) -> dict:
        """
        Runs the sector-allocation optimizer as a tool.
        Ensures a fair distribution waterfall (domestic protected minimum first).
        """
        print(f"[{self.name}] Calling deterministic optimizer.py tool...")
        self.optimizer_invoked = True
        
        result = optimize_allocation(
            total_available=total_available,
            domestic_demand=domestic_demand,
            industrial_demand=industrial_demand,
            agricultural_demand=agricultural_demand,
            domestic_min_pct=domestic_min_pct
        )
        return result
