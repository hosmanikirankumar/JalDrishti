# How to Download the India-WRIS / CWC Reservoir Fixture

## What this is
Real CWC (Central Water Commission) daily reservoir storage data.
**Not simulated.** Must be downloaded from the official government source.

## Download instructions (2 options)

### Option A — data.gov.in API (recommended, free API key)
1. Register at: https://data.gov.in/user/register (free, instant)
2. Get your API key from: https://data.gov.in/user/me → "API Key" tab
3. Set env var: `$env:DATAGOVIN_API_KEY="your-key-here"`
4. Run: `python ingestion/india_wris_reservoirs.py`
   (The script will use the live API — no manual download needed)

### Option B — Manual CSV download (no API key needed)
1. Visit: https://data.gov.in/catalog/reservoir-storage-capacity-india
2. Click "Download" → CSV format
3. Save as: `sources/fixtures/india_wris_reservoirs/cwc_reservoirs.csv`

### Option C — CWC Weekly Bulletin (PDF + data table)
1. Visit: https://cwc.gov.in/reservoirwstorage
2. Download the latest weekly bulletin (PDF contains tabular data)
3. Extract the data table to CSV with columns:
   `reservoir_name,current_level_ft,full_reservoir_level_ft,current_storage_tmc,live_storage_pct,date`

## Expected CSV columns
```
reservoir_name,state,current_level_ft,full_reservoir_level_ft,current_storage_tmc,live_storage_pct,date
HIRAKUD,Odisha,620.5,630.0,3450,59.3,2026-07-06
...
```

## License
Open Government License India v1.0
https://data.gov.in/government-open-data-license-india
