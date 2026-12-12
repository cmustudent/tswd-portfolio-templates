# Pittsburgh Air Quality Visuals — metrics summary

## Database verification

- SQLite objects verified: **13 core tables** and **4 views**.
- EPA daily records: **8,648 raw rows → 3,749 screened analytical rows**.
- Monitoring network: **8 EPA stations** (only Lawrenceville is inside Pittsburgh) and **86 outdoor PurpleAir sensors**.
- Geography and population context: **90 neighborhoods** with UCSUR demographics and **206 matched city schools**.

## Figure 1 — spatial monitoring gaps

- **58/90** neighborhoods have no QA-passed PurpleAir sensor inside their boundary.
- **10/90** neighborhoods are more than 2 km from any valid EPA or QA-passed PurpleAir sensor.
- **69/90** neighborhoods are more than 3 km from the nearest EPA station.
- Neighborhoods above the 2 km threshold: Overbrook (2.86 km), Crafton Heights (2.88 km), Westwood (2.54 km), Sheraden (2.86 km), Windgap (2.81 km), Fairywood (2.61 km), Chartiers City (2.55 km), Esplen (2.31 km), Marshall-Shadeland (2.07 km), Elliott (2.27 km).

## Figure 2 — equity and sensor-priority matrix

- The plotted vulnerability reference is the median among populated neighborhoods: **49.2/100**.
- Bubble area reflects the combined public + private school count.
- Top ten composite-priority neighborhoods:

| Rank | Neighborhood | Distance to any valid sensor (km) | Vulnerability | Schools | Priority index |
|---:|---|---:|---:|---:|---:|
| 1 | Overbrook | 2.86 | 53.9 | 2 | 70.4 |
| 2 | Brookline | 1.83 | 60.5 | 7 | 68.1 |
| 3 | Hays | 1.53 | 65.6 | 3 | 66.0 |
| 4 | Carrick | 1.67 | 58.1 | 6 | 64.9 |
| 5 | Banksville | 1.19 | 47.2 | 2 | 63.0 |
| 6 | Lincoln Place | 0.41 | 57.8 | 2 | 62.6 |
| 7 | Beechview | 1.89 | 58.6 | 5 | 62.4 |
| 8 | New Homestead | 1.66 | 60.2 | 0 | 60.9 |
| 9 | Squirrel Hill South | 0.68 | 70.0 | 11 | 60.9 |
| 10 | Crafton Heights | 2.88 | 58.5 | 3 | 60.4 |

## Figure 3 — wildfire-event comparison

- 2023 peak daily station mean: **160.1 µg/m³** at **Parkway East Near-Road** on **2023-06-29**.
- 2026 peak daily station mean: **177.7 µg/m³** at **Avalon** on **2026-07-17**.
- Reference lines use the current daily PM2.5 breakpoint convention requested for the presentation: Moderate >9.0, USG >35.4, Unhealthy >55.4 µg/m³.

## Figure 4 — PurpleAir empirical validation and QA/QC

- Local paired sensor: **Troy Hill Outdoor - Pittsburgh**, approximately **1.72 km** from Lawrenceville.
- Matched event days: **16**.
- Raw CF=1: RMSE **31.1**, MAE **20.2**, r **0.95**.
- EPA-corrected: RMSE **26.4**, MAE **16.1**, r **0.95**.
- Network QA: **85/86** sensors are active/QA-passed; **22,049/24,051** daily observations pass QA.
- Caveat: the scatterplot is a nearby-sensor empirical check, not a formal co-location calibration study for all PurpleAir units.

## Figure 5 — school proximity

| School type | <0.5 km | 0.5–1 km | 1–2 km | >2 km | Total |
|---|---:|---:|---:|---:|---:|
| Public | 29 | 33 | 26 | 13 | 101 |
| Private | 44 | 41 | 15 | 5 | 105 |
| All schools | 73 | 74 | 41 | 18 | 206 |

## Reproducibility notes

- Run `generate_visuals.py` with `--data-root` pointing to the extracted `air_quality_database_v2` folder.
- All five PNG files are saved at 300 DPI using `bbox_inches='tight'` and `pad_inches=0.2`.
- Spatial distances are great-circle distances between neighborhood/school points and valid sensor coordinates.