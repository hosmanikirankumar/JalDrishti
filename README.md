# JalDrishti — Global Water Decision Intelligence Platform

JalDrishti is a multi-stakeholder water decision intelligence platform that turns publicly available, real, live government and satellite water data into forecasts, risk scores, anomaly alerts, and recommendations for households, farmers, industrial facilities, and water utilities/governments.

## Real-Data-Only Policy

This is a first-class product requirement, not just an engineering nice-to-have, because it is the single most common way similar projects lose credibility.

1. **No IoT simulation.** The platform never generates fake sensor readings to stand in for a network that doesn't exist. Where no telemetry exists (most of the world, most of the time), the platform uses real satellite/global datasets instead — it does not invent a sensor network.
2. **Forecasts are labeled as forecasts.** A predicted value is never displayed with the same visual treatment as a live reading. It always carries a model name, "as of" date, and confidence interval.
3. **Missing data is shown as missing**, with a visible staleness indicator — never silently interpolated and passed off as current.
4. **Demo mode, if used for offline rehearsal, is visibly labeled** ("Cached snapshot from <timestamp>, not live") and is never the default runtime mode.
5. **Full engineering enforcement** (CI checks, lineage tables, banned-pattern scans) is run via our CI/CD pipeline on every commit.

## Project Structure
- `/infra` — Terraform infrastructure configurations (GCS, BigQuery, IAM, Artifact Registry).
- `/ingestion` — Python ingestion jobs for real public APIs.
- `/processing` — PySpark and GPU-accelerated (cuDF) cleaning and ETL jobs.
- `/models` — Forecasting and anomaly detection models.
- `/agents` — Scoped ADK agent definitions on Vertex AI / Gemini Enterprise Agent Platform.
- `/backend` — FastAPI containerized backend API.
- `/frontend` — Next.js responsive Progressive Web App (PWA).
- `/sources` — YAML configurations per real data source schema.
- `/tests` — Contract, unit, and verification tests.
- `/docs` — Product and Technical Requirements Documents.
