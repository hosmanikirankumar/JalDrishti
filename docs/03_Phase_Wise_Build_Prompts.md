# JalDrishti — Phase-Wise Build Prompts

| | |
|---|---|
| **Document version** | 1.0 |
| **Date** | July 6, 2026 |
| **Companion documents** | `01_PRD.md`, `02_TRD.md`, `00_Hackathon_Submission_Package.md` |
| **Purpose** | Literal, copy-pasteable prompts to drive an AI coding agent (Claude Code or similar) through the actual build, phase by phase, so the codebase always matches the PRD/TRD instead of drifting |

## How to use this document

Each phase has:
- **Objective** — what this phase proves
- **Prerequisites** — what must already be true
- **Prompt** — paste this directly into your coding agent (adjust the bracketed `[values]` for your GCP project, region, and chosen basin/stations first)
- **Definition of Done** — checklist before moving to the next phase
- **Real-data verification** — how to prove this phase touched no simulated data

Work through phases **in order**. Do not start Phase 4 (ML) on top of Phase 1's single-source ingestion — the benchmark and forecasting numbers need the fuller Phase 2/3 data volume to be honest.

---

## Phase 0 — Environment & Project Scaffold

**Objective:** A reproducible, empty-but-real foundation: GCP project, IAM, repo structure, Terraform skeleton, NVIDIA GPU quota requested. Nothing that generates fake data gets built here or ever.

**Prerequisites:** A Google Cloud account/project with billing enabled; team GitHub repo.

**Prompt:**
```
Set up the initial scaffold for a project called "JalDrishti" — a real-data water
decision intelligence platform. Do NOT create any mock/sample/simulated sensor data
anywhere in this scaffold.

1. Create this repo structure:
   /infra          (Terraform)
   /ingestion      (per-source ingestion jobs)
   /processing     (Spark jobs)
   /models         (forecasting + anomaly model code)
   /agents         (ADK agent definitions)
   /backend        (Cloud Run API service)
   /frontend       (Next.js PWA)
   /sources        (YAML config per real data source — schema only, no fixture data)
   /tests          (contract tests, data-quality tests)
   /docs           (this PRD/TRD/phase doc set)

2. Write Terraform modules (empty/skeleton but valid) for: a Cloud Storage bucket
   "jaldrishti-raw", a BigQuery dataset "jaldrishti", an Artifact Registry repo,
   IAM service accounts named exactly:
     - sa-ingestion
     - sa-spark-processing
     - sa-agent-orchestrator
     - sa-agent-forecasting
     - sa-agent-anomaly
     - sa-agent-advisory
     - sa-agent-allocation
     - sa-agent-vision
   each with least-privilege roles (do not grant BigQuery Admin broadly — grant
   dataViewer/dataEditor scoped to specific datasets per the TRD §9 access table).

3. Add a CI config (Cloud Build or GitHub Actions) with three steps: lint,
   "anti-hardcoding scan", unit tests. For the anti-hardcoding scan, write a script
   that greps /ingestion, /processing, /models, /backend for the patterns:
   random.uniform, np.random, Math.random(), faker, "mock_sensor", "simulated"
   — and fails the build if any match is found outside /tests or /fixtures.

4. Create a README.md at the repo root that states the project's real-data-only
   policy verbatim from PRD §10.

Do not write any ingestion logic yet — this phase is infrastructure only.
```

**Definition of Done:**
- [ ] Terraform plan applies cleanly against an empty GCP project
- [ ] All 8 scoped service accounts exist with least-privilege roles only
- [ ] CI pipeline runs and the anti-hardcoding scan step exists and passes on the empty scaffold
- [ ] NVIDIA GPU quota request submitted for the target region (this can take days — request it now, not in Phase 3)

**Real-data verification:** N/A yet (no data logic exists). Confirm no `/fixtures` or sample sensor JSON was committed.

---

## Phase 1 — First Real Source, End-to-End Vertical Slice

**Objective:** Prove the full path — one real API → Cloud Storage → BigQuery — works end to end before adding breadth. This is the phase that kills the "fake IoT" risk permanently: if this works with one real source, every subsequent source is a config addition, not a new architecture.

**Prerequisites:** Phase 0 complete.

**Prompt:**
```
Implement the FIRST real data source end-to-end for JalDrishti: USGS Water Services
(waterservices.usgs.gov), which requires no API key.

1. Create /sources/usgs_streamflow.yaml describing: base_url, the real query
   parameters for instantaneous values (site number, parameterCd for gauge height
   and discharge), poll_interval_minutes=60, and a field_map from the USGS JSON
   response shape to our canonical fields (station_id, parameter, value, unit,
   observed_at).

2. Write /ingestion/usgs_streamflow.py as a Cloud Run job that:
   - Reads the YAML config (no hardcoded URLs/params in the Python file itself)
   - Calls the REAL USGS endpoint for 3 real gauge site numbers of your choice
     (pick 3 real, currently active USGS site numbers — look them up, do not
     invent site numbers)
   - Writes the raw JSON response verbatim to
     gs://jaldrishti-raw/raw/usgs_streamflow/{site}/{date}/{timestamp}.json
   - Computes a SHA256 hash of the raw payload and records it
   - Writes a row to the ingestion_lineage BigQuery table (schema per TRD §6)
     with status=SUCCESS/FAILED/MISSING as appropriate
   - Implements exponential backoff retry (base 2s, max 5 attempts) on
     429/5xx responses

3. Write a second script /ingestion/load_to_bigquery.py that reads the raw
   Cloud Storage objects, parses per field_map, and loads into the
   raw_observations BigQuery table (schema per TRD §6) — including
   raw_payload_hash and fetched_at.

4. Write a contract test in /tests/test_usgs_ingestion.py that calls the REAL
   USGS endpoint (not a mock) for one site and asserts the response shape
   matches what field_map expects. If the live call fails in CI (network
   restrictions), skip with a clear message rather than substituting fake data.

5. Deploy the Cloud Run job and Cloud Scheduler trigger via the Terraform in
   /infra, wired to service account sa-ingestion.

After this runs once successfully, show me: the actual row counts in
raw_observations, and the actual lineage table contents, so I can confirm this
is live data, not a fixture.
```

**Definition of Done:**
- [ ] `raw_observations` contains real rows with real `observed_at` timestamps matching actual recent USGS readings (spot-check one value against the USGS website directly)
- [ ] `ingestion_lineage` shows at least one real run with accurate row counts
- [ ] Re-running the job for an already-fetched window is a no-op (idempotency check)
- [ ] Killing network mid-run and re-running produces a `FAILED`/`MISSING` lineage row, not a silent gap

**Real-data verification:** Open the USGS site directly in a browser for one of your 3 chosen gauges and manually confirm a `raw_observations` row matches a real recent reading.

---

## Phase 2 — Multi-Source Ingestion + Spark Cleaning

**Objective:** Add breadth (India + global sources) and introduce the Spark cleaning layer that handles real-world messiness — gaps, unit mismatches, out-of-range values.

**Prerequisites:** Phase 1 complete and verified.

**Prompt:**
```
Extend JalDrishti's ingestion to these additional REAL sources, following the
exact same config-driven pattern as Phase 1 (one YAML + one ingestion script
each, no shared hardcoded logic per source):

1. India-WRIS reservoir levels (or data.gov.in / API Setu reservoir dataset if
   India-WRIS access requires registration lead time not yet complete —
   document which one you actually used and why).
2. CGWB groundwater DWLR data (via CGWB/India-WRIS groundwater module).
3. IMD / India-WRIS rainfall data.
4. NOAA GHCN precipitation (BigQuery public dataset — this can be a scheduled
   BigQuery-to-BigQuery federated query/copy rather than a Cloud Storage pull,
   since it's already a BigQuery public dataset).
5. KSNDMC Karnataka telemetric rain gauge data, for our Cauvery basin pilot
   (this is our primary demo dataset — prioritize getting this one fully
   working with real station IDs, not placeholders).

For each source, if live API access is not yet available (e.g., pending
registration), pull and cache a REAL historical data export from the source's
own public portal/download page instead of inventing values — label this
clearly in the source's YAML as `access_mode: historical_export` vs
`access_mode: live_api`, and note the real download URL/date in a comment.

Then write /processing/clean_and_normalize.py as a PySpark job that:
- Reads all raw sources landed so far
- Deduplicates on (source_id, station_id, observed_at)
- Applies unit_conversion from each source's YAML (no inline magic numbers)
- Validates each parameter against a range rule in a new
  /sources/reference_thresholds.yaml (e.g., ph: [0, 14], turbidity_ntu: [0, null])
  with a source_citation field for each threshold — flag out-of-range as
  suspect=true rather than dropping
- Writes cleaned output to BigQuery raw_observations with is_interpolated and
  suspect columns populated correctly
- Logs any source with a real gap (no data for an expected window) explicitly —
  do not forward-fill silently; if you do interpolate for a specific
  visualization need, write the interpolated value to a clearly separate
  column, never merged indistinguishably with real readings

Run this job once on the accumulated real data and report: total rows per
source, % flagged suspect, % interpolated, and any sources still pending live
API access.
```

**Definition of Done:**
- [ ] At least 5 real sources landing in `raw_observations`, spanning India + at least one global source
- [ ] KSNDMC (or the chosen basin's primary telemetry) fully live, not historical-export-only
- [ ] Spark job runs cleanly on real accumulated volume; suspect/interpolated flags are populated, not blank
- [ ] Every threshold used in validation traces to `reference_thresholds.yaml` with a citation, not an inline number

**Real-data verification:** Query `raw_observations` grouped by `source_id` and manually spot-check one row per source against that source's own public portal.

---

## Phase 3 — GPU Acceleration & the Real Benchmark

**Objective:** Produce the honest, on-screen cuDF-vs-pandas and Spark RAPIDS-vs-vanilla-Spark benchmark that the PRD/TRD require — computed against the actual data volume from Phase 2, not a synthetic stress-test dataset.

**Prerequisites:** Phase 2 complete; NVIDIA GPU quota approved; GPU-enabled Spark cluster provisioned.

**Prompt:**
```
Implement the feature computation layer for JalDrishti twice — once CPU-only,
once GPU-accelerated — on the SAME real data from Phase 2, so we can report an
honest speedup number.

1. Write /processing/compute_features.py containing the transformation logic
   (rolling 7-day drawdown rate, per-station z-score anomaly score, groupby
   aggregations by basin/day) using plain pandas.

2. Write /processing/compute_features_gpu.py with IDENTICAL logic but using
   cudf.pandas (or direct cuDF API) instead of pandas.

3. Also configure the Phase 2 Spark job to run twice: once as vanilla Spark,
   once with the RAPIDS Accelerator for Apache Spark plugin enabled on a
   GPU-enabled cluster, via spark.plugins=com.nvidia.spark.SQLPlugin.

4. Write /tests/benchmark_runner.py that runs all 4 combinations (pandas,
   cudf, vanilla Spark, Spark RAPIDS) against the ACTUAL current row count in
   raw_observations, records wall-clock seconds and rows/second for each, and
   writes the results to a new BigQuery table `benchmark_runs` with columns:
   run_id, method, row_count, wall_clock_seconds, rows_per_second, run_at.

Do not hardcode or pre-write any benchmark numbers anywhere in the frontend or
docs — the benchmark panel must always read from benchmark_runs live.

Write engineered output to the features_daily BigQuery table per TRD §6
schema, with computed_by set to 'pandas_v1' or 'cudf_v1' accordingly so we can
trace which engine produced which row.

Report the actual benchmark_runs table contents after running this once.
```

**Definition of Done:**
- [ ] `benchmark_runs` contains 4 real rows (pandas, cudf, vanilla Spark, Spark RAPIDS) from an actual run on real accumulated data
- [ ] Speedup factor is computed dynamically, never a hardcoded string in the UI
- [ ] `features_daily` is populated with real computed values (drawdown rate, anomaly score) — spot-check one station's numbers by hand against raw_observations

**Real-data verification:** Recompute one station's 7-day drawdown rate manually from `raw_observations` and confirm it matches `features_daily`.

---

## Phase 4 — Forecasting & Anomaly Models

**Objective:** Turn engineered features into the actual prediction types required by the PRD (depletion countdown, risk score, groundwater classification, quality anomaly + cause).

**Prerequisites:** Phase 3 complete; `features_daily` has enough historical depth to backtest against (ideally 1+ season of real data; if the accumulated real history is short, be explicit about the limited backtest window rather than padding it).

**Prompt:**
```
Build the forecasting and anomaly models for JalDrishti using ONLY the real
features_daily and raw_observations tables — no synthetic training data.

1. /models/reservoir_depletion.py — a time-series forecasting model (start
   with a simple, defensible baseline: linear trend + seasonal rainfall
   adjustment, or Prophet/XGBoost if you have enough real history) predicting
   days-until-critical-threshold per reservoir station. Output must include a
   confidence interval and the phrase basis (e.g., "based on N years of
   comparable seasons" — compute N from the actual data, don't assert a
   number).

2. /models/risk_score.py — a composite 0-100 score per district/zone,
   combining reservoir trend + groundwater trend + rainfall deficit +
   population served (population from a real public census/gazetteer
   source — cite which one). Output the top contributing factors, not just
   the number.

3. /models/groundwater_classifier.py — classify each block's CURRENT trend
   against its OWN historical multi-year norm (not an arbitrary fixed
   threshold), and separately report CGWB's official Safe/Semi-Critical/
   Critical/Over-Exploited category where available from real CGWB
   publications (store this mapping in reference_thresholds.yaml with
   citation).

4. /models/quality_anomaly.py — per-station anomaly detection (z-score or
   Isolation Forest via cuML) on pH/turbidity/BOD/coliform, plus a rule-based
   likely_cause tagger that correlates the anomaly's signature against
   rainfall timing (runoff), proximity to industrial land use if you have
   that context layer (discharge), or persistent baseline pattern
   (geological) — implement this as an explicit if/elif rule set you can
   show a judge, not a black box.

5. Write /models/backtest.py that holds out the most recent real window,
   trains/computes on the rest, and reports actual MAE/RMSE for the
   depletion forecast — print this honestly even if it's not impressive yet;
   do not tune it to look artificially good on a held-out set you also
   trained on.

Write all outputs to BigQuery with model_name, model_version, computed_at, and
confidence_interval_low/high columns populated. Deploy the serving path via
Vertex AI (or BigQuery ML if that's faster for the hackathon timeline —
document which you chose and why).
```

**Definition of Done:**
- [ ] All 4 model types produce output on real current data, viewable in BigQuery
- [ ] Depletion forecast confidence interval width reflects actual historical variance, not a placeholder ±X%
- [ ] Backtest MAE/RMSE reported and stored, even if the number is imperfect
- [ ] Groundwater classification cites the real CGWB category alongside the own-trend anomaly

**Real-data verification:** Pick one reservoir, manually plot its real historical levels, and sanity-check the forecast line against the visible trend.

---

## Phase 5 — Agentic Layer (ADK Multi-Agent System)

**Objective:** Build the multi-agent system from TRD §9 — this is the centerpiece that turns raw model output into the demo's strongest moment: the live what-if allocation recommendation.

**Prerequisites:** Phase 4 complete; AlloyDB instance provisioned with vector search enabled; a real corpus of grounding documents collected (see step 2 below).

**Prompt:**
```
Build JalDrishti's agentic layer using the Agent Development Kit (ADK) on the
Gemini Enterprise Agent Platform, implementing the agent roles from TRD §9.

1. Collect a REAL grounding document corpus for RAG — actual published
   documents such as: KSNDMC's Drought Vulnerability Assessment methodology,
   CGWB's groundwater categorization criteria document, any published
   drought-management SOP you can find from a real state/central agency.
   Do not write synthetic "SOP-like" text yourself and pass it off as a
   government guideline — if you cannot find enough real documents in time,
   explicitly limit the grounding corpus to what you found and say so.

2. Chunk and embed this corpus into AlloyDB with vector search enabled.

3. Implement these agents in /agents/, each as a scoped ADK agent definition
   with its own tool list and its own service account (per Phase 0's IAM):
   - orchestrator_agent.py — routes requests to the right specialist(s)
   - forecasting_agent.py — reads features_daily + forecast tables
   - anomaly_agent.py — reads quality anomaly output
   - groundwater_agent.py — reads groundwater classification output
   - advisory_agent.py — RAG-grounded over the AlloyDB corpus; every
     recommendation clause must cite which retrieved passage supports it;
     writes DRAFT rows only to allocation_recommendations
     (approved_by_human=false)
   - allocation_agent.py — calls a deterministic Cloud Function
     (/backend/optimizer.py) implementing the constrained allocation logic
     from TRD §8 (protected domestic minimum enforced in code, not left to
     the LLM); exposes a what-if(scenario) tool that recomputes live
   - citizen_qa_agent.py — persona-aware, multilingual (call Cloud
     Translation for non-English), delegates to the above
   - vision_agent.py — handles citizen photo triage via Vertex AI Vision,
     writes to citizen_reports only

4. Write /backend/optimizer.py as a plain deterministic function (linear/
   constrained optimization, e.g., via scipy.optimize or a simple rule-based
   waterfall: domestic minimum first, then critical industry, then
   irrigation) — the LLM agent calls this as a TOOL, it does not compute the
   allocation split itself via free-text reasoning.

5. Write an integration test /tests/test_agent_whatif.py that sends the
   query "what if rainfall drops 20% for 3 months" to the allocation agent
   and asserts: (a) the optimizer tool was actually invoked (not just
   narrated), (b) the domestic minimum constraint held in the output, (c)
   the response references real current data (a real reservoir/basin name
   from our ingested data), not a generic placeholder.

Show me one full example transcript: a citizen query in, the agent's tool
calls, and the final grounded recommendation with its cited source passage.
```

**Definition of Done:**
- [ ] All 8 agents deployed and independently callable
- [ ] Advisory agent's output includes a real citation to a real retrieved passage, for at least 3 test queries
- [ ] Allocation agent's what-if tool call is logged and verifiably invoked (not just described in the LLM's text)
- [ ] Domestic-minimum fairness constraint provably holds across 5+ different what-if scenarios
- [ ] Per-agent IAM: attempt an out-of-scope BigQuery write from the advisory agent's service account and confirm it is denied

**Real-data verification:** Run the what-if test with 3 different rainfall-drop percentages and confirm the numeric split actually changes (not a cached/static response).

---

## Phase 6 — Backend API Layer

**Objective:** Unify model + agent outputs behind the REST API from TRD §11 so the frontend never talks to BigQuery/agents directly.

**Prerequisites:** Phase 5 complete.

**Prompt:**
```
Build /backend as a containerized FastAPI (or Node/Express) service on Cloud
Run implementing exactly the endpoints listed in TRD §11:

- GET  /api/v1/regions/{region_id}/risk-score
- GET  /api/v1/reservoirs/{station_id}/forecast
- GET  /api/v1/quality/{station_id}/anomalies
- GET  /api/v1/groundwater/{block_id}
- GET  /api/v1/allocation/basin/{basin_id}
- POST /api/v1/allocation/basin/{basin_id}/what-if
- POST /api/v1/reports
- POST /api/v1/household/{user_id}/bill-check
- POST /api/v1/agent/query
- GET  /api/v1/benchmarks/latest
- GET  /api/v1/provenance/{metric_id}

Every response body must include, for each numeric value, a nested
"provenance" object: {source, fetched_at or computed_at, model_name if
applicable}. This is not optional metadata — build it into the response
schema itself so the frontend's ProvenanceTooltip component (Phase 7) always
has something real to show.

Add request/response logging (Cloud Logging) and a health check endpoint.
Write OpenAPI/Swagger docs generated from the actual route definitions (not
hand-written separately, to avoid drift).

Write /tests/test_api_contract.py hitting each endpoint against real
underlying data and asserting the provenance object is present and non-null
for every numeric field in the response.
```

**Definition of Done:**
- [ ] All 11 endpoints live and returning real data from BigQuery/agents
- [ ] Every numeric field has a populated provenance object
- [ ] OpenAPI docs auto-generated and match actual routes
- [ ] `/api/v1/benchmarks/latest` returns the real Phase 3 benchmark_runs data, not a cached string

**Real-data verification:** Call each GET endpoint with curl and confirm returned timestamps are recent/real, not far in the past or suspiciously round.

---

## Phase 7 — Web + Mobile PWA Dashboard

**Objective:** Ship the one-codebase responsive PWA from PRD §8 / TRD §12, with the four persona views.

**Prerequisites:** Phase 6 complete.

**Prompt:**
```
Build the JalDrishti frontend as a Next.js app that is also an installable PWA.

1. Set up next-pwa (or equivalent) with a manifest.json (name, icons,
   standalone display mode) and a service worker that caches the last
   successful response per API route for offline viewing.

2. Build a shared component library in /frontend/components:
   - RiskScoreCard (renders score + top contributing factors)
   - ForecastChart (observed vs. predicted, with visible confidence band)
   - AnomalyFeed (ranked list with likely-cause tag)
   - AllocationSimulator (sliders for rainfall delta / duration, calls the
     what-if endpoint live, re-renders the split on response)
   - ProvenanceTooltip (calls /api/v1/provenance/{metric_id} on hover/tap,
     shows source + timestamp — wrap EVERY numeric display in this
     component, no exceptions)
   - AgentQueryBox (natural-language input, calls /api/v1/agent/query,
     renders the response plus any cited source passages)
   - StalenessBanner (renders only when service-worker-cached data is being
     shown; states the cached timestamp explicitly)

3. Build 4 persona routes: /household, /farmer, /industrial, /utility —
   each composed from the shared components per PRD §17's persona reference
   card (which card is primary for which persona).

4. Responsive breakpoints: verify each route at common phone widths (360px,
   390px) and desktop (1280px+) — single-column stacking on mobile, no
   horizontal scroll.

5. Add a language toggle (at least English + one regional language for the
   India pilot) wired to the backend's Cloud Translation-backed agent
   responses.

6. Run Lighthouse and report actual scores for Performance, Accessibility,
   and PWA/installability — do not skip reporting a low score, fix it or
   note it as a known gap.
```

**Definition of Done:**
- [ ] App installable to a phone home screen; opens as standalone app
- [ ] All 4 persona routes render real data end-to-end from the Phase 6 API
- [ ] Every number on every screen has a working ProvenanceTooltip
- [ ] Lighthouse PWA score &gt; 90 (TRD §16 target)
- [ ] Offline mode shows StalenessBanner correctly when network is cut

**Real-data verification:** Open the app on an actual phone (or Chrome DevTools device emulation at minimum), turn off network, confirm the staleness banner appears with a real (not placeholder) cached timestamp.

---

## Phase 8 — Computer Vision Module

**Objective:** Add the citizen-photo and satellite-imagery signal paths from TRD §10.

**Prerequisites:** Phase 7 complete (so citizen reports have somewhere to surface).

**Prompt:**
```
Implement JalDrishti's multimodal computer vision module.

1. /backend routes for POST /api/v1/reports accepting an image upload; store
   the raw image in Cloud Storage, call Vertex AI Vision (or a custom model
   if time allows) to classify turbidity/discoloration severity and
   leak-vs-no-leak, and write the result to citizen_reports (station-agnostic,
   geotagged by user-supplied or device location).

2. A scheduled job /ingestion/sentinel_chlorophyll.py pulling REAL Sentinel-3
   OLCI chlorophyll-a data (via Copernicus Data Space or Earth Engine) for at
   least one real reservoir polygon in our pilot basin, computing a bloom
   index, and writing an alert to features_daily when it crosses a cited
   threshold (in reference_thresholds.yaml).

3. A comparison job /ingestion/jrc_surface_extent.py pulling REAL JRC Global
   Surface Water data for the same reservoir and cross-checking estimated
   surface area against telemetry-reported storage, flagging discrepancies
   above a cited threshold.

Wire a "Citizen Reports" feed into the /utility persona view, showing each
report's photo, AI-classified severity, and location on a map, sitting
alongside (not replacing) the sensor-based anomaly feed.
```

**Definition of Done:**
- [ ] At least one real citizen photo report processed end-to-end (test with a real photo you take yourself of a water sample/tap — labeled as a test submission)
- [ ] Chlorophyll-a job runs against real Sentinel-3 data for a real reservoir polygon
- [ ] Surface-extent cross-check produces a real, non-zero discrepancy metric (or correctly reports "no discrepancy" if telemetry and satellite agree)

**Real-data verification:** Confirm the reservoir polygon coordinates used are the real coordinates of your pilot basin's actual reservoir, not a placeholder bounding box.

---

## Phase 9 — Alerts, Multilingual, Low-Connectivity Hardening

**Objective:** Complete the Should-have alerting and accessibility requirements from PRD §7.7 / §9.

**Prompt:**
```
Implement JalDrishti's alerting and resilience layer.

1. A Cloud Function subscribed to changes in features_daily/
   allocation_recommendations that publishes to Pub/Sub when a configured
   threshold is crossed (thresholds from reference_thresholds.yaml, not
   inline).

2. A second Cloud Function consuming that topic and dispatching via (a) an
   SMS/WhatsApp Business API integration and (b) Firebase Cloud Messaging web
   push to subscribed PWA users. Any alert classified as "public notice"
   severity is written to a pending_advisories table and requires a human
   approval action (a simple approve/reject button in the /utility view)
   before dispatch — do not auto-dispatch public-facing advisories.

3. Extend the frontend's i18n layer to at least 2 languages end-to-end
   (verify agent responses, not just static UI strings, are translated).

4. Verify the service worker's offline cache behaves correctly on a
   simulated slow/flaky connection (Chrome DevTools network throttling) —
   this is a legitimate test tool, not "fake sensor data": you are testing
   how the REAL app behaves under bad network, not fabricating readings.
```

**Definition of Done:**
- [ ] A real threshold crossing (from real data) triggers a real alert dispatch in a test run
- [ ] Human-approval gate demonstrably blocks auto-dispatch of a public-notice-severity item until approved
- [ ] Two languages verified end-to-end including agent-generated text

---

## Phase 10 — Security & Governance Hardening

**Objective:** Close the governance gaps identified in TRD §14 before demo day.

**Prompt:**
```
Harden JalDrishti's security and governance:

1. Run Cloud DLP scans on citizen_reports free-text fields and household
   bill-upload data; confirm PII redaction works on a real test submission
   containing a fake-but-realistic name/phone number you enter yourself for
   testing (clearly a test fixture, not production user data).

2. Catalog every BigQuery/AlloyDB table in Dataplex/Data Catalog with an
   owner, sensitivity level, and access policy.

3. Re-verify every agent service account from Phase 0/5 against the
   least-privilege table in TRD §9 — attempt at least one deliberately
   out-of-scope action per agent and confirm IAM denies it, logging the
   denial.

4. Confirm industrial facility data path never ingests raw meter data —
   audit the code path to prove only aggregate/public Aqueduct data and
   explicit opt-in fields are used.
```

**Definition of Done:**
- [ ] DLP redaction verified on a real test submission
- [ ] Full Dataplex catalog coverage
- [ ] IAM denial logged for at least one deliberate out-of-scope attempt per agent

---

## Phase 11 — End-to-End Testing & Backtest Honesty Pass

**Objective:** One full smoke test per demo basin, plus an honest reporting pass on model accuracy — this is what lets you answer "how do you know this works" with evidence instead of confidence.

**Prompt:**
```
Run and document a full end-to-end smoke test for JalDrishti, covering both
demo basins (Cauvery/Karnataka and the US USGS basin):

1. Trigger ingestion → processing → feature computation → forecasting →
   agent query → dashboard render, and capture screenshots/logs at each
   stage showing real data flowing through.

2. Re-run /models/backtest.py and produce a final, honest accuracy report
   (MAE/RMSE, sample size, date range) for the reservoir depletion forecast.
   Include this report, unedited, in the submission documentation — do not
   cherry-pick only the best-performing station.

3. Re-run the Phase 3 benchmark_runner.py one final time on the full
   accumulated data volume and record the final benchmark_runs numbers to
   quote in the submission.

4. Load-test the /api/v1/agent/query endpoint with 20 concurrent requests
   and report actual p95 latency against the TRD §16 target (&lt;4s).

Produce a single /docs/demo_verification_report.md summarizing all of the
above with real numbers, timestamps, and screenshots — this becomes the
backbone of the submission's "instructions for judges" section.
```

**Definition of Done:**
- [ ] `demo_verification_report.md` exists with real, dated evidence for every claim in the PRD's KPI table (PRD §11)
- [ ] No claim in the submission text description lacks a corresponding line in this report

---

## Phase 12 — Submission Packaging

**Objective:** Package everything into the exact format Hack2Skill's submission flow asks for (see `00_Hackathon_Submission_Package.md` for the full template).

**Prompt:**
```
Prepare JalDrishti's hackathon submission package:

1. Judge access instructions: a live URL to the deployed PWA, a test
   account (or note that no login is required), and direct links to 2-3
   BigQuery/Looker views showing real ingested data, so a judge can verify
   data authenticity themselves without touching code.

2. A 3-minute demo video script (see submission doc for the exact
   storyboard) — record a real screen capture of: (a) a persona dashboard
   with live data, (b) the what-if allocation simulator recomputing live,
   (c) the acceleration benchmark panel showing the real cuDF/Spark RAPIDS
   numbers, (d) a citizen NL query getting a grounded, cited answer.

3. A text description covering project goals, functionality, and technical
   implementation, reusing (not duplicating verbatim in a way that reads as
   padding) content from the PRD executive summary and TRD architecture
   overview.

4. Confirm the category/theme selection matches the official problem
   statement track (AI-Powered Decision Intelligence Platform).

Do not submit any claim in the text description or video that isn't backed
by demo_verification_report.md from Phase 11.
```

**Definition of Done:**
- [ ] Every submission field completed per Hack2Skill's actual form (verify current field list on the submission page before final submit, as forms can change)
- [ ] Video is real screen capture of the real running system, not a mockup/animatic
- [ ] All claims cross-checked against `demo_verification_report.md`

---

## Cross-Phase Rule (applies throughout)

At the end of **every** phase, before moving on, run this check:

> "Could I show a skeptical judge the exact API call, database row, or log line behind every number I just built — right now, live?"

If the answer is no for any value on screen, that phase is not done — go back and wire it to its real source before proceeding. This single check is what separates JalDrishti from a simulated-IoT demo.
