#!/usr/bin/env python3
"""
JalDrishti — Phase 6 Backend API Integration & Contract Test
============================================================
Hits all 11 API endpoints using FastAPI's TestClient.
Asserts that every endpoint returns 200 OK and includes
the nested "provenance" object per the schema contract.
"""

import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Add backend directory to Python path
sys.path.append(str(Path(__file__).parent.parent / "backend"))

from main import app

@pytest.fixture
def client():
    return TestClient(app)

def test_risk_score_endpoint(client):
    # Test with Potomac River station
    resp = client.get("/api/v1/regions/01646500/risk-score")
    assert resp.status_code == 200
    data = resp.json()
    assert "risk_score" in data
    assert "risk_score_provenance" in data
    prov = data["risk_score_provenance"]
    assert prov["source"] is not None
    assert prov["fetched_at_or_computed_at"] is not None
    print("\n[GET /risk-score] OK")
    print(data)

def test_depletion_forecast_endpoint(client):
    resp = client.get("/api/v1/reservoirs/01646500/forecast")
    assert resp.status_code == 200
    data = resp.json()
    assert "days_to_depletion" in data
    assert "forecast_provenance" in data
    prov = data["forecast_provenance"]
    assert prov["model_name"] == "reservoir_depletion"
    print("\n[GET /forecast] OK")
    print(data)

def test_quality_anomalies_endpoint(client):
    resp = client.get("/api/v1/quality/IN022021900/anomalies")
    assert resp.status_code == 200
    data = resp.json()
    assert "is_anomaly" in data
    assert "anomaly_provenance" in data
    prov = data["anomaly_provenance"]
    assert prov["model_name"] == "quality_anomaly"
    print("\n[GET /anomalies] OK")
    print(data)

def test_groundwater_status_endpoint(client):
    resp = client.get("/api/v1/groundwater/KA_BANGALORE_URBAN")
    assert resp.status_code == 200
    data = resp.json()
    assert "official_category" in data
    assert "groundwater_provenance" in data
    print("\n[GET /groundwater] OK")
    print(data)

def test_basin_allocation_endpoint(client):
    resp = client.get("/api/v1/allocation/basin/14211720")
    assert resp.status_code == 200
    data = resp.json()
    assert "domestic_share_pct" in data
    assert "allocation_provenance" in data
    print("\n[GET /allocation] OK")
    print(data)

def test_what_if_simulation_endpoint(client):
    payload = {
        "total_available": 35.0,
        "domestic_demand": 30.0,
        "industrial_demand": 20.0,
        "agricultural_demand": 50.0
    }
    resp = client.post("/api/v1/allocation/basin/14211720/what-if", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "allocated" in data
    assert data["allocated"]["domestic"] == 30.0 # domestic satisfied first
    assert data["allocated"]["industrial"] == 5.0  # remaining 5.0 goes to industrial
    assert data["allocated"]["agricultural"] == 0.0
    assert "allocation_provenance" in data
    print("\n[POST /what-if] OK")
    print(data)

def test_submit_report_endpoint(client):
    file_payload = {"file": ("test_leak_image.jpg", b"fake_image_bytes_here", "image/jpeg")}
    form_payload = {
        "description": "Visible pipeline leak near bridge",
        "latitude": 45.5152,
        "longitude": -122.6784
    }
    resp = client.post("/api/v1/reports", files=file_payload, data=form_payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "report_id" in data
    assert data["status"] == "TRIAGED"
    assert "vision_triage" in data
    assert data["vision_triage"]["leak_detected"] is True
    print("\n[POST /reports] OK")
    print(data)

def test_bill_check_endpoint(client):
    payload = {
        "bill_values": [120.0, 115.0, 280.0] # Spiked from 115 to 280
    }
    resp = client.post("/api/v1/household/user_99/bill-check", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["anomaly_detected"] is True
    assert data["leak_probability"] > 0.80
    assert "bill_provenance" in data
    print("\n[POST /bill-check] OK")
    print(data)

def test_agent_query_endpoint(client):
    payload = {
        "query": "what if rainfall drops 20% for 3 months",
        "station_id": "14211720",
        "total_water": 40.0
    }
    resp = client.post("/api/v1/agent/query", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "response" in data
    assert "provenance" in data
    print("\n[POST /agent/query] OK")
    print(data)

def test_benchmarks_latest_endpoint(client):
    resp = client.get("/api/v1/benchmarks/latest")
    assert resp.status_code == 200
    data = resp.json()
    assert "latest_runs" in data
    assert len(data["latest_runs"]) > 0
    # Assert it matches BQ records (engine name is standard or fallback)
    assert data["latest_runs"][0]["engine"] in ("pandas_v1", "cudf_cpu_fallback_v1", "cudf_v1")
    assert "provenance" in data
    print("\n[GET /benchmarks/latest] OK")
    print(data)

def test_provenance_lineage_endpoint(client):
    resp = client.get("/api/v1/provenance/metric_99")
    assert resp.status_code == 200
    data = resp.json()
    assert "metric_id" in data
    assert "details" in data
    assert "integrity_hash_sha256" in data["details"]
    print("\n[GET /provenance/{metric_id}] OK")
    print(data)
