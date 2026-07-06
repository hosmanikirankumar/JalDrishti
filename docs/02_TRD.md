# JalDrishti — Global Water Decision Intelligence Platform
## Technical Requirements Document (TRD)

| | |
|---|---|
| **Document version** | 1.0 |
| **Date** | July 6, 2026 |
| **Companion documents** | `01_PRD.md`, `03_Phase_Wise_Build_Prompts.md`, `00_Hackathon_Submission_Package.md` |
| **Audience** | Engineers building this platform (or an AI coding agent executing the Phase-Wise prompts) |

> **Note on Google Cloud / NVIDIA product names:** this TRD names services as of early 2026 (Vertex AI, Gemini Enterprise Agent Platform, Agent Development Kit, BigQuery, AlloyDB, Managed Service for Apache Spark, NVIDIA RAPIDS/cuDF/Spark RAPIDS). Cloud product surfaces change; before final submission, verify exact current names/quotas/APIs against `docs.cloud.google.com` and `developer.nvidia.com`, since specifics may have shifted since this document was written.

---

## 1. Architecture Overview

```mermaid
flowchart TB
    subgraph SRC["Real Data Sources (live, public)"]
        A1[India-WRIS reservoir telemetry]
        A2[CGWB groundwater DWLR network]
        A3[CWC / CPCB water quality stations]
        A4[data.gov.in reservoir API]
        A5[IMD / India-WRIS rainfall]
        A6[USGS Water Services US gauges]
        A7[JRC Global Surface Water]
        A8[NASA GRACE groundwater anomaly]
        A9[NOAA GHCN precipitation]
        A10[WRI Aqueduct risk atlas]
        A11[NASA SMAP soil moisture]
        A12[Copernicus Sentinel-3 chlorophyll-a]
        A13[Citizen photo / bill uploads]
    end

    subgraph ING["Ingestion (scheduled, resumable)"]
        B1[Cloud Scheduler]
        B2[Cloud Run ingestion jobs]
        B3[Cloud Storage raw landing zone]
    end

    subgraph PROC["Processing (GPU-accelerated)"]
        C1[Managed Service for Apache Spark - cleaning, dedup, schema validation]
        C2[Spark RAPIDS accelerator]
        C3[cuDF - rolling window, groupby, anomaly features]
    end

    subgraph WH["Warehouse / Feature Store"]
        D1[(BigQuery raw tables)]
        D2[(BigQuery feature tables)]
        D3[(Data lineage table)]
    end

    subgraph AI["AI / Agentic Layer"]
        E1[Vertex AI - forecasting models]
        E2[cuML - anomaly detection]
        E3[Vertex AI Vision - satellite + photo triage]
        E4[AlloyDB + vector search - RAG store]
        E5[ADK multi-agent system on Gemini Enterprise Agent Platform]
    end

    subgraph OUT["Outputs"]
        F1[Web + Mobile PWA dashboard]
        F2[SMS / WhatsApp / push alerts]
        F3[Looker operational views]
    end

    SRC --> B1 --> B2 --> B3
    B3 --> C1 --> C2 --> C3
    C3 --> D1 --> D2
    C1 -.-> D3
    D2 --> E1
    D2 --> E2
    D2 --> E3
    D2 --> E5
    E4 --> E5
    E1 --> E5
    E2 --> E5
    E3 --> E5
    E5 --> F1
    E5 --> F2
    D2 --> F3
```

**Design principle:** every arrow in this diagram is a real, callable thing (a real API, a real scheduled job, a real BigQuery table) — nothing in the pipeline is a stand-in for a sensor that doesn't exist.

---

## 2. Technology Stack Summary

| Layer | Technology | Role |
|---|---|---|
| Ingestion scheduling | Cloud Scheduler + Cloud Run jobs | Pull real APIs on a cadence; idempotent, retryable |
| Raw storage | Cloud Storage | Landing zone for raw payloads (immutable, timestamped) |
| ETL / cleaning | Managed Service for Apache Spark | Dedup, schema validation, unit normalization, gap handling |
| GPU-accelerated ETL | RAPIDS Accelerator for Apache Spark (Spark RAPIDS) | Same Spark jobs, GPU-enabled cluster |
| GPU-accelerated analytics | NVIDIA RAPIDS cuDF / cudf.pandas | Rolling-window trend, groupby, anomaly feature computation |
| GPU classical ML (optional/should-have) | NVIDIA cuML | Isolation Forest / Random Forest for anomaly & leak detection |
| Warehouse & feature store | BigQuery | Historical time series, feature tables, lineage table |
| Forecasting | Vertex AI (custom or AutoML/Forecasting) or BigQuery ML | Depletion countdown, risk scores, drought early warning |
| Vector store / RAG | AlloyDB + vector search | Grounding documents for the Advisory Agent |
| Agent framework | Agent Development Kit (ADK) on Gemini Enterprise Agent Platform | Multi-agent orchestration, tool/permission scoping |
| Computer vision | Vertex AI Vision (satellite reservoir extent, citizen photo triage) | Multimodal signal extraction |
| Backend API | Cloud Run (containerized FastAPI/Node service) | Unifies agent + model outputs for the frontend |
| Frontend | Next.js (React) + Tailwind, PWA manifest + service worker | One responsive codebase, web + installable mobile |
| Dashboards (ops view) | Looker | Persona-based operational dashboards for utility/gov users |
| Notifications | Pub/Sub + Cloud Functions + SMS/WhatsApp API + Firebase Cloud Messaging | Threshold-based alerting |
| Governance | Cloud IAM, Cloud DLP, Dataplex/Data Catalog | Per-agent scoped access, anonymization, cross-department data catalog |
| Infra as code | Terraform | Reproducible environment provisioning |
| CI/CD | Cloud Build | Test, lint (incl. anti-hardcoding scan), deploy |

---

## 3. Real Data Source Catalog (no simulation — this is the actual ingestion list)

### 3.1 India tier

| Source | What it provides | Access | Update frequency | Used for |
|---|---|---|---|---|
| **India-WRIS** (indiawris.gov.in) | Reservoir daily level & storage; rainfall time series (1901–present) | Public dashboard/API modules | Daily | Reservoir depletion countdown, drought early warning |
| **CGWB National Hydrograph Network** | ~25,000 groundwater monitoring stations (DWLR telemetry) | CGWB / India-WRIS groundwater module | 6-hourly (aggregated to daily for warehouse) | Groundwater decline classification |
| **CWC / CPCB water quality stations** | pH, BOD, turbidity, coliform, heavy metals across ~19,501 stations | India-WRIS water quality module | Periodic (varies by station) | Water quality anomaly + source attribution |
| **data.gov.in / API Setu** | CWC daily reservoir level dataset (billion cubic meters) | Public REST API | Daily | Cross-check / redundancy for reservoir data |
| **IMD rainfall** | Rainfall observed + forecast | India-WRIS rainfall dashboard | Daily | Drought early warning, irrigation timing |
| **KSNDMC** (Karnataka pilot) | Telemetric rain gauges at 6,495 gram panchayats + weather stations at 926 hobli locations, 15-minute cadence | State portal | 15-minute | Cauvery basin pilot — the primary hackathon demo dataset |

### 3.2 Global tier (proves the platform is not India-only)

| Source | What it provides | Access | Update frequency | Used for |
|---|---|---|---|---|
| **USGS Water Services** | Real-time streamflow/gauge height, thousands of US stations | Public REST/JSON API (`waterservices.usgs.gov`) | 15–60 min | Second-country proof of config-portability |
| **JRC Global Surface Water** | Decades of satellite-derived surface water extent, every country | Google Earth Engine / BigQuery public dataset | Periodic (historical + updated) | Zero-telemetry fallback layer for any country |
| **NASA GRACE / GRACE-FO** | Groundwater storage anomaly, global | NASA GES DISC / Earth Engine | Monthly | Global groundwater trend where no local network exists |
| **NOAA GHCN** | Global daily precipitation history | Public dataset (BigQuery public data) | Daily | Rainfall baseline, global drought context |
| **NASA SMAP** | Global soil moisture | Public API / Earth Engine | 2–3 day revisit | Farmer irrigation-timing recommendation |
| **WRI Aqueduct Water Risk Atlas** | Basin-level water risk score (quantity + quality + regulatory), every country | Public dataset/API | Periodic release | Industrial facility risk score |
| **FAO AQUASTAT** | Country-level water use by sector | Public dataset | Periodic | Basin allocation context (sector share baselines) |
| **Copernicus Sentinel-3 OLCI** | Chlorophyll-a (algal bloom proxy), any reservoir globally | Copernicus Data Space / Earth Engine | Few-day revisit | Satellite-only bloom detection (no ground sensor needed) |

### 3.3 Crowdsourced (real, user-submitted — not simulated)

| Source | What it provides | Ingestion path |
|---|---|---|
| Citizen photo upload | Discolored water / visible leak images | User-submitted via app → Cloud Storage → Vertex AI Vision triage |
| Utility bill upload | Household consumption history | User-submitted (PDF/photo/manual entry) → Document AI parse → anomaly feature |

---

## 4. Ingestion Layer Detail

- **Scheduling:** Cloud Scheduler triggers Cloud Run jobs per source, each with its own cron cadence matching the source's real update frequency (do not poll a daily-updated source every 5 minutes).
- **Idempotency:** every raw object written to Cloud Storage is named `raw/{source}/{station_or_region}/{fetch_date}/{fetch_timestamp}.json`; re-running a job for an already-fetched window is a no-op guarded by a manifest check.
- **Retry/backoff:** exponential backoff (base 2s, max 5 retries) on 429/5xx; failures are logged to the lineage table with `status=FAILED`, not silently skipped.
- **Gap handling:** a source outage produces a `status=MISSING` row in the lineage table for that window — this is what makes "we handle real telemetry gaps" a checkable claim, not a slide bullet.
- **Config-driven onboarding:** new stations/countries are added via a YAML/JSON config (`sources/{source_id}.yaml`) specifying endpoint template, auth method, field mapping, and unit conversion — never a code change to the ingestion job itself.

Example source config (illustrative shape, not literal for any single API):

```yaml
source_id: usgs_streamflow
base_url: "https://waterservices.usgs.gov/nwis/iv/"
auth: none
params:
  format: json
  sites: "{station_id}"
  parameterCd: "00060,00065"
poll_interval_minutes: 60
field_map:
  value: "flow_cfs"
  qualifiers: "quality_flag"
  dateTime: "observed_at"
unit_conversion:
  flow_cfs_to_cms: 0.0283168
```

---

## 5. Data Processing Layer (Spark + Spark RAPIDS)

Responsibilities of the Spark job (`clean_and_normalize.py`), run twice — once on vanilla Spark (CPU) for the benchmark baseline, once with the RAPIDS Accelerator enabled (GPU):

1. Parse raw JSON/CSV per source schema.
2. Deduplicate on `(source_id, station_id, observed_at)`.
3. Unit-normalize (e.g., cusecs → m³/s, feet → meters) using the config's `unit_conversion` block — never a magic number inline in code.
4. Validate against an expected-range rule set per parameter (e.g., pH 0–14, turbidity ≥ 0); out-of-range values are flagged `suspect=true`, not dropped silently.
5. Fill only *explicitly labeled* gaps: a forward-fill or interpolation, if used at all, is written to a separate `is_interpolated=true` column — raw and interpolated values are never merged into one indistinguishable column.
6. Write cleaned output to BigQuery raw/cleaned tables (§6).

**Acceleration benchmark methodology (for the on-dashboard panel required in PRD §7.3):**
- Run the identical transformation logic twice: once via pandas/vanilla Spark, once via `cudf.pandas` / Spark RAPIDS, on the same data snapshot.
- Record wall-clock seconds and rows/second for each.
- Display both numbers with the data volume and timestamp of the run — never a pre-canned "10x faster" claim.

---

## 6. BigQuery Warehouse Schema (representative core tables)

```sql
-- Raw, cleaned observations (all sources, long format)
CREATE TABLE IF NOT EXISTS jaldrishti.raw_observations (
  source_id STRING NOT NULL,
  station_id STRING NOT NULL,
  parameter STRING NOT NULL,        -- e.g. 'reservoir_level_m', 'ph', 'turbidity_ntu'
  value FLOAT64,
  unit STRING NOT NULL,
  observed_at TIMESTAMP NOT NULL,
  fetched_at TIMESTAMP NOT NULL,
  is_interpolated BOOL DEFAULT FALSE,
  suspect BOOL DEFAULT FALSE,
  raw_payload_hash STRING           -- SHA256 of the original raw record, for provenance
)
PARTITION BY DATE(observed_at)
CLUSTER BY source_id, station_id;

-- Data lineage / ingestion run log (powers the "no hardcoding" audit trail)
CREATE TABLE IF NOT EXISTS jaldrishti.ingestion_lineage (
  run_id STRING NOT NULL,
  source_id STRING NOT NULL,
  window_start TIMESTAMP,
  window_end TIMESTAMP,
  status STRING NOT NULL,           -- SUCCESS | FAILED | MISSING | PARTIAL
  rows_ingested INT64,
  error_message STRING,
  run_started_at TIMESTAMP,
  run_finished_at TIMESTAMP
);

-- Feature store: engineered features per station/day, GPU-computed
CREATE TABLE IF NOT EXISTS jaldrishti.features_daily (
  station_id STRING NOT NULL,
  feature_date DATE NOT NULL,
  reservoir_level_m FLOAT64,
  rolling_7d_drawdown_rate FLOAT64,
  rainfall_deficit_pct FLOAT64,
  groundwater_trend_class STRING,   -- Safe | Semi-Critical | Critical | Over-Exploited
  quality_anomaly_score FLOAT64,
  quality_likely_cause STRING,      -- runoff | discharge | geological | sewage | unknown
  computed_by STRING,               -- 'cudf_v1' | 'pandas_v1' etc., for benchmark traceability
  computed_at TIMESTAMP
)
PARTITION BY feature_date
CLUSTER BY station_id;

-- Basin-level allocation recommendations (agent output, human-in-the-loop)
CREATE TABLE IF NOT EXISTS jaldrishti.allocation_recommendations (
  recommendation_id STRING NOT NULL,
  basin_id STRING NOT NULL,
  generated_at TIMESTAMP NOT NULL,
  scenario STRING,                  -- 'baseline' | 'what_if:<params>'
  domestic_share_pct FLOAT64,
  agriculture_share_pct FLOAT64,
  industrial_share_pct FLOAT64,
  rationale_text STRING,            -- LLM-narrated, explicitly labeled as such downstream
  approved_by_human BOOL DEFAULT FALSE,
  approved_at TIMESTAMP
);
```

---

## 7. NVIDIA Acceleration Layer — Implementation Detail

| Tool | Concrete use in this project |
|---|---|
| **cuDF / cudf.pandas** | Drop-in accelerated pandas for rolling-window drawdown rate, per-station z-score anomaly scoring, and joins across station × time |
| **Spark RAPIDS** | Same PySpark ETL script as CPU path, run with `spark.plugins=com.nvidia.spark.SQLPlugin` on a GPU-enabled Dataproc/Managed Spark cluster |
| **cuML** *(should-have)* | Isolation Forest for household bill-spike / telemetry anomaly detection at scale |
| **cuGraph** *(could-have)* | Upstream/downstream tracing on the river/pipe network graph for contamination source attribution |
| **cuSpatial** *(could-have)* | GPU geospatial join between station coordinates and district/basin polygons |
| **NVIDIA GPUs on Google Cloud** | Backing compute for all of the above, and for Vertex AI model training/serving |
| **Triton Inference Server** *(could-have)* | Single serving layer if multiple models (forecast, anomaly, vision) need unified low-latency inference |

**Benchmark reporting contract:** the dashboard's "Acceleration" panel must display, for the most recent pipeline run: data volume (rows), CPU wall-clock time, GPU wall-clock time, and speedup factor — computed from the actual run, stored in a `benchmark_runs` BigQuery table, never hardcoded into frontend copy.

---

## 8. ML / Forecasting Layer

| Prediction | Approach | Features | Output includes |
|---|---|---|---|
| Reservoir depletion countdown | Time-series forecast (Vertex AI Forecasting or Prophet/XGBoost on Vertex AI custom training) | Historical level, rolling drawdown rate, rainfall forecast | Days-to-threshold, ± confidence interval, "based on N years of comparable seasons" |
| District risk score (0–100) | Weighted composite model, calibrated against historical shortage events where available | Reservoir trend, groundwater trend, rainfall deficit, population served | Score + top contributing factors |
| Groundwater decline classification | Rule-based classification against CGWB's own official categories + trend-vs-own-baseline anomaly | Multi-year DWLR trend | Category + rate of change vs. historical norm |
| Water quality anomaly + cause attribution | Statistical anomaly detection (per-station baseline) + rule-based correlation (season, rainfall, proximity to industrial/agri/urban land use) | pH, turbidity, BOD, coliform, heavy metals, rainfall, land-use context | Anomaly flag + likely-cause tag + confidence |
| Drought early warning | Rainfall deficit vs. long-term average, by basin, projected forward | IMD/NOAA rainfall history | Basin-level warning level |
| Farmer irrigation timing | Recommendation model combining soil moisture + rainfall forecast + crop-stage heuristic | SMAP soil moisture, rainfall forecast | Recommended action + confidence |
| Industrial facility risk | Direct read from WRI Aqueduct basin score, contextualized to facility's declared location | Aqueduct basin risk layers | Risk category + basin percentile |
| Basin allocation recommendation | Constrained optimization (protect domestic minimum first, then critical industry, then irrigation) exposed as a callable tool to the Allocation Agent | Current supply, sector demand baselines (AQUASTAT), stress level | Sector split + rationale + what-if recompute |

All model outputs are written to BigQuery with `model_name`, `model_version`, `computed_at`, and (for forecasts) `confidence_interval_low/high` — this is what makes the PRD's "forecasts are labeled as forecasts" requirement enforceable in code, not just policy.

---

## 9. Agentic Layer — ADK Multi-Agent Design

Built with the **Agent Development Kit (ADK)** on the **Gemini Enterprise Agent Platform**, as a set of specialized, tool-scoped agents rather than one prompt trying to do everything.

| Agent | Role | Tools it can call | Data access scope |
|---|---|---|---|
| **Orchestrator / Root Agent** | Routes an incoming request (from dashboard NL box, from a scheduled job, or from another agent) to the right specialist agent(s) | Sub-agent invocation only | None directly |
| **Forecasting Agent** | Surfaces depletion countdowns, risk scores, drought warnings | Read `features_daily`, call Vertex AI forecasting endpoint | Read-only, specific BigQuery views |
| **Anomaly & Quality Agent** | Surfaces water quality/telemetry anomalies with cause attribution | Read `features_daily`, `raw_observations` | Read-only |
| **Groundwater Agent** | Classifies and explains groundwater trend per block | Read `features_daily` | Read-only |
| **Advisory / Recommendation Agent** | Turns a raw signal ("Zone 7, risk score 82") into a specific, grounded recommendation | AlloyDB vector search (RAG) over real SOPs/policy docs; read forecasting/anomaly outputs | Read-only + write to `allocation_recommendations` (draft only, `approved_by_human=false`) |
| **Allocation / What-If Agent** | Runs the constrained sector-allocation optimizer; recomputes live for a user-supplied scenario | Calls a deterministic optimization Cloud Function (not an LLM) as a tool; reads AQUASTAT sector baselines | Read-only + write draft recommendation |
| **Citizen Q&A Agent** | Persona-aware, multilingual natural-language front door | Delegates to the above agents; calls Cloud Translation | Read-only |
| **Vision Agent** | Triages citizen photo uploads and satellite chlorophyll-a imagery | Calls Vertex AI Vision | Read/write to a `citizen_reports` table only |

**Governance details that double as a "responsible AI" talking point:**
- Each agent runs under its own IAM service account with least-privilege BigQuery/AlloyDB roles (enforced via Cloud IAM, cataloged in Dataplex).
- No agent has write access to `raw_observations` or `features_daily` — those are written only by the deterministic Spark/ML pipelines, never by an LLM agent. Agents only ever write to clearly-labeled `*_recommendations` / `*_reports` tables, and only in draft form pending human approval.
- The Advisory and Allocation agents are RAG-grounded: retrieval happens over a real, cited document set (e.g., published drought management SOPs, CGWB categorization methodology, KSNDMC advisories) stored with embeddings in AlloyDB — the agent is instructed to cite which retrieved passage supports each recommendation clause.
- A fairness constraint is encoded directly in the allocation optimizer (not left to LLM judgment): a protected minimum domestic-use allocation is enforced before any industrial/agricultural cuts are proposed.

---

## 10. Computer Vision Module

| Input | Pipeline | Output |
|---|---|---|
| Citizen photo of tap water / visible leak | Cloud Storage upload → Vertex AI Vision classification (turbidity/discoloration severity, leak vs. no-leak) → writes to `citizen_reports` | Severity score feeding the same anomaly pipeline as sensor-based flags |
| Satellite Sentinel-3 OLCI imagery | Scheduled pull → chlorophyll-a index computation → threshold-based bloom flag per reservoir polygon | Algal bloom alert, works for any reservoir globally with zero ground sensors |
| Satellite reservoir extent (JRC / Sentinel) | Surface-area estimation, cross-checked against telemetry-reported storage | Drift/discrepancy flag between satellite estimate and self-reported telemetry |

---

## 11. Backend API Layer (representative endpoints)

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/v1/regions/{region_id}/risk-score` | GET | Current composite risk score + contributing factors |
| `/api/v1/reservoirs/{station_id}/forecast` | GET | Depletion countdown + confidence interval |
| `/api/v1/quality/{station_id}/anomalies` | GET | Recent quality anomalies + likely cause |
| `/api/v1/groundwater/{block_id}` | GET | Classification + trend |
| `/api/v1/allocation/basin/{basin_id}` | GET | Current recommended allocation split |
| `/api/v1/allocation/basin/{basin_id}/what-if` | POST | Recompute allocation under a user-supplied scenario (e.g., `{"rainfall_delta_pct": -20, "duration_months": 3}`) |
| `/api/v1/reports` | POST | Citizen photo/text report submission |
| `/api/v1/household/{user_id}/bill-check` | POST | Upload bill → leak/anomaly check |
| `/api/v1/agent/query` | POST | Natural-language query routed to the ADK agent system |
| `/api/v1/benchmarks/latest` | GET | Latest real CPU-vs-GPU acceleration benchmark run |
| `/api/v1/provenance/{metric_id}` | GET | Source, fetch timestamp, and lineage for any displayed number |

---

## 12. Frontend Architecture (Web + Mobile PWA)

- **Framework:** Next.js (React), Tailwind for styling, deployed as a static/SSR hybrid on Cloud Run.
- **PWA layer:** `manifest.json` (installable, icons, standalone display mode) + service worker caching last-known-good API responses for offline/low-connectivity viewing, with a visible staleness banner (never silent).
- **Routing:** persona-based entry (`/household`, `/farmer`, `/industrial`, `/utility`) sharing a common component library (`RiskScoreCard`, `ForecastChart`, `AnomalyFeed`, `AllocationSimulator`, `ProvenanceTooltip`, `AgentQueryBox`).
- **Provenance-by-default:** every numeric component wraps its value in a `ProvenanceTooltip` that calls `/api/v1/provenance/{metric_id}` — this is a structural, not optional, part of the design system, directly enforcing PRD §10.
- **Multilingual:** i18n via a translation layer calling Cloud Translation API for agent-generated text; static UI strings maintained in locale files.
- **Accessibility:** Tailwind theme tokens meet WCAG 2.1 AA contrast; all interactive elements keyboard-navigable.

---

## 13. Notifications & Alerting

- **Threshold detection:** a Cloud Function subscribes to new rows in `features_daily`/`allocation_recommendations`; when a configured threshold is crossed, it publishes to Pub/Sub.
- **Delivery:** a second Cloud Function consumes the Pub/Sub topic and dispatches via (a) SMS/WhatsApp Business API for the India pilot (reusing an existing public helpdesk number pattern rather than inventing a new channel), and (b) Firebase Cloud Messaging web push for PWA users.
- **Human-in-the-loop for public-facing advisories:** any advisory crossing a "public notice" severity is queued for human approval before dispatch — enforced by the `approved_by_human` flag in `allocation_recommendations` / a parallel `advisories` table.

---

## 14. Security, Privacy & Governance

| Concern | Control |
|---|---|
| Cross-department data access (utility vs. industrial vs. household) | Cloud IAM scoped service accounts per agent/module; Dataplex/Data Catalog documents ownership and access policy per table |
| Household bill/photo data | Private by default (per-user), Cloud DLP scan before any aggregate reporting |
| Industrial facility data | Aggregate/opt-in only; no raw meter data ingested without an explicit consent flow |
| PII in citizen reports | Cloud DLP redaction on free-text fields before storage |
| Agent permission boundaries | Least-privilege IAM roles per ADK agent identity (see §9) |

---

## 15. "No Hardcoding / No Simulation" — Engineering Enforcement

This turns the PRD's policy (§10) into checkable engineering controls:

1. **Lineage requirement:** every value surfaced on the dashboard must resolve, via `/api/v1/provenance/{metric_id}`, to a row in `ingestion_lineage` or a `model_name` + `computed_at` in `features_daily`/forecast tables. A value with no such trail fails code review.
2. **CI anti-hardcoding scan:** a Cloud Build step greps production data-path code (ingestion, processing, API) for banned patterns — `random.uniform`, `np.random`, `Math.random()`, `faker`, hardcoded literal arrays used as if they were sensor readings — and fails the build if found outside of clearly marked `/tests/` or `/fixtures/` directories.
3. **Demo mode isolation:** any cached/offline demo snapshot is served only from a distinctly named `demo_cache` table/flag, and the UI renders a non-dismissable "Cached snapshot from {timestamp} — not live" banner whenever it is active. Production default is always live.
4. **Threshold configs are cited, not magic numbers:** classification thresholds (e.g., CGWB's Safe/Semi-Critical/Critical/Over-Exploited boundaries) live in a `reference_thresholds` config table with a `source_citation` column, not as inline constants in code.
5. **Fallback discipline:** if a live API call fails, the system falls back to the last successfully ingested value **with its original timestamp preserved and a staleness flag set** — it never fabricates an interpolated "current" value silently.

---

## 16. Non-Functional Targets

| Metric | Target |
|---|---|
| Ingestion freshness (India-WRIS-class daily sources) | Refreshed within 6 hours of source publish |
| Ingestion freshness (KSNDMC 15-min sources) | Refreshed within 30 minutes |
| Dashboard first paint (web) | p95 &lt; 2.5s |
| Agent query response | p95 &lt; 4s |
| PWA Lighthouse installability score | &gt; 90 |
| Pipeline resumability | 100% of failed ingestion windows retried automatically within 24h |

---

## 17. Testing Strategy

| Layer | Test type |
|---|---|
| Ingestion | Contract tests against each source's real API schema (recorded fixture + live smoke test) |
| Processing | Data-quality tests (range checks, null/gap ratio thresholds) — a lightweight Great-Expectations-style suite |
| ML models | Backtesting against historical windows; report MAE/RMSE openly (PRD §11) |
| Agents | Scripted eval set of NL queries per persona, checked for grounded-citation presence in advisory outputs |
| Frontend | Lighthouse (performance, accessibility, PWA installability); responsive breakpoints tested at common phone/desktop widths |
| End-to-end | One full vertical-slice smoke test per demo basin (ingest → process → forecast → agent → dashboard) run before every demo |

---

## 18. Infrastructure & Deployment

- **IaC:** Terraform modules per layer (`storage`, `bigquery`, `spark-cluster`, `cloud-run-services`, `iam`, `alloydb`, `networking`).
- **Environments:** `dev` (single small basin, cached fixtures allowed for iteration speed) → `demo` (live, real, the two-country hackathon demo) → (post-hackathon) `staging`/`prod`.
- **CI/CD:** Cloud Build pipeline — lint → anti-hardcoding scan (§15) → unit/data-quality tests → deploy to `dev` → manual promote to `demo`.
- **GKE** is documented as the path for scaling multiple always-on inference/agent services beyond hackathon scale; Cloud Run is sufficient and recommended for the hackathon build itself (faster to ship, less to operate).
