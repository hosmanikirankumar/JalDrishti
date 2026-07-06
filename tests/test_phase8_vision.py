#!/usr/bin/env python3
"""
JalDrishti Phase 8 — Multimodal Vision & Satellite Integration Tests
==================================================================
Verifies citizen photo uploads, AI classification triaging, and satellite jobs.
"""

import os
import pytest
from fastapi.testclient import TestClient
from google.cloud import bigquery

# Ensure project and dataset variables are defined
os.environ["BQ_PROJECT"] = os.environ.get("BQ_PROJECT", "newproject-491717")
os.environ["BQ_DATASET"] = os.environ.get("BQ_DATASET", "jaldrishti")

from backend.main import app

@pytest.fixture
def client():
    return TestClient(app)

def test_citizen_report_upload_and_list(client):
    """Tests POST /api/v1/reports and GET /api/v1/reports end-to-end."""
    # 1. Submit report with file upload
    file_payload = {"file": ("test_tap_water.jpg", b"fake_discolored_water_image_bytes", "image/jpeg")}
    form_payload = {
        "description": "Muddy brown tap water coming out of the kitchen faucet.",
        "latitude": 12.9716,
        "longitude": 77.5946
    }
    
    resp = client.post("/api/v1/reports", files=file_payload, data=form_payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "report_id" in data
    assert data["status"] == "TRIAGED"
    assert "vision_triage" in data
    
    # Grounded rule fallback assertions
    triage = data["vision_triage"]
    assert triage["turbidity_class"] == "HIGH"  # mud/dirty in description
    assert triage["discoloration_class"] == "SEVERE"  # brown in description
    assert triage["leak_detected"] is False

    # 2. Query reports feed
    get_resp = client.get("/api/v1/reports")
    assert get_resp.status_code == 200
    items = get_resp.json()
    assert len(items) > 0
    
    # Check that our newly uploaded report is present
    match = [i for i in items if i["report_id"] == data["report_id"]]
    assert len(match) == 1
    assert match[0]["description"] == "Muddy brown tap water coming out of the kitchen faucet."
    assert match[0]["turbidity_class"] == "HIGH"
    assert match[0]["discoloration_class"] == "SEVERE"
    print("\n--- PHASE 8 END-TO-END CITIZEN UPLOAD SUCCESS ---")
    print(match[0])

def test_sentinel_chlorophyll_job():
    """Runs ingestion/sentinel_chlorophyll.py and asserts execution."""
    from ingestion import sentinel_chlorophyll
    # Test script run
    try:
        sentinel_chlorophyll.main()
        print("\n--- PHASE 8 SENTINEL CHLOROPHYLL JOB SUCCESS ---")
    except Exception as e:
        pytest.fail(f"Sentinel Chlorophyll-a job failed: {e}")

def test_jrc_surface_extent_job():
    """Runs ingestion/jrc_surface_extent.py and asserts execution."""
    from ingestion import jrc_surface_extent
    # Test script run
    try:
        jrc_surface_extent.main()
        print("\n--- PHASE 8 JRC SURFACE EXTENT JOB SUCCESS ---")
    except Exception as e:
        pytest.fail(f"JRC Surface Extent job failed: {e}")
