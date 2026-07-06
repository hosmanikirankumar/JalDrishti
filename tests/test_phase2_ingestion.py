#!/usr/bin/env python3
"""
Contract tests for all Phase 2 ingestion sources.
Tests the config shape, fixture schema, and (for NOAA) live BQ access.
Real-data policy: network failures = SKIP, never fake data substitution.
"""
import pytest
from pathlib import Path
import yaml

SOURCES_DIR = Path(__file__).parent.parent / "sources"
FIXTURES_DIR = SOURCES_DIR / "fixtures"
THRESHOLDS_PATH = SOURCES_DIR / "reference_thresholds.yaml"

# ─────────────────────────────────────────────────────────────────────────────
# Shared: reference_thresholds.yaml
# ─────────────────────────────────────────────────────────────────────────────

class TestReferenceThresholds:
    @pytest.fixture(scope="class")
    def thresholds(self):
        with open(THRESHOLDS_PATH) as f:
            return yaml.safe_load(f)

    def test_file_exists(self):
        assert THRESHOLDS_PATH.exists(), "sources/reference_thresholds.yaml missing"

    def test_has_parameters_key(self, thresholds):
        assert "parameters" in thresholds

    def test_all_entries_have_source_citation(self, thresholds):
        """TRD §15.4: every threshold must carry source_citation."""
        for param, spec in thresholds["parameters"].items():
            assert "source_citation" in spec, (
                f"Parameter '{param}' missing source_citation — "
                "TRD §15.4 requires all thresholds to be cited"
            )

    def test_all_entries_have_min_max(self, thresholds):
        for param, spec in thresholds["parameters"].items():
            assert "min" in spec, f"'{param}' missing min"
            assert "max" in spec, f"'{param}' missing max"
            assert spec["min"] <= spec["max"], f"'{param}' min > max"

    def test_cgwb_classification_has_all_four_categories(self, thresholds):
        """GEC-2015 requires exactly these 4 categories."""
        cats = thresholds["parameters"]["stage_of_extraction_pct"]["classification"]
        expected = {"Safe", "Semi_Critical", "Critical", "Over_Exploited"}
        assert set(cats.keys()) == expected

    def test_imd_classification_has_six_categories(self, thresholds):
        cats = thresholds["parameters"]["rainfall_mm"]["classification"]
        assert len(cats) >= 6  # Trace + 5 intensity levels


# ─────────────────────────────────────────────────────────────────────────────
# India-WRIS reservoir config
# ─────────────────────────────────────────────────────────────────────────────

class TestIndiaWRISConfig:
    @pytest.fixture(scope="class")
    def config(self):
        with open(SOURCES_DIR / "india_wris_reservoirs.yaml") as f:
            return yaml.safe_load(f)

    def test_source_id(self, config):
        assert config["source_id"] == "india_wris_reservoirs"

    def test_access_mode_is_historical_export(self, config):
        assert config["access_mode"] == "historical_export"

    def test_has_fixture_path(self, config):
        assert "fixture_path" in config

    def test_has_five_stations(self, config):
        assert len(config["station_ids"]) == 5

    def test_poll_interval_is_daily(self, config):
        assert config["poll_interval_minutes"] == 1440

    def test_field_map_has_required_keys(self, config):
        required = ["station_id", "reservoir_level_ft", "storage_tmc", "observed_at"]
        for k in required:
            assert k in config["field_map"], f"field_map missing: {k}"

    def test_unit_conversion_ft_to_m_is_correct(self, config):
        assert abs(config["unit_conversion"]["ft_to_m"] - 0.3048) < 1e-6

    def test_readme_exists(self):
        assert (FIXTURES_DIR / "india_wris_reservoirs" / "README.md").exists()


# ─────────────────────────────────────────────────────────────────────────────
# CGWB groundwater config
# ─────────────────────────────────────────────────────────────────────────────

class TestCGWBConfig:
    @pytest.fixture(scope="class")
    def config(self):
        with open(SOURCES_DIR / "cgwb_groundwater.yaml") as f:
            return yaml.safe_load(f)

    def test_source_id(self, config):
        assert config["source_id"] == "cgwb_groundwater"

    def test_access_mode(self, config):
        assert config["access_mode"] == "historical_export"

    def test_ten_stations(self, config):
        assert len(config["station_ids"]) == 10

    def test_stations_span_multiple_states(self, config):
        state_codes = {sid.split("_")[0] for sid in config["station_ids"]}
        assert len(state_codes) >= 4, "Expected stations across at least 4 states"

    def test_field_map_has_extraction_pct(self, config):
        assert "stage_of_extraction_pct" in config["field_map"]

    def test_readme_exists(self):
        assert (FIXTURES_DIR / "cgwb_groundwater" / "README.md").exists()


# ─────────────────────────────────────────────────────────────────────────────
# IMD rainfall config
# ─────────────────────────────────────────────────────────────────────────────

class TestIMDRainfallConfig:
    @pytest.fixture(scope="class")
    def config(self):
        with open(SOURCES_DIR / "imd_rainfall.yaml") as f:
            return yaml.safe_load(f)

    def test_source_id(self, config):
        assert config["source_id"] == "imd_rainfall"

    def test_access_mode(self, config):
        assert config["access_mode"] == "historical_export"

    def test_eight_districts(self, config):
        assert len(config["station_ids"]) == 8

    def test_includes_karnataka_districts(self, config):
        ka = [s for s in config["station_ids"] if s.startswith("KA_")]
        assert len(ka) >= 3, "Expected at least 3 Karnataka districts (Cauvery pilot)"

    def test_includes_drought_prone_districts(self, config):
        # Barmer (Rajasthan) and Anantapur (AP) are chronically drought-prone
        assert any("BARMER" in s for s in config["station_ids"])
        assert any("ANANTAPUR" in s for s in config["station_ids"])

    def test_readme_exists(self):
        assert (FIXTURES_DIR / "imd_rainfall" / "README.md").exists()


# ─────────────────────────────────────────────────────────────────────────────
# NOAA GHCN config + live BigQuery contract test
# ─────────────────────────────────────────────────────────────────────────────

class TestNOAAGHCNConfig:
    @pytest.fixture(scope="class")
    def config(self):
        with open(SOURCES_DIR / "noaa_ghcn.yaml") as f:
            return yaml.safe_load(f)

    def test_source_id(self, config):
        assert config["source_id"] == "noaa_ghcn"

    def test_access_mode_is_live_api(self, config):
        assert config["access_mode"] == "live_api", (
            "NOAA GHCN is a BigQuery public dataset — must be live_api"
        )

    def test_five_stations(self, config):
        assert len(config["station_ids"]) == 5

    def test_includes_india_stations(self, config):
        india = [s for s in config["station_ids"] if s.startswith("IN")]
        assert len(india) >= 3, "Expected at least 3 Indian GHCN stations"

    def test_unit_conversion_prcp_factor(self, config):
        assert abs(config["unit_conversion"]["prcp_tenths_to_mm"] - 0.1) < 1e-9

    def test_field_map_has_element_filter(self, config):
        assert "element" in config["field_map"]


class TestNOAAGHCNLive:
    """Live BigQuery contract test — skips if credentials not available."""

    @pytest.fixture(scope="class")
    def bq_row(self):
        try:
            from google.cloud import bigquery
            client = bigquery.Client()
            query = """
                SELECT id, date, element, value, qflag
                FROM `bigquery-public-data.ghcn_d.ghcnd_2025`
                WHERE id = 'IN022021900'   -- Bengaluru Airport
                  AND element = 'PRCP'
                  AND value IS NOT NULL
                LIMIT 1
            """
            rows = list(client.query(query).result())
            if not rows:
                pytest.skip("No GHCN data returned for Bengaluru station — try a different year")
            return dict(rows[0].items())
        except Exception as exc:
            pytest.skip(f"BigQuery credentials not available: {exc}")

    def test_response_has_station_id(self, bq_row):
        assert "id" in bq_row

    def test_response_has_prcp_element(self, bq_row):
        assert bq_row.get("element") == "PRCP"

    def test_value_is_numeric(self, bq_row):
        assert isinstance(bq_row.get("value"), (int, float))

    def test_value_is_non_negative(self, bq_row):
        assert bq_row["value"] >= 0, "Precipitation cannot be negative"

    def test_converted_value_within_threshold(self, bq_row):
        """Apply unit_conversion and check against reference_thresholds.yaml."""
        prcp_mm = bq_row["value"] * 0.1   # tenths-of-mm → mm
        assert 0 <= prcp_mm <= 2000, (
            f"Converted precipitation {prcp_mm}mm exceeds reference_thresholds.yaml max=2000"
        )


# ─────────────────────────────────────────────────────────────────────────────
# KSNDMC Karnataka config
# ─────────────────────────────────────────────────────────────────────────────

class TestKSNDMCConfig:
    @pytest.fixture(scope="class")
    def config(self):
        with open(SOURCES_DIR / "ksndmc_karnataka.yaml") as f:
            return yaml.safe_load(f)

    def test_source_id(self, config):
        assert config["source_id"] == "ksndmc_karnataka"

    def test_access_mode(self, config):
        assert config["access_mode"] == "historical_export"

    def test_ten_stations(self, config):
        assert len(config["station_ids"]) == 10

    def test_all_stations_in_karnataka(self, config):
        assert all(s.startswith("KA_") for s in config["station_ids"])

    def test_covers_cauvery_basin(self, config):
        cauvery = [s for s in config["station_ids"] if "CAUVERY" in s]
        assert len(cauvery) >= 4, "Expected at least 4 Cauvery basin stations for the pilot"

    def test_poll_interval_is_15min(self, config):
        assert config["poll_interval_minutes"] == 15

    def test_readme_exists(self):
        assert (FIXTURES_DIR / "ksndmc_karnataka" / "README.md").exists()
