# How to Download the IMD Rainfall Fixture

## What this is
Real IMD (India Meteorological Department) district-wise daily rainfall data.
**Not simulated.**

## Download instructions

### Option A — data.gov.in API (free API key)
1. Register at: https://data.gov.in/user/register
2. Set: `$env:DATAGOVIN_API_KEY="your-key"`
3. Run: `python ingestion/imd_rainfall.py` (script auto-fetches)

### Option B — Manual CSV download
1. Visit: https://data.gov.in/catalog/district-wise-rainfall-normal
2. Download → CSV
3. Save as: `sources/fixtures/imd_rainfall/imd_district_rainfall.csv`

### Option C — IMD Open Data Portal
1. Visit: https://imdpune.gov.in/Clim_Pred_LRF_New/Grided_Data_Download.html
2. Select: District Rainfall, 2023, All India
3. Download CSV

## Expected CSV columns
```
district_code,district,state,actual_rainfall_mm,normal_rainfall_mm,departure_pct,date
KA_MYSURU,Mysuru,Karnataka,45.2,38.1,18.6,2023-07-01
...
```

## License
Open Government License India v1.0 — data.gov.in
