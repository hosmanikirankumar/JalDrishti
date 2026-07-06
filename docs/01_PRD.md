# JalDrishti — Global Water Decision Intelligence Platform
## Product Requirements Document (PRD)

| | |
|---|---|
| **Document version** | 1.0 |
| **Date** | July 6, 2026 |
| **Event** | Google Cloud Gen AI Academy APAC 2026 — Cohort Hackathon (organized by Google Cloud + Hack2Skill) |
| **Track / Problem statement** | AI-Powered Decision Intelligence Platform |
| **Companion documents** | `02_TRD.md` (Technical Requirements), `03_Phase_Wise_Build_Prompts.md` (build execution), `00_Hackathon_Submission_Package.md` (submission wrapper) |
| **Status** | Build-ready draft |

---

## 0. How to read this document set

This PRD defines **what** to build and **why**. The TRD defines **how** to build it (architecture, schemas, APIs). The Phase-Wise Build Prompts document is the **execution script** — literal prompts you feed to an AI coding agent (Claude Code or similar), phase by phase, to produce the actual codebase. The Submission Package document maps everything back onto the exact fields Hack2Skill's submission form asks for (judge access instructions, 3-minute demo video, text description, category).

Every requirement in this PRD carries a tag showing which hackathon rubric line it satisfies, using this key:

- **[USER]** — clear real-world user and problem
- **[DECISION]** — specific decision/bottleneck/workflow dependent on data
- **[PIPELINE]** — data ingestion/cleaning/analysis/modeling/visualization
- **[OUTPUT]** — dashboard, forecast, alert, ranking, risk score, or recommendation
- **[ACCEL]** — evidence that acceleration (GPU/NVIDIA) improves the experience
- **[GCP]** / **[NVIDIA]** — uses the named ecosystem tool

---

## 1. Executive Summary

JalDrishti is a **multi-stakeholder water decision intelligence platform** that turns publicly available, real, live government and satellite water data into forecasts, risk scores, anomaly alerts, and recommendations for four groups who currently have no shared view of the same resource: **households, farmers, industrial facilities, and water utilities/governments**. It runs on a single data and agent backbone (Google Cloud + NVIDIA RAPIDS) with two entry points — a **free global individual layer** that works anywhere on day one using only public satellite/government data, and an **optional institutional layer** that any utility can plug real telemetry into for hyper-local accuracy.

The platform's defining engineering constraint, driven directly by this project's stated goal, is: **no simulated sensors, no hardcoded numbers, no fabricated demo data.** Every number on the dashboard is traceable to a real API call, a real timestamp, and a real source. Where a number is a forecast rather than a live reading, it is explicitly labeled as a forecast with an uncertainty band and a stated basis — never disguised as a live sensor value.

JalDrishti is designed to be demoed against **two independent countries' real data** (India via India-WRIS/CGWB/CWC, and the United States via USGS Water Services) to make the "works globally" claim checkable by a judge live, not just asserted in a slide.

---

## 2. Problem Statement (official, as issued)

> Build an AI-powered Decision Intelligence Platform that leverages data, AI models, and intelligent automation to help individuals, communities, organizations, and city stakeholders analyze information, generate insights, predict outcomes, and make better decisions that improve everyday life and community well-being.

JalDrishti answers this literally: the "communities, organizations, and city stakeholders" are named as households, farmers, industrial facilities, and utility/government bodies, and the "everyday life and community well-being" outcome is measured in days-until-shortage, safe-to-drink status, and irrigation timing — decisions people and institutions make every week, not abstract dashboards.

---

## 3. Product Vision

**One sentence:** *Give every person, farm, factory, and water authority on Earth an honest, real-time answer to "what is happening to my water, and what should I do about it" — without requiring anyone to install a sensor or sign a government contract first.**

Vision pillars:
1. **Zero-dependency global layer** — works for any individual anywhere from day one using only public satellite + government open data.
2. **Config-driven institutional upgrade** — any utility/state/country plugs in real telemetry through a schema-mapping config, not a rebuild.
3. **Agentic, not just predictive** — the system doesn't just show a number, it reasons across competing stakeholder demands and proposes a specific, explainable recommendation.
4. **Radically honest data provenance** — every figure is clickable to its source, fetch time, and (if a forecast) its model and confidence interval.

---

## 4. Goals and Non-Goals

### 4.1 Goals (hackathon build)
- **[USER][DECISION]** Ship working, real-data decision support for at least: 1 household flow, 1 farmer flow, 1 industrial flow, 1 utility/government flow.
- **[PIPELINE]** Ingest from **8+ real public APIs** across 2 countries/regions with a scheduled, resumable pipeline (no manual CSV drops).
- **[OUTPUT]** Produce all five rubric output types: forecast, alert, ranking, risk score, recommendation.
- **[ACCEL][NVIDIA]** Produce a reproducible, on-screen benchmark: cuDF vs. pandas and Spark RAPIDS vs. vanilla Spark, on the actual ingested data volume.
- Ship a **responsive web app that is also an installable mobile PWA**, with one shared codebase, so "works on phone and website" is true without building two apps.
- Demonstrate the **agentic layer** (multi-agent, tool-scoped, RAG-grounded) making a cross-stakeholder allocation recommendation live, including a "what-if" scenario the judge can type in themselves.

### 4.2 Non-Goals (explicitly out of scope, stated up front to protect scope discipline)
- Not attempting to replace or override official government drought/shortage declarations — the platform is decision **support**, not an authority.
- Not resolving interstate/international river-sharing disputes (e.g., Cauvery tribunal-type questions) — scoped to intra-basin allocation support only.
- Not building a certified water-quality testing device — quality signals come from existing monitoring networks and crowdsourced photos, not from a new hardware sensor invented for this project.
- Not building two separate native mobile codebases (iOS + Android) for the hackathon — one PWA codebase, with native wrapping noted as a post-hackathon roadmap item.

---

## 5. Target Users & Personas

| # | Persona | Who they are | Where their data comes from (real, no telemetry required unless noted) |
|---|---|---|---|
| 1 | **Household / Individual** | Any renter or homeowner, anywhere in the world | Public reservoir/groundwater/rainfall data for their region, self-uploaded utility bill (optional), self-reported photo of tap water (optional) |
| 2 | **Farmer / Agriculture** | Smallholder farmer, irrigation department, agri-extension worker | NASA SMAP soil moisture, FAO AQUASTAT, rainfall forecast, groundwater block classification |
| 3 | **Industrial facility** | Manufacturing, F&B processing, textile, data center, mining operator | WRI Aqueduct Water Risk Atlas (public, basin-level), self-declared facility location |
| 4 | **Utility / Government** | Water board engineer, CWC/CGWB/state water resources dept, disaster management officer | Real telemetry: India-WRIS reservoir levels, CGWB groundwater DWLR network, CWC/CPCB water quality stations, USGS gauges (US) |
| 5 | **Citizen contributor** (cross-cutting) | Any of the above, in a reporting capacity | Crowdsourced photo/text reports of leaks or discolored water — enriches the platform where no telemetry exists at all |

---

## 6. User Stories (Must-have flows for the hackathon build)

### 6.1 Household [USER][DECISION][OUTPUT]
- As a **renter with no smart meter**, I want to see my area's shortage risk this month, so I can decide whether to store water in advance.
- As a **homeowner**, I want to upload my last two water bills, so the system flags a possible leak from a consumption anomaly — without me installing any hardware.
- As **any user**, I want to type "is my tap water safe today" in my own language and get a grounded answer, not a generic disclaimer.

### 6.2 Farmer / Agriculture [USER][DECISION][OUTPUT]
- As a **smallholder farmer**, I want an irrigation-timing recommendation for this week, based on soil moisture and rainfall forecast, so I don't over- or under-water.
- As a **farmer in a Critical/Over-Exploited groundwater block**, I want an explicit warning before the season that my usual borewell depth may fail, so I can plan.

### 6.3 Industrial [USER][DECISION][OUTPUT]
- As a **plant sustainability manager**, I want my facility's basin-level water risk score (physical + regulatory), so I can justify a recycling investment to my board.
- As the **same manager**, I want to see how my facility's demand affects the basin allocation model during a stress event, so I understand my exposure before a regulator does.

### 6.4 Utility / Government [USER][DECISION][OUTPUT]
- As a **reservoir operator**, I want a depletion countdown with a confidence interval, so I know when to adjust release rate.
- As a **district disaster management officer**, I want a ranked list of taluks/blocks by shortage severity × population, so I know where to send tankers first.
- As a **water quality inspector**, I want anomalies ranked with a likely-cause tag (runoff vs. discharge vs. geological), so I know which 12 stations to actually visit this week.

### 6.5 Cross-cutting agentic flow (the demo centerpiece) [DECISION][OUTPUT]
- As **any stakeholder**, when the basin is flagged as stressed, I want the system to propose a specific sector-by-sector allocation split with a stated rationale and a protected minimum for domestic use — and I want to be able to type "what if rainfall drops 20% for 3 months" and see it recompute live.

---

## 7. Functional Requirements (MoSCoW, by module)

### 7.1 Data ingestion
| Priority | Requirement |
|---|---|
| **Must** | Scheduled pull (not manual) from 8+ real public APIs (see TRD §3 for full catalog), landing raw payloads in Cloud Storage with fetch timestamp and source hash |
| **Must** | Handle real-world gaps: missing telemetry windows, rate-limited APIs, malformed responses — logged, not silently masked |
| **Should** | Config-driven onboarding of a new station/agency/country without code changes (station ID, unit, schema mapping only) |
| **Could** | Backfill historical data on first run (multi-year) for forecasting baselines |

### 7.2 Data processing & warehouse
| Priority | Requirement |
|---|---|
| **Must** | Spark job cleans, deduplicates, validates schema, and unit-normalizes all sources into common BigQuery tables |
| **Must** | BigQuery serves as the single historical warehouse and feature store queried by all downstream models and agents |
| **Should** | Data lineage table recording source → transform → destination for every row batch |

### 7.3 Acceleration layer
| Priority | Requirement |
|---|---|
| **Must** | cuDF-accelerated rolling-window/groupby/anomaly computation on the full ingested volume |
| **Must** | Spark RAPIDS-accelerated version of the same Spark ETL job, same code, GPU-enabled cluster |
| **Must** | On-dashboard, real (not claimed) benchmark panel: wall-clock seconds, rows/sec, CPU vs. GPU, computed against the actual data volume ingested that run |

### 7.4 Prediction & AI modules
| Priority | Requirement | Output type |
|---|---|---|
| **Must** | Reservoir depletion countdown (days to threshold ± confidence) | Forecast |
| **Must** | District/zone water security risk score (0–100) | Risk score |
| **Must** | Groundwater decline classification vs. own historical norm | Alert |
| **Must** | Water quality anomaly detection + likely-cause tag | Alert |
| **Must** | Tanker/relief allocation priority order | Ranking |
| **Must** | Cross-sector basin allocation recommendation + what-if simulator | Recommendation |
| **Should** | Household leak/bill-spike anomaly detection | Alert |
| **Should** | Farmer irrigation timing recommendation | Recommendation |
| **Should** | Industrial facility water risk score (from WRI Aqueduct) | Risk score |
| **Could** | Satellite-only algal bloom detection (chlorophyll-a) | Alert |
| **Could** | Citizen photo-based water quality triage | Alert |
| **Could** | Waterborne-disease correlation early warning | Alert |

### 7.5 Agentic layer
| Priority | Requirement |
|---|---|
| **Must** | Multi-agent system (not one monolithic prompt) built on Google's Agent Development Kit, with distinct scoped agents (forecasting, anomaly, advisory, allocation, citizen Q&A) |
| **Must** | Advisory/recommendation agent is RAG-grounded (retrieval over real drought-management SOPs / published guidelines), not freely generative |
| **Must** | Every agent's data access is scoped (read-only over specific BigQuery views); no agent can silently write to raw source tables |
| **Should** | Natural-language query box on every dashboard view, persona-aware |
| **Should** | Multilingual responses (at minimum English + one regional language for the India demo) |

### 7.6 Dashboard (web + mobile)
See §8 for the full parity matrix. Persona-based views (household / farmer / industrial / utility) sharing one design system and one codebase.

### 7.7 Alerting
| Priority | Requirement |
|---|---|
| **Must** | In-app alert feed per persona |
| **Should** | SMS/WhatsApp push when a risk score crosses a configured threshold, reusing an existing public channel pattern where one exists (e.g., a Varuna-Mitra-style helpdesk number for the India pilot) rather than inventing a new one |
| **Could** | Push notification via the PWA (web push / FCM) |

---

## 8. Dashboard Requirements — Web + Mobile Parity

**Product decision:** JalDrishti ships as **one responsive Progressive Web App (PWA)** — not two separate codebases — because a hackathon timeline cannot responsibly support building and maintaining a native iOS app, a native Android app, and a web app in parallel without any of them being real. A PWA:
- Runs at a normal URL in any browser (desktop or mobile) — satisfies "website."
- Is installable to a phone's home screen, works offline for last-known-good data, and can receive push notifications — satisfies "works on the phone" as a first-class app, not a shrunk website.
- Is a single codebase, so the "no hardcoded, no fake demo" engineering discipline only has to be enforced once.

Native app wrapping (e.g., via Capacitor) is documented in the TRD as a post-hackathon roadmap step, not a hackathon deliverable.

| Capability | Web (desktop browser) | Mobile (same PWA, phone) |
|---|---|---|
| Persona dashboard (4 views) | Full charts, tables, map | Same views, single-column responsive layout |
| Natural-language query box | Yes | Yes |
| What-if allocation simulator | Full interactive sliders | Simplified touch-friendly sliders |
| Alerts feed | In-page panel | In-page panel + push notification |
| Photo upload for citizen reporting | Drag-and-drop | Native camera capture |
| Offline behavior | Not required | Last-known-good cached view with visible "stale since &lt;timestamp&gt;" banner |
| Multilingual toggle | Yes | Yes |
| Installability | N/A | "Add to Home Screen" manifest, works as a standalone app icon |

---

## 9. Non-Functional Requirements

| Category | Requirement |
|---|---|
| **Scalability** | Adding a new country/agency is a config change (station list + schema mapping), not a code change — proven by demoing 2 countries |
| **Reliability** | Ingestion jobs retry with exponential backoff; a failed source degrades gracefully (last-known-good + staleness flag), never silently substitutes fabricated values |
| **Performance** | Dashboard first-load p95 &lt; 2.5s on web; agent query response p95 &lt; 4s |
| **Accessibility** | WCAG 2.1 AA color contrast minimum; multilingual toggle; low-bandwidth mode (compressed payloads, no heavy map tiles on slow connections) |
| **Security & privacy** | Household bill/photo uploads are per-user private by default; industrial facility data is aggregate/opt-in only, never raw meter data without consent |
| **Explainability** | Every prediction shows: value, confidence interval or "N/A — deterministic," data sources used, and whether it is statistical (model) or generative (LLM-narrated) |
| **Data provenance** | Every displayed number is clickable/hoverable to reveal source name, API endpoint, and fetch timestamp |

---

## 10. Real-Data-Only Policy (product-level statement)

This is a first-class product requirement, not just an engineering nice-to-have, because it is the single most common way similar projects lose credibility with judges.

1. **No IoT simulation.** The platform never generates fake sensor readings to stand in for a network that doesn't exist. Where no telemetry exists (most of the world, most of the time), the platform uses real satellite/global datasets instead — it does not invent a sensor network.
2. **Forecasts are labeled as forecasts.** A predicted value is never displayed with the same visual treatment as a live reading. It always carries a model name, "as of" date, and confidence interval.
3. **Missing data is shown as missing**, with a visible staleness indicator — never silently interpolated and passed off as current.
4. **Demo mode, if used for offline rehearsal, is visibly labeled** ("Cached snapshot from &lt;timestamp&gt;, not live") and is never the default runtime mode.
5. Full engineering enforcement (CI checks, lineage tables, banned-pattern scans) is specified in TRD §15.

---

## 11. Success Metrics / KPIs

| Metric | Target for hackathon submission |
|---|---|
| Real public data sources integrated | ≥ 8, across ≥ 2 countries/regions |
| Rubric output types demonstrated live | 5 / 5 (forecast, alert, ranking, risk score, recommendation) |
| GPU acceleration speedup shown on-screen | ≥ 3x on the actual ingested data volume (cuDF vs. pandas; Spark RAPIDS vs. vanilla Spark) |
| Persona flows fully working end-to-end | 4 / 4 (household, farmer, industrial, utility) |
| Dashboard parity (web = mobile PWA) | 100% of Must-have features |
| Every displayed value traceable to source | 100% (spot-checked in demo) |
| Countries demoable live | 2 (India + US) |
| Forecast backtested accuracy | Reservoir depletion MAE reported openly, even if imperfect — judges reward honesty over unverifiable claims |

---

## 12. Assumptions, Dependencies, Constraints

- Government open-data endpoints (India-WRIS, data.gov.in, CGWB) may have inconsistent uptime or require registration lead time — historical data should be cached early in the build, not the night before the demo (see Phase-Wise doc, Phase 1).
- Rate limits on free-tier public APIs apply; ingestion must respect and log them, not bypass them.
- Team has access to a Google Cloud project with billing enabled and GPU quota (NVIDIA GPUs on Google Cloud) approved ahead of the build window.
- WRI Aqueduct and FAO AQUASTAT are used as public, aggregate industrial/agricultural context — no real corporate telemetry is required or claimed.

---

## 13. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| A government API is down during the live demo | Cache a solid multi-week historical slice early; demo runs on cached-but-real data with a visible "last fetched" timestamp if live pull fails, never a silently fabricated substitute |
| Judges challenge "is this real data" | Provenance tooltip on every number; show the actual curl/API call in the demo |
| Scope creep across 4 personas dilutes depth | One basin (Cauvery, Karnataka) is built end-to-end first; other basins/countries are config additions, clearly labeled "architected, not fully populated" if time-constrained |
| GPU quota/approval delay | Request NVIDIA GPU on Google Cloud quota in Phase 0, not Phase 3 |
| Advisory agent gives ungrounded or overconfident text | RAG-grounding is mandatory before the agent ships; output is explicitly labeled "AI-drafted recommendation, human-in-the-loop for anything acted upon" |

---

## 14. Scope Phasing Summary (full detail in Phase-Wise Build Prompts doc)

| Stage | Scope |
|---|---|
| **Hackathon build (pilot)** | Cauvery basin, Karnataka (KSNDMC + CNNL-equivalent public reservoir data + CGWB + CWC/CPCB) **plus** one US basin via USGS, to prove global config-portability |
| **Statewide** | All Karnataka reservoirs, same pipeline, config addition only |
| **National** | Plug in CWC/India-WRIS nationally; USGS nationally for the US |
| **Global** | Add JRC Global Surface Water + NASA GRACE as a zero-telemetry fallback layer for any country with no public sensor network |

---

## 15. Hackathon Rubric Alignment Matrix

| Rubric line | JalDrishti evidence |
|---|---|
| Clear real-world user | 4 named personas with distinct, real decisions (§5, §6) |
| Specific decision/bottleneck dependent on data | Irrigation timing, leak detection, facility risk, reservoir release, tanker allocation, cross-sector rationing |
| Ingest/clean/analyze/model/visualize pipeline | Cloud Storage → Spark → BigQuery → RAPIDS → ML/agents → dashboard (full TRD §1–§13) |
| Useful output (dashboard/forecast/alert/ranking/risk score/recommendation) | All five types shipped, mapped in §7.4 |
| Acceleration evidence | On-screen cuDF/Spark RAPIDS benchmark on real ingested volume (§7.3, TRD §7) |
| 2+ Google Cloud tools | Cloud Storage, BigQuery, Managed Service for Apache Spark, Gemini Enterprise Agent Platform + ADK, Looker/custom dashboard, Cloud Run, AlloyDB, GKE (optional) |
| 2+ NVIDIA tools | RAPIDS, cuDF, Spark RAPIDS, (optional) cuML/cuGraph |
| Conversational NL interface | Persona-aware NL query box, multilingual |
| LLMs + RAG | Advisory agent grounded via AlloyDB vector search over real SOPs/policy documents |
| Multimodal AI | Citizen photo triage (vision) + tabular telemetry fusion |
| Predictive analytics/forecasting | Depletion countdown, risk score, drought early-warning |
| Workflow automation | ADK multi-agent orchestration, scheduled ingestion, automated alerting |
| Responsible/explainable AI | Statistical-vs-generative labeling, confidence intervals, scoped agent permissions, human-in-the-loop on advisories |
| Relevance to APAC region | India pilot (Karnataka/Cauvery basin) is the primary demo region; architecture generalizes globally |

---

## 16. Out of Scope for Hackathon Build (explicit, protects against overreach criticism)

- Full national rollout across all Indian states (architected, not populated)
- Native iOS/Android app store submission
- Real corporate industrial telemetry integration (uses public Aqueduct risk data only)
- Automated, non-human-reviewed public alert dispatch (advisories are drafted by AI, approved by a human before dispatch)
- Interstate/international water-sharing arbitration

---

## 17. Appendix — Persona Quick Reference Card

| Persona | Primary screen | Primary prediction seen first | Primary action enabled |
|---|---|---|---|
| Household | "Is my water OK this month?" | Local shortage risk score + quality flag | Upload bill for leak check, ask NL question |
| Farmer | "Should I irrigate this week?" | Soil moisture + rainfall-based irrigation timing | View groundwater block trend, plan sowing |
| Industrial | "What's my facility's water risk?" | Basin-level Aqueduct risk score | Run what-if allocation scenario for their sector |
| Utility/Government | "Where do I act first?" | Ranked risk list with rationale | Approve/edit AI-drafted advisory, view depletion countdowns |
