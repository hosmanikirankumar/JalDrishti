#!/usr/bin/env python3
"""
JalDrishti Phase 1 — USGS Contract Test
========================================
Calls the REAL USGS NWIS endpoint — NOT a mock, not a stub.

Real-data policy (skills/real-data-policy/SKILL.md):
  - If the live endpoint is unreachable, the test is SKIPPED with a clear message.
  - We NEVER substitute fake/generated data on network failure.
  - The 24-hour recency assertion proves data is genuinely live, not a static fixture.

Run with:
    pytest tests/test_usgs_ingestion.py -v
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests
import yaml

# ── Constants ─────────────────────────────────────────────────────────────────
CONFIG_PATH = Path(__file__).parent.parent / "sources" / "usgs_streamflow.yaml"

# Potomac River near DC — large, continuously-monitored benchmark gauge
PRIMARY_TEST_SITE = "01646500"
EXPECTED_SITES = {"01646500", "09380000", "14211720"}
KNOWN_PARAMETER_CODES = {"00060", "00065"}
KNOWN_UNITS = {"ft3/s", "ft"}

# Max age for a live reading to be considered genuinely real-time
MAX_READING_AGE_HOURS = 24


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def config() -> dict:
    assert CONFIG_PATH.exists(), f"Source config not found at {CONFIG_PATH}"
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)


@pytest.fixture(scope="module")
def live_usgs_response(config) -> dict:
    """
    Fetches real data from USGS for the primary test site.
    Skips the test suite (not fails) if the network is unavailable.
    Never substitutes mock data.
    """
    params = {**config.get("params", {}), "sites": PRIMARY_TEST_SITE}
    url = config["base_url"]
    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        pytest.skip(
            "Live USGS network not reachable — skipping contract test. "
            "Real-data policy: no fake substitution."
        )
    except requests.exceptions.Timeout:
        pytest.skip("USGS API timed out (>15s) — skipping contract test.")
    except requests.exceptions.HTTPError as exc:
        pytest.skip(f"USGS returned HTTP error: {exc} — skipping contract test.")


# ── Config tests (no network required) ───────────────────────────────────────

class TestSourceConfig:
    """Validates the YAML config shape before any network call."""

    def test_required_top_level_fields(self, config):
        required = [
            "source_id", "base_url", "auth", "station_ids",
            "params", "field_map", "unit_conversion", "gcs_path_template",
        ]
        missing = [f for f in required if f not in config]
        assert not missing, f"Config missing required fields: {missing}"

    def test_source_id_is_correct(self, config):
        assert config["source_id"] == "usgs_streamflow"

    def test_auth_is_none(self, config):
        assert config["auth"] == "none", "USGS requires no auth — config should say 'none'"

    def test_exactly_three_stations(self, config):
        assert len(config["station_ids"]) == 3, (
            f"Expected 3 station IDs, got {len(config['station_ids'])}"
        )

    def test_known_stations_are_present(self, config):
        config_sites = set(str(s) for s in config["station_ids"])
        assert config_sites == EXPECTED_SITES, (
            f"Expected sites {EXPECTED_SITES}, got {config_sites}"
        )

    def test_field_map_has_required_keys(self, config):
        required_fm_keys = [
            "station_id", "parameter_cd", "unit",
            "no_data_value", "observed_value", "quality_flag", "observed_at",
        ]
        fm = config["field_map"]
        missing = [k for k in required_fm_keys if k not in fm]
        assert not missing, f"field_map missing keys: {missing}"

    def test_unit_conversion_has_both_factors(self, config):
        uc = config["unit_conversion"]
        assert "flow_cfs_to_cms" in uc, "Missing flow_cfs_to_cms conversion factor"
        assert "ft_to_m" in uc, "Missing ft_to_m conversion factor"
        # Sanity-check values are approximately NIST-correct
        assert abs(uc["flow_cfs_to_cms"] - 0.0283168) < 1e-6
        assert abs(uc["ft_to_m"] - 0.3048) < 1e-6

    def test_gcs_path_template_has_required_placeholders(self, config):
        tmpl = config["gcs_path_template"]
        assert "{station_id}" in tmpl
        assert "{fetch_date}" in tmpl
        assert "{fetch_timestamp}" in tmpl


# ── Live API contract tests ───────────────────────────────────────────────────

class TestUSGSLiveContract:
    """
    Verifies the USGS API response shape matches our field_map assumptions.
    All tests in this class make a real network call.
    """

    def test_response_is_not_none(self, live_usgs_response):
        assert live_usgs_response is not None

    def test_response_has_value_key(self, live_usgs_response):
        assert "value" in live_usgs_response, (
            "Response missing top-level 'value' key — USGS JSON format may have changed"
        )

    def test_timeseries_is_non_empty(self, live_usgs_response):
        ts_list = live_usgs_response.get("value", {}).get("timeSeries", [])
        assert len(ts_list) > 0, (
            f"timeSeries is empty for site {PRIMARY_TEST_SITE} — "
            "gauge may be offline or site number is incorrect"
        )

    def test_timeseries_has_source_info(self, live_usgs_response):
        ts_list = live_usgs_response["value"]["timeSeries"]
        for ts in ts_list:
            assert "sourceInfo" in ts
            assert "siteCode" in ts["sourceInfo"]
            site = ts["sourceInfo"]["siteCode"][0]["value"]
            assert site == PRIMARY_TEST_SITE, (
                f"Response site {site!r} != requested site {PRIMARY_TEST_SITE!r}"
            )

    def test_timeseries_parameter_codes_are_known(self, live_usgs_response):
        ts_list = live_usgs_response["value"]["timeSeries"]
        for ts in ts_list:
            param_cd = ts["variable"]["variableCode"][0]["value"]
            assert param_cd in KNOWN_PARAMETER_CODES, (
                f"Unexpected parameter code {param_cd!r} — "
                "add to sources/usgs_streamflow.yaml parameter_names block"
            )

    def test_timeseries_units_are_known(self, live_usgs_response):
        ts_list = live_usgs_response["value"]["timeSeries"]
        for ts in ts_list:
            unit = ts["variable"]["unit"]["unitCode"]
            assert unit in KNOWN_UNITS, (
                f"Unknown unit {unit!r} — "
                "add to sources/usgs_streamflow.yaml unit_conversion block"
            )

    def test_values_array_has_entries(self, live_usgs_response):
        ts_list = live_usgs_response["value"]["timeSeries"]
        for ts in ts_list:
            values = ts["values"][0]["value"]
            assert len(values) > 0, (
                f"No value entries for parameter "
                f"{ts['variable']['variableCode'][0]['value']} "
                f"at site {PRIMARY_TEST_SITE}"
            )

    def test_value_entry_has_required_fields(self, live_usgs_response):
        """Verifies the exact field paths our field_map dotpaths resolve to."""
        ts_list = live_usgs_response["value"]["timeSeries"]
        for ts in ts_list:
            entry = ts["values"][0]["value"][0]
            assert "value" in entry, "Missing 'value' in value entry"
            assert "dateTime" in entry, "Missing 'dateTime' in value entry"
            assert "qualifiers" in entry, "Missing 'qualifiers' in value entry"
            assert isinstance(entry["qualifiers"], list)

    def test_value_is_numeric(self, live_usgs_response):
        """USGS returns values as strings — must be castable to float."""
        ts_list = live_usgs_response["value"]["timeSeries"]
        for ts in ts_list:
            raw_val = ts["values"][0]["value"][0]["value"]
            try:
                float(raw_val)
            except (ValueError, TypeError):
                pytest.fail(
                    f"Value {raw_val!r} is not castable to float — "
                    "ingestion job will fail on this station"
                )

    def test_observed_at_is_within_24_hours(self, live_usgs_response):
        """
        CRITICAL real-data assertion:
        Proves the data is genuinely live — a stale fixture or fake response
        would fail this check.
        """
        ts_list = live_usgs_response["value"]["timeSeries"]
        now = datetime.now(timezone.utc)

        for ts in ts_list:
            dt_str = ts["values"][0]["value"][0]["dateTime"]
            # USGS timestamps are ISO-8601 with offset, e.g. "2026-07-06T05:50:00.000-04:00"
            observed = datetime.fromisoformat(dt_str)
            if observed.tzinfo is None:
                observed = observed.replace(tzinfo=timezone.utc)

            age = now - observed.astimezone(timezone.utc)
            assert age < timedelta(hours=MAX_READING_AGE_HOURS), (
                f"Observed timestamp {dt_str!r} is {age} old — "
                f"exceeds {MAX_READING_AGE_HOURS}h live-data threshold. "
                "This suggests stale/non-live data."
            )
            assert age.total_seconds() > 0, (
                f"Observed timestamp {dt_str!r} is in the future — clock issue?"
            )
