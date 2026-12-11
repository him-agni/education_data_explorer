# Feasibility checks, v2 (Phase 0)

Written for: Himani and any later session building v2. Results of the Phase 0 checks in [`build_plan_v2.md`](build_plan_v2.md), run on 2026-12-11. The v1 checks are in [`feasibility.md`](feasibility.md). The decisions that follow from these results are in D-040 of the [decision log](decision_log.md).

## Summary

The gate is met. Every source except Zillow can be pulled inside Databricks, both ACS periods exist at ZIP level, and a map has a fallback. Four results change details of the plan: MEPS covers only part of the late period and EDGE has ended (so a tract poverty measure replaces it), the ZIP crosswalk moved to HRSA, the 2020 ZIP redraw is larger than expected, and the 2020 ZIP-to-county file has no population. None of them blocks v2.

| # | Check | Result | Notes |
|---|---|---|---|
| 1 | Census API key | pass | Stored as the Databricks secret `education-data-explorer/census-api-key`. Read from the laptop and from a serverless job. |
| 2 | Terms: Census, Zillow, EDGE | pass (Zillow approved by Himani) | See [Terms and credits](#terms-and-credits). |
| 3 | One year of MD and DC from Urban | pass | See [Urban](#urban-institute-api). |
| 4 | ACS 5-year 2015-2019 and 2020-2024 by ZIP area | pass | See [ACS](#acs-by-zip-area). |
| 5 | ZIP-to-ZCTA crosswalk | pass, source changed | See [ZIP and ZIP areas](#zip-codes-and-zip-areas). |
| 6 | 2010-to-2020 ZIP area relationship file | pass, with a finding | See [ZIP and ZIP areas](#zip-codes-and-zip-areas). |
| 7 | EDGE school neighborhood poverty | ended 2021-22; replaced by tract poverty | See [EDGE](#edge-school-neighborhood-poverty). |
| 8 | Last MEPS school year | 2022-23 | See [Urban](#urban-institute-api). |
| 9 | Where each pull runs | inside Databricks, except Zillow | See [Reachability](#where-each-pull-runs). |
| 10 | Map tiles in the deployed app | pass, fallback chosen | See [Map](#map-tiles). |
| 11 | Tables allowed in a Genie space | 50 | See [Genie](#genie). |

## Terms and credits

- **Census (ACS, relationship files).** Census data is public. Apps that use the API must show: *"This product uses the Census Bureau Data API but is not endorsed or certified by the Census Bureau."* It goes in the app footer and the README.
- **Zillow (ZHVI).** Zillow blocks automated reads of its site, so Himani read the Terms of Use in a browser on 2026-12-11. When they mention research data, they only link to the research site; nothing in them covers attribution. The governing statement is on Zillow Group's data page ([Real Estate Metrics](https://www.zillowgroup.com/developers/api/public-data/real-estate-metrics/)):
  > "All data accessed and downloaded from this page is free for public use by consumers, media, analysts, academics, and policymakers, consistent with our published Terms of Use. Proper and clear attribution of all data to Zillow is required."

  **Approved by Himani on 2026-12-11**, on these terms:
  - **Credit** wherever a Zillow number appears (the app footer, `findings.md`, the README): "Home values: Zillow Home Value Index (ZHVI), Zillow Research."
  - **Downloaded by hand** in a browser, never by script, and put in the Volume with a manifest entry. It's about one file (ZHVI by ZIP, monthly).
- **HRSA** (the ZIP crosswalk) is US government data with no use restrictions found. Credit: "ZIP-to-ZCTA crosswalk: HRSA GeoCare Navigator (formerly UDS Mapper)". NCES EDGE was checked too, but is no longer used (see below).

## Urban Institute API

Checked from the laptop. All requests returned HTTP 200 in under 1 second.

| | Maryland (24) | DC (11) |
|---|---|---|
| Schools, directory 2024 | 1,414 | 247 |
| Enrollment 2024 (`grade-99`) | 1,408 | 245 |
| District directory 2024 | 25 | 72 (most are charter LEAs) |
| SAIPE 2024 districts | 24 | 1 (DCPS only; trap 10 confirmed) |
| MEPS 2022 / 2015 schools | 1,397 / 1,409 | 233 / 227 |

- **Years available (Urban's metadata):** school and district directories 1986-2024, SAIPE to 2024, **MEPS 2009-2022**.
- **What a year means:** Urban's `year` is the fall of the school year (codebook: "the 2013-14 academic year is 2013"). So **MEPS ends with 2022-23**, which gives the late period MEPS for 3 of its 5 school years (2020-21 to 2022-23). The early period is complete.
- **School directory fields** that Phase 2 brings back are present for MD and DC: `teachers_fte`, `zip_location`, `latitude`, `longitude`, `free_lunch`, `direct_certification`, `lunch_program`. One DC school had `free_lunch` = -1 (missing), as expected under CEP.
- **MEPS fields:** `meps_poverty_pct`, `meps_poverty_se`, `meps_poverty_ptl`, `meps_mod_poverty_pct`, `meps_mod_poverty_ptl`, plus the IDs.
- **SAIPE fields:** `est_population_total`, `est_population_5_17`, `est_population_5_17_poverty`, `est_population_5_17_poverty_pct`, plus the IDs.

## ACS by ZIP area

Checked from the laptop with the key. Both periods answer for every ZIP area in one request (about 33,000 rows, 4-6 s).

| ACS 5-year | ZIP areas nationally | ZIP areas with DC/MD/VA ZIP prefixes | Median household income missing |
|---|---|---|---|
| 2015-2019 | 33,120 | 1,417 | 145 |
| 2020-2024 | 33,772 | 1,437 | 190 |

- All the fields in the plan exist in both years, with margins of error: median household income (`B19013`), poverty (`B17001`), median gross rent (`B25064`), median home value (`B25077`), owners and renters (`B25003`), race and ethnicity (`B03002`).
- The missing incomes are almost all tiny ZIP areas, where the Census suppresses the median. Silver records them as NULL with a status (trap 5).

## ZIP codes and ZIP areas

- **The crosswalk moved.** UDS Mapper was shut down in 2024. Its successor, HRSA's GeoCare Navigator, publishes the same crosswalk for 2021 to 2025 on its [Resources page](https://data.hrsa.gov/GeoCareNavigator/Resources) (`ZIPCodetoZCTACrosswalk2025UDS.xlsx`, columns `ZIP_CODE, PO_NAME, STATE, ZIP_TYPE, ZCTA, ZIP_JOIN_TYPE`). DC, MD and VA have 2,107 ZIPs in it: 1,430 match a ZIP area directly and 677 (PO boxes and large mailers) are assigned to one by location.
- **School ZIPs almost all match directly.** Comparing every DC/MD/VA school's ZIP with the 2025 crosswalk:

  | School year | Schools | ZIP equals its ZIP area | Maps to a different ZIP area | Not in the crosswalk |
  |---|---|---|---|---|
  | 2015-16 | 3,852 | 3,833 (99.5%) | 12 | 7 |
  | 2024-25 | 3,820 | 3,804 (99.6%) | 10 | 6 |

  The crosswalk only matters for about 0.5% of schools. The unmatched ZIPs are retired or never-used codes, and Phase 3 lists them.
- **The 2020 redraw is large.** 1,442 of the 2020 ZIP areas have land in DC, MD or VA. Comparing land with the 2010 ZIP area of the same code (Census file `tab20_zcta510_zcta520_natl.txt`):

  | Change between 2010 and 2020 | ZIP areas |
  |---|---|
  | Kept at least 95% of their land, both ways | 463 |
  | Changed 5-25% | 739 |
  | Changed more than 25% | 196 |
  | New code in 2020 | 44 |

  Land overstates the effect on people, because most changes are at rural edges. But it means **early and late ACS can't be compared ZIP by ZIP without a population-weighted conversion** of the 2010 ZIP areas to 2020 ones. The relationship file has land and water area only, no population. Options for Phase 3, decided there with Himani:
  - (a) Build population weights from 2020 census blocks (Census block-to-ZIP-area file `tab20_zcta520_tabblock20_natl.txt` plus block populations from the 2020 census API). Census-only, no account.
  - (b) Use a published population-weighted 2010-to-2020 ZIP area crosswalk if one exists (for example from IPUMS NHGIS, which needs a free account). Not checked yet.
  - (c) Whatever the conversion, report change only for ZIP areas that kept most of their residents, and say how many were left out.
- **The 2020 ZIP-to-county file has no population** either (`tab20_zcta520_county20_natl.txt`: land and water area only), but the 2010 one does (`zcta_county_rel_10.txt`; 364 of 1,417 ZIP areas had residents in more than one county). The "most residents" rule for the DMV tag and for states therefore needs 2020 population:
  - **For states:** the 2020 census API publishes population by "zip code tabulation area (or part)" within a state. 10 of the ZIP areas span two or more states.
  - **For counties (the DMV tag):** the same block approach as option (a).

## EDGE school neighborhood poverty

From the [EDGE page](https://nces.ed.gov/programs/edge/Economic/NeighborhoodPoverty): one zipped CSV per school year, **2015-16 to 2021-22, and the program has ended** ("concluded with the release of the 2021-2022 file"). Each year uses a different ACS window, for example 2015-16 uses ACS 2012-2016 and 2021-22 uses ACS 2018-2022.

So EDGE would give the late period only 2 of its 5 school years (2020-21 and 2021-22).

**Decision (Himani, 2026-12-11): EDGE is replaced by a tract poverty measure built from sources we already use.** Each school gets the ACS poverty rate of the census tract it sits in, for each period (ACS 2015-2019 and 2020-2024). This covers both periods completely and lines up with the housing data. It is simpler than EDGE, which weighted the area around each school, and the docs say so.
- **Checked:** Urban's `schools/nhgis/census-2010/{year}` and `census-2020/{year}` endpoints give each school's `tract` (and `county_code`, `block_group`, `geoid_block`) for 2015 to 2023. DC: 250 schools in 2015 and 246 in 2023 under the 2020 boundaries. So each period joins on its own tract boundaries, with no conversion.
- Schools new in 2024-25 (not yet in Urban's NHGIS data) are placed from their coordinates with the Census geocoder, which is free.
- **Other options considered:** each state's own poverty counts (VA "economically disadvantaged", MD free meals adjusted for CEP, DC "at-risk") run to 2024-25, but differ in definition between states and over time. Not used; they could be added later as "as reported" figures.

## Where each pull runs

A one-off serverless job (run as Himani, then its workspace folder deleted) reached every source and read the Census key from the secret scope:

| Source | From Databricks | Time |
|---|---|---|
| Urban API | HTTP 200 | 0.2 s |
| Census API (ACS 2020-2024, one ZIP area, with key) | HTTP 200 | 0.6 s |
| Census files (`www2.census.gov`) | HTTP 200 | 0.3 s |
| HRSA crosswalk | HTTP 200 | 0.2 s |
| NCES EDGE file | HTTP 200 | 0.4 s |
| Zillow | not tried: downloaded by hand (terms) | |

So all pulls except Zillow run inside Databricks and write straight to the Volume, as v1's Urban pull does. The pipeline principal already has READ on the secret scope (D-035), which covers the Census key.

## Map tiles

- The deployed app (`enrollment-explorer`, restarted for this check with `databricks bundle run explorer`) sends **no Content-Security-Policy**: none from the Databricks Apps proxy, from Streamlit or in the page. So a browser may load map tiles from outside hosts.
- The default tile host for Streamlit maps (`basemaps.cartocdn.com`) answers from Himani's network (HTTP 200).
- **Still untested:** a map drawn in a real browser inside the app. That happens in Phase 6.
- **Fallback if tiles fail there:** points drawn over state and county outlines from the Census cartographic boundary files, with no tiles. It needs nothing from outside the app.

## Genie

From the Databricks docs ([Create and manage a Genie Agent](https://docs.databricks.com/aws/en/genie-agents/set-up), "Technical requirements and limits"): "You can add up to 50 tables, views, or metric views to a Genie Agent." v2 plans about 10. The docs give no limit on instructions or example SQL.
