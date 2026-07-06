---
name: real-data-policy
description: >
  Anti-hardcoding scan and verification rules to prevent simulated, mock, or
  fake data usage in production code paths. Triggers on any task touching
  /ingestion, /processing, /models, /backend, or anything that will display a
  number to a user.
---

# Skill: Real-Data-Only Policy

**Trigger:** Any task touching `/ingestion`, `/processing`, `/models`, `/backend`, or
anything that will display a number to a user.

## Rules (non-negotiable, from docs/01_PRD.md §10 and docs/02_TRD.md §15)

1. **Never generate simulated/mock sensor data in production code paths.**
   Banned patterns outside `/tests` or `/fixtures`:
   - `random.uniform`
   - `np.random`
   - `Math.random()`
   - `faker`
   - `mock_sensor`
   - `simulated`
   - Hardcoded literal arrays standing in for sensor readings

2. **Every number shown to a user must trace** to a real API call + timestamp
   (`raw_observations` / `ingestion_lineage`) or a labeled model output with
   `model_name` + confidence interval (`features_daily` / forecast tables).

3. **Forecasts are visually and structurally distinct from live readings** —
   never merge them into one indistinguishable value. Forecasts always carry:
   - `model_name`
   - `computed_at`
   - `confidence_interval_low` / `confidence_interval_high`

4. **Missing/failed data pulls are shown as missing** (with a staleness flag),
   never silently interpolated and passed off as current. The `ingestion_lineage`
   table must record `status=MISSING` for any failed window.

5. **Any cached/offline demo data** is labeled
   `"Cached snapshot from {timestamp} — not live"` and is **never** the default
   runtime mode. Production default is always live.

## Self-Check (run before finishing any task)

> "Could I show a skeptical judge the exact API call or DB row behind every
> number I just built — right now, live?"

If the answer is **no** for any value on screen, the task is **not done** — go
back and wire it to its real source before proceeding.

## CI Enforcement

The anti-hardcoding scan script at `scripts/anti_hardcoding_scan.py` runs as a
mandatory Cloud Build step. It greps `/ingestion`, `/processing`, `/models`,
and `/backend` for all banned patterns and **fails the build** (exit code 1) if
any match is found outside `/tests` or `/fixtures`.
