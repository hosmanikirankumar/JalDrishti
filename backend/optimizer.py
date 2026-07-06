#!/usr/bin/env python3
"""
JalDrishti — Deterministic Sector Water Optimizer
==================================================
Deterministic constrained optimization function.
Priority waterfall rules:
  1. Domestic protected minimum is satisfied first.
  2. Industrial critical demand is satisfied next.
  3. Remaining water goes to agriculture (irrigation).

Guarantees the domestic minimum constraint holds by design.
Called as a tool by allocation_agent.py.
"""

def optimize_allocation(
    total_available: float,
    domestic_demand: float,
    industrial_demand: float,
    agricultural_demand: float,
    domestic_min_pct: float = 1.0,
) -> dict:
    """
    Allocates water across sectors based on strict priority waterfall.
    - domestic_min_pct: fraction of domestic demand that MUST be met first (default 1.0 = 100%)
    """
    allocated = {"domestic": 0.0, "industrial": 0.0, "agricultural": 0.0}
    remaining = max(total_available, 0.0)

    # 1. Domestic Minimum Protection
    # Enforce minimum domestic allocation first
    domestic_min = domestic_demand * domestic_min_pct
    allocated["domestic"] = min(domestic_min, remaining)
    remaining -= allocated["domestic"]

    # 2. Industrial Critical Demand
    # Next priority is critical industrial demand
    allocated["industrial"] = min(industrial_demand, remaining)
    remaining -= allocated["industrial"]

    # 3. Remaining Domestic Demand
    # Fully satisfy domestic demand if water is still available
    extra_domestic = max(domestic_demand - allocated["domestic"], 0.0)
    allocated["domestic"] += min(extra_domestic, remaining)
    remaining -= min(extra_domestic, remaining)

    # 4. Agricultural / Irrigation Demand
    # Final priority is agricultural use
    allocated["agricultural"] = min(agricultural_demand, remaining)
    remaining -= allocated["agricultural"]

    # Compute satisfaction rates
    satisfaction = {
        "domestic_pct": float(round((allocated["domestic"] / domestic_demand * 100.0) if domestic_demand > 0 else 100.0, 1)),
        "industrial_pct": float(round((allocated["industrial"] / industrial_demand * 100.0) if industrial_demand > 0 else 100.0, 1)),
        "agricultural_pct": float(round((allocated["agricultural"] / agricultural_demand * 100.0) if agricultural_demand > 0 else 100.0, 1)),
    }

    # Verify if constraint held
    # Constraint holds if the allocated domestic water matches the expected minimum (or available total if total < minimum)
    expected_min = min(domestic_min, total_available)
    constraint_held = allocated["domestic"] >= (expected_min - 1e-5)

    return {
        "allocated": allocated,
        "remaining_unallocated": float(round(remaining, 2)),
        "satisfaction_pct": satisfaction,
        "total_demanded": float(round(domestic_demand + industrial_demand + agricultural_demand, 2)),
        "total_allocated": float(round(sum(allocated.values()), 2)),
        "domestic_constraint_held": bool(constraint_held),
        "water_scarcity_status": "CRITICAL" if satisfaction["agricultural_pct"] < 30.0 or satisfaction["domestic_pct"] < 90.0 else "NOMINAL"
    }
