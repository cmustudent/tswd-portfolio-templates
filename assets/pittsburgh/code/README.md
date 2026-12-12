# Pittsburgh air quality capstone: public project materials

City of Pittsburgh / Carnegie Mellon University Heinz College ConsultingLab, October–December 2026.

Team: Shreyas Anand, Daffa Rabin, Nikhil Jindal, Qi Gao. This is a team engagement; the case study distinguishes Shreyas's contributions from shared work. The database v2 and five-figure package were shared by Qi Gao. Preserve team attribution when reusing them.

## What is included

- `tableau/`: the packaged interactive workbook, its four build/layout scripts, public EPA-derived CSV inputs and computed validation summary.
- `database/tools/`: original database v2 build script, including schema, screening rules, provenance and exports.
- `visualizations/`: original five-figure generator, original README and metrics summary. Some original chart wording ("sensor reach", "blind spot", "action threshold", "exposure", "validation") is stronger than the analysis supports. Read the case-study limitations: distance is a planning proxy, 2 km is a project choice, the comparison is not physical co-location, and PM mass alone does not establish cause.

## Rebuild the Tableau workbook

Python 3, standard library only. From `tableau/`, run in this order:

    python build_workbook.py
    python refine_workbook.py
    python finish_layout.py
    python package_final.py

Open `Pittsburgh_Air_Quality_Midterm.twbx` in Tableau Desktop or Tableau Reader. The packaged workbook uses relative `Data/` paths. The intermediate `.twb` may use the local build directory. The dashboard connects daily trend, station/day heatmap, baseline-to-episode comparison, and baseline-versus-peak scatter views; the workbook also contains an annual-context worksheet. Click a station bubble to filter the dashboard; click empty plot space to reset.

The v1 Tableau snapshot has 2,152 screened 2023 daily records across six stations. The June 25–July 3 episode has 53 of 54 station-days. The missing Lawrenceville July 3 cell stays blank. The baseline is June 16–24. This is a descriptive project selection, not a replacement for the complete official AQS record.

## Database v2 and the five later figures

The v2 script expects a `raw/` directory next to `tools/`; it does not automatically download all inputs. Source URLs and exact filenames are embedded in the script. Inputs include EPA AQS 88101 2023 and 2026 ZIPs, an ACHD hourly extract, a PurpleAir bundle, neighborhood GeoJSON, UCSUR demographics, public/private school inventories, and AirNow site metadata. Those original v2 raw archives and the SQLite database are NOT bundled here. In particular, the original PurpleAir API extract is required for exact reproduction and may require separately authorized access. No API keys are included. New downloads may differ from the November 2026 snapshot.

After restoring those inputs:

    python database/tools/build_air_quality_database_v2.py

The script writes SQLite, table CSVs and validation metadata. Check its ROOT convention: keep it inside `<data-root>/tools/`. To generate the five figures, install numpy, pandas and matplotlib in your own environment, then:

    python visualizations/generate_visuals.py --data-root <data-root> --output-dir <output-dir>

The v2 package's reported counts are 13 core tables, four views, 90 neighborhoods, 206 matched schools, eight EPA stations and 86 outdoor PurpleAir sensors (85 passing the project QA screen). Do not mix these with the earlier six-station Tableau dataset. The school inventory includes a 2019 public-school source and needs updating before operational use.

## Scope and reuse

Research and planning recommendations, not medical guidance or an operational alert service. No health outcome evaluation, formal network-wide calibration, deployed sensor pilot, or measured policy impact was completed. Source data remain subject to their providers' terms. No blanket license is asserted for third-party datasets or team material. Internal emails, private contact information, signed project documents, interview transcripts, and peer reviews are excluded.

OpenAI Codex assisted with portfolio writing, code packaging, layout and checks. Original analytical artifacts are preserved with their team provenance; the website is a retrospective presentation.
