# How to Download the KSNDMC Karnataka Fixture
# PRIMARY HACKATHON DEMO DATASET — Cauvery basin pilot

## What this is
Real KSNDMC (Karnataka State Natural Disaster Monitoring Centre) hourly
telemetric rain gauge data from 6,495 gram panchayat stations.
**Not simulated. This is the core demo dataset for the Cauvery basin.**

## Download instructions

### Option A — NWIC National Water Data Portal (recommended)
1. Visit: https://nwic.gov.in/data-download/rainfall-telemetry-hourly
2. Select: State = Karnataka, Year = 2023, District = All
3. Download CSV
4. Save as: `sources/fixtures/ksndmc_karnataka/ksndmc_rainfall_2023.csv`

### Option B — KSNDMC official portal
1. Visit: https://www.ksndmc.org/RainfallReport.aspx
2. Select: Annual Report 2022-23
3. Download station-level rainfall data CSV

### Option C — Request from KSNDMC
For real-time telemetry data:
Email: director@ksndmc.org
Subject: "Data sharing request for research/academic use — JalDrishti water monitoring"
(Response typically within 1-2 weeks for non-commercial requests)

## Expected CSV columns
```
station_code,station_name,taluk,district,latitude,longitude,rainfall_mm,datetime_ist
KA_CAUVERY_KUSHALNAGAR,Kushalnagar,Somwarpet,Kodagu,12.3,75.9,12.4,2023-07-15 08:00:00
...
```

## Why this matters
This is the PRIMARY demo dataset. Real data from real Karnataka rain gauges
powers the Cauvery basin depletion countdown on the dashboard.
Every mm of rainfall shown is from a real sensor at a real location.

## License
Open Government License India v1.0
KSNDMC data sharing: ksndmc.org (non-commercial research use)
