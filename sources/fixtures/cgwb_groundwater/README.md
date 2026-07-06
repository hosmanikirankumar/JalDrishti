# How to Download the CGWB Groundwater Fixture

## What this is
Real CGWB (Central Ground Water Board) annual assessment data.
Classification categories use GEC-2015 methodology (Ministry of Jal Shakti).
**Not simulated.**

## Download instructions

### Option A — CGWB Annual Report (recommended)
1. Visit: https://cgwb.gov.in/en/documents/dynamic-ground-water-resources/
2. Download "Dynamic Ground Water Resources of India 2022" (most recent public)
3. The report contains district/block-level Stage of Extraction (SoE) data
4. Extract Table 2 (State-wise assessment) to CSV
5. Save as: `sources/fixtures/cgwb_groundwater/cgwb_dynamic_gw_2022.csv`

### Option B — data.gov.in CGWB dataset
1. Visit: https://data.gov.in/search?title=groundwater+cgwb
2. Search for "Ground Water Resources India"
3. Download CSV; save as above

## Expected CSV columns
```
state_code,state,district,block,stage_of_extraction_pct,category,gw_level_mbgl,assessment_year
KA,Karnataka,Bangalore Urban,Bangalore North,118.5,Over-Exploited,12.3,2022
KA,Karnataka,Tumkur,Tiptur,95.2,Critical,18.7,2022
...
```

## GEC-2015 category thresholds (source: cgwb.gov.in)
- Safe: SoE ≤ 70%
- Semi-Critical: 70% < SoE ≤ 90%
- Critical: 90% < SoE ≤ 100%
- Over-Exploited: SoE > 100%

## License
Government of India open data — cgwb.gov.in
