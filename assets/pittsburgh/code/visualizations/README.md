# Pittsburgh Air Quality Visuals Package — Team Guide

This package contains five publication-ready (300 DPI) figures, their underlying metrics summary, and the reproducible plotting script for the **CMU Heinz College ConsultingLab — City of Pittsburgh Air Quality Project**.

---

## Package Contents

| File | Description |
|---|---|
| `README.md` | This quick-start guide for team members |
| `fig1_spatial_monitoring_gaps.png` | Citywide map of monitoring coverage & `>2 km` blind spots |
| `fig2_equity_sensor_priority_matrix.png` | Vulnerability vs. sensor distance matrix & priority neighborhoods |
| `fig3_wildfire_episodes_comparison.png` | 2023 vs. 2026 wildfire smoke PM2.5 episode comparison |
| `fig4_purpleair_calibration_validation.png` | PurpleAir EPA correction check & network QA/QC summary |
| `fig5_school_proximity_exposure.png` | Public vs. private school distance to nearest valid sensor |
| `chart_metrics_summary.md` | Exact verified numbers and tables behind every figure |
| `generate_visuals.py` | Reproducible Python script that generates all 5 figures |

---

## Quick Reference: Which Figure Goes Where?

| Figure | Core Question Answered | Key Takeaway | White Paper Section |
|---|---|---|---|
| **Fig 1** (`fig1_spatial_monitoring_gaps.png`) | *Where are the physical monitoring blind spots?* | Only 1 EPA station in city limits (Lawrenceville); **10/90** neighborhoods are `>2 km` from any valid sensor (all in the SW/W corridor). | **Sec. 3** (Data & Monitoring Gaps) |
| **Fig 2** (`fig2_equity_sensor_priority_matrix.png`) | *Where should new sensors be prioritized?* | Crosses sensor distance with UCSUR vulnerability (`median = 49.2`) & school count, supporting a **two-track** strategy (SW blind spots + high-vulnerability/school-dense South neighborhoods). | **Sec. 5 / Sec. 6** (Opportunities & Recommendations) |
| **Fig 3** (`fig3_wildfire_episodes_comparison.png`) | *How severe are regional wildfire smoke spikes?* | Both **2023** (`160.1 µg/m³` at Parkway East) and **2026** (`177.7 µg/m³` at Avalon) drove countywide spikes well above the `Unhealthy (>55.4 µg/m³)` threshold. | **Sec. 2** (Wildfire Response Review) |
| **Fig 4** (`fig4_purpleair_calibration_validation.png`) | *Can low-cost PurpleAir sensors be trusted?* | Dual-channel QA retains **85/86** sensors (**91.7%** of daily rows). EPA humidity correction cuts RMSE from **31.1 → 26.4 µg/m³** (`r = 0.95`) in a local paired check. | **Sec. 3** (Data Quality & Methodology) |
| **Fig 5** (`fig5_school_proximity_exposure.png`) | *How exposed are city schools?* | **18/206** city schools are `>2 km` from any valid sensor; **public schools are 2.7× more likely** than private schools to be in this blind spot (`12.9%` vs. `4.8%`). | **Sec. 4** (Public Communication & Sensitive Populations) |

---

## Figure-by-Figure Details

### Figure 1 — Spatial Monitoring Gaps (`fig1_spatial_monitoring_gaps.png`)
- **What it shows**: Choropleth map of all 90 official City of Pittsburgh neighborhoods shaded by distance to the nearest valid monitor (8 EPA regulatory stations + 85 QA-passed outdoor PurpleAir sensors).
- **Key numbers**:
  - **69/90** neighborhoods are `>3 km` from the nearest EPA regulatory station.
  - **58/90** neighborhoods have no QA-passed PurpleAir sensor inside their boundary.
  - **10/90** neighborhoods remain `>2 km` from *any* valid sensor: **Crafton Heights** (`2.88 km`), **Overbrook** (`2.86 km`), **Sheraden** (`2.86 km`), **Windgap** (`2.81 km`), **Fairywood** (`2.61 km`), **Chartiers City** (`2.55 km`), **Westwood** (`2.54 km`), **Esplen** (`2.31 km`), **Elliott** (`2.27 km`), and **Marshall-Shadeland** (`2.07 km`).
- **Original sources**: U.S. EPA AQS, PurpleAir, City of Pittsburgh GIS (via WPRDC).

### Figure 2 — Equity & Sensor-Priority Matrix (`fig2_equity_sensor_priority_matrix.png`)
- **What it shows**: Scatter/bubble plot of distance to nearest valid sensor (`x`-axis) vs. UCSUR 2024 demographic vulnerability score (`y`-axis, `0–100`), with bubble size scaled by total public + private school count.
- **Key numbers**:
  - Median vulnerability across populated neighborhoods: **49.2 / 100**.
  - Red numbered points (`1–10`) highlight the **10 neighborhoods `>2 km`**, ordered by composite priority index.
  - Annotated blue bubbles (`<2 km`, upper-left/center) highlight high-vulnerability, school-dense South/East neighborhoods (**Squirrel Hill South** `11 schools`, **Brookline** `7 schools`, **Carrick** `6 schools`, **Hays**) to illustrate the **two-track deployment strategy**.
- **Original sources**: U.S. EPA AQS, PurpleAir, UCSUR Neighborhood Profiles (2024 / ACS 5-Year), City of Pittsburgh / WPRDC School & GIS Data.

### Figure 3 — Wildfire Smoke Episodes Comparison (`fig3_wildfire_episodes_comparison.png`)
- **What it shows**: Side-by-side daily mean PM2.5 time series for the **June 25–July 3, 2023** and **July 14–21, 2026** wildfire smoke windows across Allegheny County regulatory stations (shaded band = county station min–max range; navy = county median; red = Lawrenceville/Pittsburgh).
- **Key numbers**:
  - **2023 peak**: **160.1 µg/m³** at Parkway East Near-Road (`2023-06-29`).
  - **2026 peak**: **177.7 µg/m³** at Avalon (`2026-07-17`), bridged using ACHD/WPRDC hourly `PM25_640` records to overcome EPA AQS reporting lag.
  - Horizontal reference lines reflect revised daily PM2.5 AQI breakpoints: **Moderate (`>9.0`)**, **USG (`>35.4`)**, and **Unhealthy (`>55.4 µg/m³`)**.
- **Original sources**: U.S. EPA AQS, Allegheny County Health Department (ACHD) via WPRDC.

### Figure 4 — PurpleAir QA/QC & EPA Correction Validation (`fig4_purpleair_calibration_validation.png`)
- **What it shows**:
  - *Left panel*: Paired comparison of **Troy Hill Outdoor** (`~1.72 km` from Lawrenceville) vs. Lawrenceville regulatory readings across **16 matched wildfire event days** (2023 & 2026).
  - *Right panel*: Network-wide dual-channel QA/QC pass rates.
- **Key numbers**:
  - Raw CF=1: **RMSE = 31.1 µg/m³**, **MAE = 20.2 µg/m³**, **r = 0.95**.
  - EPA-corrected (Barkjohn et al., 2021): **RMSE = 26.4 µg/m³** (`-15.1%`), **MAE = 16.1 µg/m³** (`-20.3%`), **r = 0.95**.
  - Network QA: **85/86 (98.8%)** outdoor sensors active/QA-passed; **22,049/24,051 (91.7%)** daily observations pass dual-channel screening.
- **Original sources**: U.S. EPA AQS, ACHD via WPRDC, PurpleAir.

### Figure 5 — School Proximity to Valid Sensors (`fig5_school_proximity_exposure.png`)
- **What it shows**: Stacked horizontal bar chart comparing **101 public** and **105 private** schools (`206` total within city limits) by distance to the nearest valid EPA or QA-passed PurpleAir sensor.
- **Key numbers**:
  - **Public (101)**: `29` (`<0.5 km`), `33` (`0.5–1 km`), `26` (`1–2 km`), **`13` (`>2 km`, `12.9%`)**.
  - **Private (105)**: `44` (`<0.5 km`), `41` (`0.5–1 km`), `15` (`1–2 km`), **`5` (`>2 km`, `4.8%`)**.
  - **All schools (206)**: **`18` (`8.7%`)** are `>2 km` from any valid sensor; public schools are **2.7×** more likely than private schools to fall in this blind spot.
- **Original sources**: U.S. EPA AQS, PurpleAir, Pittsburgh Public Schools & Allegheny County Private Schools (via WPRDC), City of Pittsburgh GIS.

---

## Important Methodological Caveats for Writing & Q&A

1. **Nearby Empirical Check vs. Co-location (Fig 4)**: Troy Hill Outdoor is `1.72 km` from Lawrenceville—this is a *nearby empirical comparison*, not a formal physical co-location study. Note this explicitly in **Limitations** and recommend short-term co-location at Lawrenceville before deploying new city-purchased units.
2. **86 vs. 85 PurpleAir Sensors**: `86` outdoor sensors (`location_type = 0`) were ingested; `85` passed dual-channel QA/QC. All spatial distance calculations (Figs 1, 2, 5) use the **85 QA-passed PurpleAir sensors + 8 EPA stations**.
3. **Two "Top 10" Lists (Fig 1 vs. Composite Priority)**: The 10 neighborhoods listed in **Fig 1** & **Fig 2** are strictly those **beyond `2 km`** from any valid sensor. The overall **Composite Priority Top 10** (in `chart_metrics_summary.md`) also includes high-vulnerability, school-dense neighborhoods `<2 km` such as **Brookline (#2)**, **Hays (#3)**, **Carrick (#4)**, and **Squirrel Hill South (#9)**.
4. **EPA Correction Formula (Barkjohn et al., 2021)**:
   $$\text{PM}_{2.5,\text{EPA}} = \max\left(0,\; 0.524 \times \text{PA}_{\text{cf1}} - 0.0862 \times \text{RH} + 5.75\right)$$
