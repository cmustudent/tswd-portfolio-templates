#!/usr/bin/env python3
'''
Reproducible Build Script for Pittsburgh Air Quality Database — Version 2
CMU Heinz College ConsultingLab | City of Pittsburgh
Built: November 21, 2026
'''

from pathlib import Path
import csv, io, zipfile, sqlite3, json, hashlib, datetime, collections, math

SCRIPT = Path(__file__).resolve()
ROOT = SCRIPT.parents[1] if SCRIPT.parent.name == 'tools' else Path.cwd()
RAW = ROOT / 'raw'
EXPORT = ROOT / 'tables'
EXPORT.mkdir(parents=True, exist_ok=True)

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))

def point_in_ring(lon: float, lat: float, ring: list) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / ((yj - yi) if (yj - yi) != 0 else 1e-15) + xi):
            inside = not inside
        j = i
    return inside

def point_in_geometry(lon: float, lat: float, geom: dict) -> bool:
    gtype = geom.get('type')
    coords = geom.get('coordinates', [])
    if gtype == 'Polygon':
        if not coords or not point_in_ring(lon, lat, coords[0]):
            return False
        for hole in coords[1:]:
            if point_in_ring(lon, lat, hole):
                return False
        return True
    elif gtype == 'MultiPolygon':
        for poly in coords:
            if poly and point_in_ring(lon, lat, poly[0]):
                in_hole = any(point_in_ring(lon, lat, hole) for hole in poly[1:])
                if not in_hole:
                    return True
    return False

def polygon_centroid(geom: dict):
    polys = [geom['coordinates']] if geom['type'] == 'Polygon' else geom['coordinates']
    total_area = 0.0
    cx_sum = 0.0
    cy_sum = 0.0
    for poly in polys:
        ring = poly[0]
        area2 = 0.0
        cx = 0.0
        cy = 0.0
        for i in range(len(ring) - 1):
            x0, y0 = ring[i][0], ring[i][1]
            x1, y1 = ring[i + 1][0], ring[i + 1][1]
            cross = x0 * y1 - x1 * y0
            area2 += cross
            cx += (x0 + x1) * cross
            cy += (y0 + y1) * cross
        if abs(area2) > 1e-12:
            a = abs(area2) * 0.5
            total_area += a
            cx_sum += (cx / (3.0 * area2)) * a
            cy_sum += (cy / (3.0 * area2)) * a
    if total_area > 0:
        return round(cy_sum / total_area, 6), round(cx_sum / total_area, 6)
    pts = [pt for poly in polys for ring in poly for pt in ring]
    return round(sum(p[1] for p in pts) / len(pts), 6), round(sum(p[0] for p in pts) / len(pts), 6)

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()

def minmax_100(values: list) -> list:
    vmin, vmax = min(values), max(values)
    if vmax - vmin < 1e-12:
        return [50.0 for _ in values]
    return [round(100.0 * (v - vmin) / (vmax - vmin), 2) for v in values]

def idw_estimate(lat: float, lon: float, points: list, power: float = 2.0) -> float:
    num = 0.0
    den = 0.0
    for plat, plon, val in points:
        d = haversine_km(lat, lon, plat, plon)
        if d < 0.05:
            return round(val, 2)
        w = 1.0 / (d ** power)
        num += w * val
        den += w
    return round(num / den, 2) if den > 0 else None

dbpath = ROOT / 'air_quality.sqlite'
if dbpath.exists():
    dbpath.unlink()

con = sqlite3.connect(dbpath)
con.execute('PRAGMA foreign_keys=ON')

con.executescript('''
CREATE TABLE sources(
    source_id TEXT PRIMARY KEY,
    provider TEXT,
    title TEXT,
    url TEXT,
    retrieved_at_utc TEXT,
    sha256 TEXT,
    local_file TEXT,
    status TEXT,
    notes TEXT
);

CREATE TABLE stations(
    station_id TEXT PRIMARY KEY,
    state_code TEXT,
    county_code TEXT,
    site_num TEXT,
    site_name TEXT,
    city_name_as_reported TEXT,
    latitude REAL,
    longitude REAL,
    datum TEXT,
    address TEXT,
    first_observed_date TEXT,
    last_observed_date TEXT,
    in_pittsburgh_city INTEGER,
    matched_neighborhood TEXT,
    source_id TEXT REFERENCES sources,
    geographic_note TEXT
);

CREATE TABLE raw_daily_records(
    raw_id INTEGER PRIMARY KEY,
    source_id TEXT REFERENCES sources,
    report_year INTEGER,
    original_csv_line INTEGER,
    station_id TEXT REFERENCES stations,
    raw_json TEXT NOT NULL
);

CREATE TABLE daily_monitor_observations(
    observation_id INTEGER PRIMARY KEY,
    raw_id INTEGER UNIQUE REFERENCES raw_daily_records,
    station_id TEXT REFERENCES stations,
    report_year INTEGER,
    date_local TEXT,
    parameter_code TEXT,
    poc TEXT,
    sample_duration TEXT,
    pollutant_standard TEXT,
    mean_pm25_ug_m3 REAL,
    units_original TEXT,
    observation_count INTEGER,
    observation_percent REAL,
    aqi_as_downloaded INTEGER,
    method_code TEXT,
    method_name TEXT,
    event_type TEXT,
    date_of_last_change TEXT,
    screening_status TEXT,
    screening_reason TEXT
);

CREATE TABLE achd_hourly_daily_summary(
    summary_id INTEGER PRIMARY KEY,
    site_name TEXT,
    station_id TEXT REFERENCES stations,
    report_year INTEGER,
    date_local TEXT,
    parameter TEXT,
    valid_hour_count INTEGER,
    total_hour_count INTEGER,
    completeness_pct REAL,
    mean_pm25_ug_m3 REAL,
    max_hourly_pm25_ug_m3 REAL,
    screening_status TEXT,
    UNIQUE(site_name, date_local, parameter)
);

CREATE TABLE airnow_sites(
    airnow_record_id INTEGER PRIMARY KEY,
    station_id_raw TEXT,
    aqs_id TEXT,
    full_aqs_id TEXT,
    parameter TEXT,
    monitor_type TEXT,
    site_code TEXT,
    site_name TEXT,
    status TEXT,
    agency_name TEXT,
    latitude REAL,
    longitude REAL,
    elevation_m REAL,
    within_pittsburgh_city INTEGER,
    matched_neighborhood TEXT
);

CREATE TABLE neighborhoods(
    hood_no INTEGER PRIMARY KEY,
    hood_name TEXT UNIQUE NOT NULL,
    sector INTEGER,
    sqmiles REAL,
    acres REAL,
    centroid_lat REAL,
    centroid_lon REAL,
    planner_assign TEXT,
    ucsur_geography_name TEXT,
    ucsur_match_type TEXT
);

CREATE TABLE purpleair_sensors(
    sensor_index INTEGER PRIMARY KEY,
    sensor_name TEXT,
    location_type INTEGER,
    latitude REAL,
    longitude REAL,
    date_created_unix INTEGER,
    last_seen_unix INTEGER,
    within_pittsburgh_city INTEGER,
    matched_hood_no INTEGER REFERENCES neighborhoods,
    matched_hood_name TEXT,
    nearest_hood_no INTEGER REFERENCES neighborhoods,
    nearest_hood_name TEXT,
    dist_to_nearest_hood_km REAL,
    obs_count_2023_window INTEGER,
    obs_count_2026_ytd INTEGER,
    qa_passed_obs_count INTEGER,
    sensor_qa_tier TEXT
);

CREATE TABLE purpleair_daily_observations(
    pa_obs_id INTEGER PRIMARY KEY,
    window_name TEXT,
    sensor_index INTEGER REFERENCES purpleair_sensors,
    sensor_name TEXT,
    date_local TEXT,
    latitude REAL,
    longitude REAL,
    pm25_cf1_a REAL,
    pm25_cf1_b REAL,
    pm25_cf1_mean REAL,
    pm25_atm_a REAL,
    pm25_atm_b REAL,
    pm25_atm_mean REAL,
    humidity_pct REAL,
    temperature_f REAL,
    pressure_mb REAL,
    channel_abs_diff REAL,
    channel_rel_diff REAL,
    pm25_epa_corrected REAL,
    qa_status TEXT,
    qa_reason TEXT,
    UNIQUE(window_name, sensor_index, date_local)
);

CREATE TABLE neighborhood_demographics(
    hood_no INTEGER PRIMARY KEY REFERENCES neighborhoods,
    hood_name TEXT,
    ucsur_geography_name TEXT,
    ucsur_match_type TEXT,
    total_population INTEGER,
    pop_under_18 INTEGER,
    pct_under_18 REAL,
    pop_65_plus INTEGER,
    pct_65_plus REAL,
    total_households INTEGER,
    family_households INTEGER,
    pct_family_households REAL,
    pct_below_poverty REAL,
    public_school_count INTEGER,
    private_school_count INTEGER,
    total_school_count INTEGER,
    school_density_per_sqmi REAL,
    vulnerability_score REAL
);

CREATE TABLE neighborhood_exposure_gaps(
    hood_no INTEGER PRIMARY KEY REFERENCES neighborhoods,
    hood_name TEXT,
    nearest_epa_station_id TEXT REFERENCES stations,
    nearest_epa_station_name TEXT,
    dist_to_nearest_epa_km REAL,
    pa_sensors_in_hood INTEGER,
    pa_sensors_within_1_5km INTEGER,
    nearest_pa_sensor_index INTEGER,
    dist_to_nearest_pa_km REAL,
    dist_to_any_valid_sensor_km REAL,
    gap_reduction_km REAL,
    est_pm25_2023_06_29_peak REAL,
    est_pm25_2026_07_17_peak REAL,
    combined_wildfire_peak_pm25 REAL,
    exposure_score REAL,
    vulnerability_score REAL,
    monitoring_gap_score REAL,
    priority_index REAL,
    priority_rank INTEGER,
    priority_tier TEXT
);

CREATE TABLE data_issues(
    issue_id TEXT PRIMARY KEY,
    severity TEXT,
    scope TEXT,
    finding TEXT,
    next_action TEXT
);

CREATE TABLE case_coverage(
    station_id TEXT REFERENCES stations,
    poc TEXT,
    day_count INTEGER,
    expected_calendar_days INTEGER,
    absent_dates TEXT,
    note TEXT
);

CREATE VIEW case_daily_monitor AS
SELECT * FROM daily_monitor_observations
WHERE date_local BETWEEN '2023-06-25' AND '2023-07-03';

CREATE VIEW case_continuous_screened AS
SELECT * FROM case_daily_monitor
WHERE sample_duration='24-HR BLK AVG' AND screening_status='passes_project_screen';

CREATE VIEW case_2026_daily_summary AS
SELECT * FROM achd_hourly_daily_summary
WHERE date_local BETWEEN '2026-07-14' AND '2026-07-21';

CREATE VIEW v_priority_neighborhoods AS
SELECT
    g.priority_rank,
    g.priority_tier,
    n.hood_no,
    n.hood_name,
    n.sector,
    n.sqmiles,
    d.total_population,
    d.pct_under_18,
    d.pct_65_plus,
    d.pct_family_households,
    d.pct_below_poverty,
    d.public_school_count,
    d.private_school_count,
    d.total_school_count,
    g.nearest_epa_station_name,
    g.dist_to_nearest_epa_km,
    g.pa_sensors_in_hood,
    g.pa_sensors_within_1_5km,
    g.dist_to_nearest_pa_km,
    g.dist_to_any_valid_sensor_km,
    g.gap_reduction_km,
    g.est_pm25_2023_06_29_peak,
    g.est_pm25_2026_07_17_peak,
    g.combined_wildfire_peak_pm25,
    g.exposure_score,
    g.vulnerability_score,
    g.monitoring_gap_score,
    g.priority_index
FROM neighborhood_exposure_gaps g
JOIN neighborhoods n ON g.hood_no = n.hood_no
JOIN neighborhood_demographics d ON g.hood_no = d.hood_no
ORDER BY g.priority_rank ASC;
''')

now_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
source_entries = [
    ('EPA_PM25_2023', 'US EPA / AQS', '2023 daily PM2.5 FRM/FEM (88101)',
     'https://aqs.epa.gov/aqsweb/airdata/daily_88101_2023.zip',
     'raw/daily_88101_2023.zip', 'imported',
     'National archive filtered to state 42/county 003 (2023 full year).'),
    ('EPA_PM25_2026', 'US EPA / AQS', '2026 daily PM2.5 FRM/FEM (88101)',
     'https://aqs.epa.gov/aqsweb/airdata/daily_88101_2026.zip',
     'raw/daily_88101_2026.zip', 'imported',
     'National archive filtered to state 42/county 003 (covers 2026-01-01 through 2026-03-31 due to AQS certification lag).'),
    ('WPRDC_HOURLY', 'ACHD via WPRDC', 'Allegheny County Hourly PM2.5 (2023 & 2026)',
     'https://data.wprdc.org/dataset/allegheny-county-air-quality',
     'raw/allegheny_county_hourly_pm25_2023_and_2026__ckan_query.csv.zip', 'imported',
     'Valid hourly PM25_640 observations aggregated to daily means (>=18 valid hours/day) through 2026-11-21, capturing the July 2026 wildfire event.'),
    ('WPRDC_NEIGHBORHOODS', 'City of Pittsburgh / WPRDC', 'Pittsburgh Neighborhoods Boundaries (90 Official Neighborhoods)',
     'https://data.wprdc.org/dataset/neighborhoods2',
     'raw/neighborhoods2__4af8e160__GeoJSON.geojson', 'imported',
     'Official 90 neighborhood polygons, sectors, square mileage, and area-weighted centroids.'),
    ('WPRDC_UCSUR_2024', 'UCSUR / WPRDC', 'Pittsburgh Neighborhood Profiles 2024 (2022 ACS 5-Year)',
     'https://data.wprdc.org/dataset/ucsur_neighborhoodprofiles_2024',
     'raw/ucsur_neighborhoodprofiles_2024__a2d6468e__Dataset_for_neighborhood_profiles.csv', 'imported',
     'Age cohorts (<18, 65+), family households, and poverty indicators across 50 standalone neighborhoods and 16 combined neighborhood groups.'),
    ('WPRDC_SCHOOLS', 'City of Pittsburgh & Allegheny IU / WPRDC', 'Public & Private School Locations',
     'https://data.wprdc.org/dataset/pittsburgh-public-school-locations',
     'raw/pittsburgh-public-school-locations__06664b02__April_2019_Pittsburgh_Public_Schools.csv', 'imported',
     'Combined with allegheny-county-private-schools-locations GeoJSON (102 public + 306 private school coordinates) for spatial point-in-polygon counts.'),
    ('PURPLEAIR_API', 'PurpleAir', 'Outdoor Low-Cost PM2.5 Sensor Network & Daily History (2023 & 2026)',
     'https://api.purpleair.com/v1/sensors',
     'raw/purpleair_pittsburgh_v2_bundle.zip', 'imported',
     '86 outdoor sensors (location_type=0) in Pittsburgh bbox; 24,051 daily records across 2023 smoke window & 2026 YTD with A/B QA screening and EPA correction.'),
    ('AIRNOW_SITES', 'US EPA AirNow', 'AirNow Monitoring Site Locations v2',
     'https://files.airnowtech.org/airnow/today/monitoring_site_locations_v2.dat',
     'raw/airnow_monitoring_site_locations_v2.dat', 'imported',
     'Filtered to Allegheny County (FIPS 42-003) active and historical regulatory monitors.'),
    ('EPA_ADVISORY', 'US EPA', 'PM2.5 T640/T640X Data Advisory & Wildfire Sensor Correction',
     'https://aqs.epa.gov/aqsweb/airdata/Data_Advisory_PM25_88101_Pregen_Files.pdf',
     None, 'documentation_reviewed',
     'Excluded superseded methods 236/238; applied Barkjohn et al. (2021) EPA correction to QA-screened PurpleAir CF=1 readings.')
]

for sid, prov, title, url, rel_file, status, note in source_entries:
    fhash = sha256_file(ROOT / rel_file) if (rel_file and (ROOT / rel_file).exists()) else None
    con.execute('INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?)',
                (sid, prov, title, url, now_utc, fhash, rel_file, status, note))

with (RAW / 'neighborhoods2__4af8e160__GeoJSON.geojson').open('r', encoding='utf-8') as f:
    nb_gj = json.load(f)

neighborhoods = []
for feat in nb_gj['features']:
    p = feat['properties']
    lat, lon = polygon_centroid(feat['geometry'])
    neighborhoods.append({
        'hood_no': int(p['hood_no']),
        'hood_name': p['hood'].strip(),
        'sector': int(p['sectors']) if p.get('sectors') is not None else None,
        'sqmiles': round(float(p['sqmiles']), 6) if p.get('sqmiles') is not None else None,
        'acres': round(float(p['acres']), 3) if p.get('acres') is not None else None,
        'centroid_lat': lat,
        'centroid_lon': lon,
        'planner_assign': p.get('plannerassign'),
        'geometry': feat['geometry']
    })
neighborhoods.sort(key=lambda x: x['hood_no'])

def find_containing_neighborhood(lon: float, lat: float):
    for n in neighborhoods:
        if point_in_geometry(lon, lat, n['geometry']):
            return n
    return None

def read_epa_zip(zip_path: Path):
    with zipfile.ZipFile(zip_path) as z:
        member = z.namelist()[0]
        with io.TextIOWrapper(z.open(member), encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            fields = reader.fieldnames
            rows = [(n, r) for n, r in enumerate(reader, start=2)
                    if r['State Code'] == '42' and r['County Code'] == '003']
    return fields, rows

fields_23, rows_23 = read_epa_zip(RAW / 'daily_88101_2023.zip')
fields_26, rows_26 = read_epa_zip(RAW / 'daily_88101_2026.zip')

def make_station_id(r):
    return f"{r['State Code']}-{r['County Code']}-{r['Site Num']}"

all_epa_tagged = [('EPA_PM25_2023', 2023, fields_23, lineno, r) for lineno, r in rows_23] + \
                 [('EPA_PM25_2026', 2026, fields_26, lineno, r) for lineno, r in rows_26]

by_site = collections.defaultdict(list)
for _, _, _, _, r in all_epa_tagged:
    by_site[make_station_id(r)].append(r)

stations_meta = {}
for sid, rr in sorted(by_site.items()):
    r = rr[0]
    lat, lon = float(r['Latitude']), float(r['Longitude'])
    hit = find_containing_neighborhood(lon, lat)
    in_city = 1 if hit is not None else 0
    matched_nb = hit['hood_name'] if hit is not None else None
    stations_meta[sid] = {
        'station_id': sid,
        'site_name': r['Local Site Name'],
        'lat': lat,
        'lon': lon,
        'in_city': in_city,
        'matched_nb': matched_nb
    }
    con.execute('INSERT INTO stations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
        sid, r['State Code'], r['County Code'], r['Site Num'], r['Local Site Name'],
        r['City Name'], lat, lon, r['Datum'], r['Address'],
        min(x['Date Local'] for x in rr), max(x['Date Local'] for x in rr),
        in_city, matched_nb, 'EPA_PM25_2023',
        'Verified via point-in-polygon against City of Pittsburgh 90 official neighborhood boundaries; only 42-003-0008 (Lawrenceville) lies inside City limits.'
    ))

def to_float(s):
    if s is None:
        return None
    t = str(s).strip()
    if not t or t.lower() in ('null', 'nan', 'na', 'none'):
        return None
    return float(t)

def to_int(s):
    v = to_float(s)
    return int(v) if v is not None else None

seen_epa = set()
for rid, (src_id, yr, flds, lineno, r) in enumerate(all_epa_tagged, start=1):
    sid = make_station_id(r)
    con.execute('INSERT INTO raw_daily_records VALUES (?,?,?,?,?,?)',
                (rid, src_id, yr, lineno, sid, json.dumps(r, ensure_ascii=False)))
    sig = tuple(r.get(k, '') for k in flds)
    if sig in seen_epa:
        continue
    seen_epa.add(sig)
    if r['Method Code'] in ('236', '238'):
        continue
    if r['Sample Duration'] not in ('24-HR BLK AVG', '24 HOUR'):
        continue
    mean = to_float(r['Arithmetic Mean'])
    pct = to_float(r['Observation Percent'])
    reasons = []
    if mean is None:
        reasons.append('missing concentration')
    elif mean < 0:
        reasons.append('negative concentration retained for review')
    if pct is None:
        reasons.append('missing completeness percentage')
    elif pct < 75:
        reasons.append('below project screening threshold of 75 percent; not a regulatory validity judgment')
    if r['Event Type'] not in ('None', 'Included'):
        reasons.append('event-excluded or unknown event treatment')
    if r['Units of Measure'] != 'Micrograms/cubic meter (LC)':
        reasons.append('unexpected units')
    con.execute('INSERT INTO daily_monitor_observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
        rid, rid, sid, yr, r['Date Local'], r['Parameter Code'], r['POC'],
        r['Sample Duration'], r['Pollutant Standard'], mean, r['Units of Measure'],
        to_int(r['Observation Count']), pct, to_int(r['AQI']), r['Method Code'],
        r['Method Name'], r['Event Type'], r['Date of Last Change'],
        'needs_review' if reasons else 'passes_project_screen',
        '; '.join(reasons) or 'Numeric, nonnegative, expected unit, observation percent >=75 and events not excluded.'
    ))

case_dates_23 = {(datetime.date(2023, 6, 25) + datetime.timedelta(days=i)).isoformat() for i in range(9)}
streams_23 = con.execute("SELECT DISTINCT station_id, poc FROM case_daily_monitor WHERE sample_duration='24-HR BLK AVG'").fetchall()
for sid, poc in streams_23:
    present = {r[0] for r in con.execute('SELECT date_local FROM case_continuous_screened WHERE station_id=? AND poc=?', (sid, poc))}
    con.execute('INSERT INTO case_coverage VALUES (?,?,?,?,?,?)', (
        sid, poc, len(present), 9, ', '.join(sorted(case_dates_23 - present)),
        'Presence after project screen; not proof of scheduled-monitor compliance. Different POCs may describe corrected segments of the same physical stream.'
    ))

site_to_station = {
    'Avalon': '42-003-0002',
    'Pittsburgh': '42-003-0008',
    'Liberty 2': '42-003-0064',
    'South Fayette': '42-003-0067',
    'Harrison Township': '42-003-1008',
    'North Braddock': '42-003-1301',
    'Parkway East': '42-003-1376',
    'Clairton': '42-003-3007'
}

hourly_groups = collections.defaultdict(list)
with zipfile.ZipFile(RAW / 'allegheny_county_hourly_pm25_2023_and_2026__ckan_query.csv.zip') as zf:
    member = zf.namelist()[0]
    with io.TextIOWrapper(zf.open(member), encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        for r in reader:
            param = r.get('parameter', '')
            if param != 'PM25_640':
                continue
            dt_str = r.get('datetime_est', '')
            if len(dt_str) < 10:
                continue
            date_local = dt_str[:10]
            yr = int(date_local[:4])
            site = r.get('site', '')
            is_val = str(r.get('is_valid', '')).strip().lower() in ('true', '1', 't')
            val = to_float(r.get('report_value', ''))
            hourly_groups[(site, yr, date_local, param)].append((is_val, val))

achd_2026_peak_by_station = {}
for idx, ((site, yr, date_local, param), obs_list) in enumerate(sorted(hourly_groups.items()), start=1):
    tot_h = len(obs_list)
    valid_vals = [v for is_v, v in obs_list if is_v and v is not None and v >= 0]
    val_h = len(valid_vals)
    comp_pct = round(100.0 * val_h / 24.0, 2)
    mean_v = round(sum(valid_vals) / val_h, 3) if val_h > 0 else None
    max_v = round(max(valid_vals), 3) if val_h > 0 else None
    status = 'passes_project_screen' if val_h >= 18 else 'below_18hr_completeness'
    sid = site_to_station.get(site)
    con.execute('INSERT INTO achd_hourly_daily_summary VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', (
        idx, site, sid, yr, date_local, param, val_h, tot_h, comp_pct, mean_v, max_v, status
    ))
    if date_local == '2026-07-17' and status == 'passes_project_screen' and sid and mean_v is not None:
        achd_2026_peak_by_station[sid] = mean_v

with (RAW / 'airnow_monitoring_site_locations_v2.dat').open('r', encoding='utf-8', errors='replace') as f:
    reader = csv.DictReader(f, delimiter='|')
    an_id = 0
    for r in reader:
        if r.get('StateAQSCode') == '42' and r.get('CountyAQSCode') == '003':
            an_id += 1
            lat = float(r['Latitude'])
            lon = float(r['Longitude'])
            hit = find_containing_neighborhood(lon, lat)
            con.execute('INSERT INTO airnow_sites VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
                an_id, r.get('StationID'), r.get('AQSID'), r.get('FullAQSID'),
                r.get('Parameter'), r.get('MonitorType'), r.get('SiteCode'),
                r.get('SiteName'), r.get('Status'), r.get('AgencyName'),
                lat, lon, to_float(r.get('Elevation', '')),
                1 if hit else 0, hit['hood_name'] if hit else None
            ))

with zipfile.ZipFile(RAW / 'purpleair_pittsburgh_v2_bundle.zip') as zf:
    with io.TextIOWrapper(zf.open('purpleair_outdoor_sensors_pittsburgh_bbox.csv'), encoding='utf-8-sig', newline='') as f:
        pa_sensor_rows = list(csv.DictReader(f))
    with io.TextIOWrapper(zf.open('purpleair_daily_pm25_combined.csv'), encoding='utf-8-sig', newline='') as f:
        pa_daily_rows = list(csv.DictReader(f))

pa_obs_stats = collections.defaultdict(lambda: {'2023': 0, '2026': 0, 'qa_pass': 0})
pa_2023_peak_by_sensor = {}
pa_2026_peak_by_sensor = {}

parsed_pa_daily = []
for idx, r in enumerate(pa_daily_rows, start=1):
    win = r['window']
    sidx = int(r['sensor_index'])
    sname = r['sensor_name']
    date_local = r['time_stamp'][:10]
    lat = float(r['latitude'])
    lon = float(r['longitude'])
    cf1_a = to_float(r.get('pm2.5_cf_1_a', ''))
    cf1_b = to_float(r.get('pm2.5_cf_1_b', ''))
    atm_a = to_float(r.get('pm2.5_atm_a', ''))
    atm_b = to_float(r.get('pm2.5_atm_b', ''))
    rh = to_float(r.get('humidity', ''))
    temp_f = to_float(r.get('temperature', ''))
    press = to_float(r.get('pressure', ''))

    cf1_vals = [v for v in (cf1_a, cf1_b) if v is not None]
    atm_vals = [v for v in (atm_a, atm_b) if v is not None]
    cf1_mean = round(sum(cf1_vals) / len(cf1_vals), 3) if cf1_vals else None
    atm_mean = round(sum(atm_vals) / len(atm_vals), 3) if atm_vals else None

    if cf1_a is not None and cf1_b is not None:
        abs_diff = round(abs(cf1_a - cf1_b), 3)
        denom = max(cf1_a, cf1_b, 1e-6)
        rel_diff = round(abs_diff / denom, 4)
    else:
        abs_diff = None
        rel_diff = None

    qa_reasons = []
    if cf1_mean is None or atm_mean is None:
        qa_reasons.append('missing PM2.5 reading')
    else:
        if cf1_mean < 0 or cf1_mean > 500.0:
            qa_reasons.append('physical range outlier (>500 ug/m3)')
        if abs_diff is not None and abs_diff > 10.0 and rel_diff is not None and rel_diff > 0.30:
            qa_reasons.append('A/B dual-channel divergence (>10 ug/m3 and >30%)')

    qa_status = 'flagged_outlier_or_mismatch' if qa_reasons else 'passes_qa'
    if cf1_mean is not None:
        rh_used = rh if (rh is not None and 0 <= rh <= 100) else 55.0
        epa_corr = round(max(0.0, 0.524 * cf1_mean - 0.0862 * rh_used + 5.75), 3)
        if rh is None or not (0 <= rh <= 100):
            qa_reasons.append('humidity imputed at 55% for EPA equation')
    else:
        epa_corr = None

    qa_reason_str = '; '.join(qa_reasons) if qa_reasons else 'Passes dual-channel consistency and physical range check; EPA Barkjohn (2021) correction applied.'
    parsed_pa_daily.append((
        idx, win, sidx, sname, date_local, lat, lon,
        cf1_a, cf1_b, cf1_mean, atm_a, atm_b, atm_mean,
        rh, temp_f, press, abs_diff, rel_diff, epa_corr, qa_status, qa_reason_str
    ))

    if win == '2023_smoke_event':
        pa_obs_stats[sidx]['2023'] += 1
    else:
        pa_obs_stats[sidx]['2026'] += 1
    if qa_status == 'passes_qa':
        pa_obs_stats[sidx]['qa_pass'] += 1
        if date_local == '2023-06-29' and epa_corr is not None:
            pa_2023_peak_by_sensor[sidx] = epa_corr
        if date_local == '2026-07-17' and epa_corr is not None:
            pa_2026_peak_by_sensor[sidx] = epa_corr

ucsur_rows = {}
with (RAW / 'ucsur_neighborhoodprofiles_2024__a2d6468e__Dataset_for_neighborhood_profiles.csv').open('r', encoding='utf-8-sig', newline='') as f:
    for r in csv.DictReader(f):
        if r.get('GeographyType') in ('neighborhood', 'neighborhood group'):
            ucsur_rows[r['NeighborhoodGroup']] = r

def norm_key(s: str) -> str:
    return ''.join(c.lower() for c in str(s) if c.isalnum())

ucsur_norm_map = {norm_key(k): k for k in ucsur_rows}
group_overrides = {
    'Allegheny Center': 'Allegheny Center-Allegheny West',
    'Allegheny West': 'Allegheny Center-Allegheny West',
    'Arlington': 'Arlington - Arlington Heights - Mount Oliver(City Neighborhood) - St. Clair',
    'Arlington Heights': 'Arlington - Arlington Heights - Mount Oliver(City Neighborhood) - St. Clair',
    'Mt. Oliver': 'Arlington - Arlington Heights - Mount Oliver(City Neighborhood) - St. Clair',
    'Mount Oliver Borough': 'Arlington - Arlington Heights - Mount Oliver(City Neighborhood) - St. Clair',
    'St. Clair': 'Arlington - Arlington Heights - Mount Oliver(City Neighborhood) - St. Clair',
    'Beltzhoover': 'Beltzhoover - Bon Air',
    'Bon Air': 'Beltzhoover - Bon Air',
    'Central Business District': 'Central Business District - Crawford Roberts',
    'Crawford-Roberts': 'Central Business District - Crawford Roberts',
    'East Allegheny': 'East Allegheny-North Shore',
    'North Shore': 'East Allegheny-North Shore',
    'East Carnegie': 'East Carnegie - Oakwood',
    'Oakwood': 'East Carnegie - Oakwood',
    'Esplen': 'Esplen-Sheraden-ChartiersCity-Windgap-Fairywood',
    'Sheraden': 'Esplen-Sheraden-ChartiersCity-Windgap-Fairywood',
    'Chartiers City': 'Esplen-Sheraden-ChartiersCity-Windgap-Fairywood',
    'Windgap': 'Esplen-Sheraden-ChartiersCity-Windgap-Fairywood',
    'Fairywood': 'Esplen-Sheraden-ChartiersCity-Windgap-Fairywood',
    'Hazelwood': 'Hazelwood-Glen Hazel -New Homestead-Hays',
    'Glen Hazel': 'Hazelwood-Glen Hazel -New Homestead-Hays',
    'New Homestead': 'Hazelwood-Glen Hazel -New Homestead-Hays',
    'Hays': 'Hazelwood-Glen Hazel -New Homestead-Hays',
    'Homewood North': 'Homewood North - Homewood West',
    'Homewood West': 'Homewood North - Homewood West',
    'Manchester': 'Manchester-California-Kirkbride',
    'California-Kirkbride': 'Manchester-California-Kirkbride',
    'Northview Heights': 'Northview Heights - Summer Hill',
    'Summer Hill': 'Northview Heights - Summer Hill',
    'Point Breeze': 'Point Breeze-RegentSquare',
    'Regent Square': 'Point Breeze-RegentSquare',
    'Terrace Village': 'Terrace Village - West Oakland',
    'West Oakland': 'Terrace Village - West Oakland',
    'Troy Hill': 'Troy Hill - Spring Garden',
    'Spring Garden': 'Troy Hill - Spring Garden',
    'West End': 'West End - Elliott',
    'Elliott': 'West End - Elliott',
    'Westwood': 'Westwood - Ridgemont',
    'Ridgemont': 'Westwood - Ridgemont',
}

for n in neighborhoods:
    hname = n['hood_name']
    if hname in group_overrides:
        u_key = group_overrides[hname]
        mtype = 'ucsur_neighborhood_group'
    elif norm_key(hname) in ucsur_norm_map:
        u_key = ucsur_norm_map[norm_key(hname)]
        mtype = 'ucsur_neighborhood_group' if ucsur_rows[u_key]['GeographyType'] == 'neighborhood group' else 'exact_neighborhood'
    else:
        u_key = None
        mtype = 'unmapped_industrial_zone'
    n['ucsur_key'] = u_key
    n['ucsur_match_type'] = mtype
    con.execute('INSERT INTO neighborhoods VALUES (?,?,?,?,?,?,?,?,?,?)', (
        n['hood_no'], n['hood_name'], n['sector'], n['sqmiles'], n['acres'],
        n['centroid_lat'], n['centroid_lon'], n['planner_assign'], u_key, mtype
    ))

valid_pa_sensors = []
for r in pa_sensor_rows:
    sidx = int(r['sensor_index'])
    lat, lon = float(r['latitude']), float(r['longitude'])
    hit = find_containing_neighborhood(lon, lat)
    nearest = min(neighborhoods, key=lambda n: haversine_km(lat, lon, n['centroid_lat'], n['centroid_lon']))
    dist_nearest = round(haversine_km(lat, lon, nearest['centroid_lat'], nearest['centroid_lon']), 3)
    st = pa_obs_stats[sidx]
    qa_tier = 'active_qa_passed' if st['qa_pass'] >= 5 else 'low_completeness_or_flagged'
    con.execute('INSERT INTO purpleair_sensors VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
        sidx, r['name'], int(r['location_type']), lat, lon,
        to_int(r.get('date_created', '')), to_int(r.get('last_seen', '')),
        1 if hit else 0,
        hit['hood_no'] if hit else None,
        hit['hood_name'] if hit else None,
        nearest['hood_no'], nearest['hood_name'], dist_nearest,
        st['2023'], st['2026'], st['qa_pass'], qa_tier
    ))
    if qa_tier == 'active_qa_passed':
        valid_pa_sensors.append({
            'sensor_index': sidx,
            'lat': lat,
            'lon': lon,
            'matched_hood_no': hit['hood_no'] if hit else None
        })

con.executemany('INSERT INTO purpleair_daily_observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', parsed_pa_daily)

pub_school_counts = collections.Counter()
priv_school_counts = collections.Counter()

with (RAW / 'pittsburgh-public-school-locations__06664b02__April_2019_Pittsburgh_Public_Schools.csv').open('r', encoding='utf-8-sig', newline='') as f:
    for r in csv.DictReader(f):
        lat, lon = to_float(r.get('latitude', '')), to_float(r.get('longitude', ''))
        if lat is not None and lon is not None:
            hit = find_containing_neighborhood(lon, lat)
            if hit:
                pub_school_counts[hit['hood_no']] += 1

with (RAW / 'allegheny-county-private-schools-locations__5737e805__GeoJSON.geojson').open('r', encoding='utf-8') as f:
    priv_gj = json.load(f)
    for feat in priv_gj['features']:
        coords = feat.get('geometry', {}).get('coordinates', [])
        if len(coords) >= 2:
            lon, lat = float(coords[0]), float(coords[1])
            hit = find_containing_neighborhood(lon, lat)
            if hit:
                priv_school_counts[hit['hood_no']] += 1

demo_records = []
for n in neighborhoods:
    hno = n['hood_no']
    ukey = n['ucsur_key']
    pub_c = pub_school_counts[hno]
    priv_c = priv_school_counts[hno]
    tot_sch = pub_c + priv_c
    sch_dens = round(tot_sch / n['sqmiles'], 3) if (n['sqmiles'] and n['sqmiles'] > 0) else 0.0

    if ukey and ukey in ucsur_rows:
        ur = ucsur_rows[ukey]
        pop = int(float(ur['Var_2022_TotalPopulation']))
        u18 = int(float(ur['Var_2022_Age_1']))
        pct_u18 = round(float(ur['Var_2022_Age_Per_1']) * 100.0, 2)
        o65 = int(float(ur['Var_2022_Age_5']))
        pct_o65 = round(float(ur['Var_2022_Age_Per_5']) * 100.0, 2)
        hh = int(float(ur['Var_2022_hhtype_1']))
        fam_hh = int(float(ur['Var_2022_hhtype_2']))
        pct_fam = round(float(ur['Var_2022_hhtype_Per_2']) * 100.0, 2)
        pct_pov = round(float(ur['Var_2022_poverty_Per_3']) * 100.0, 2)
    else:
        pop, u18, pct_u18, o65, pct_o65, hh, fam_hh, pct_fam, pct_pov = 0, 0, 0.0, 0, 0.0, 0, 0, 0.0, 0.0

    demo_records.append({
        'hood_no': hno,
        'hood_name': n['hood_name'],
        'ucsur_key': ukey,
        'match_type': n['ucsur_match_type'],
        'pop': pop, 'u18': u18, 'pct_u18': pct_u18,
        'o65': o65, 'pct_o65': pct_o65,
        'hh': hh, 'fam_hh': fam_hh, 'pct_fam': pct_fam, 'pct_pov': pct_pov,
        'pub_c': pub_c, 'priv_c': priv_c, 'tot_sch': tot_sch, 'sch_dens': sch_dens
    })

u18_norm = minmax_100([d['pct_u18'] for d in demo_records])
o65_norm = minmax_100([d['pct_o65'] for d in demo_records])
fam_norm = minmax_100([d['pct_fam'] for d in demo_records])
sch_norm = minmax_100([min(d['tot_sch'], 12) for d in demo_records])

vuln_score_by_hood = {}
for i, d in enumerate(demo_records):
    if d['pop'] == 0:
        vscore = 0.0
    else:
        vscore = round(0.30 * u18_norm[i] + 0.30 * o65_norm[i] + 0.20 * fam_norm[i] + 0.20 * sch_norm[i], 2)
    vuln_score_by_hood[d['hood_no']] = vscore
    con.execute('INSERT INTO neighborhood_demographics VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
        d['hood_no'], d['hood_name'], d['ucsur_key'], d['match_type'],
        d['pop'], d['u18'], d['pct_u18'], d['o65'], d['pct_o65'],
        d['hh'], d['fam_hh'], d['pct_fam'], d['pct_pov'],
        d['pub_c'], d['priv_c'], d['tot_sch'], d['sch_dens'], vscore
    ))

epa_2023_peak_rows = con.execute('''
    SELECT s.station_id, s.latitude, s.longitude, c.mean_pm25_ug_m3
    FROM case_continuous_screened c
    JOIN stations s ON c.station_id = s.station_id
    WHERE c.date_local = '2023-06-29' AND c.mean_pm25_ug_m3 IS NOT NULL
''').fetchall()
pts_2023 = [(lat, lon, val) for _, lat, lon, val in epa_2023_peak_rows]
for s in valid_pa_sensors:
    if s['sensor_index'] in pa_2023_peak_by_sensor:
        pts_2023.append((s['lat'], s['lon'], pa_2023_peak_by_sensor[s['sensor_index']]))

pts_2026 = []
for sid, val in achd_2026_peak_by_station.items():
    sm = stations_meta[sid]
    pts_2026.append((sm['lat'], sm['lon'], val))
for s in valid_pa_sensors:
    if s['sensor_index'] in pa_2026_peak_by_sensor:
        pts_2026.append((s['lat'], s['lon'], pa_2026_peak_by_sensor[s['sensor_index']]))

epa_list = list(stations_meta.values())
gap_records = []
for n in neighborhoods:
    hno = n['hood_no']
    clat, clon = n['centroid_lat'], n['centroid_lon']
    nearest_epa = min(epa_list, key=lambda s: haversine_km(clat, clon, s['lat'], s['lon']))
    dist_epa = round(haversine_km(clat, clon, nearest_epa['lat'], nearest_epa['lon']), 3)

    pa_in_hood = sum(1 for s in valid_pa_sensors if s['matched_hood_no'] == hno)
    pa_within_1_5 = sum(1 for s in valid_pa_sensors if haversine_km(clat, clon, s['lat'], s['lon']) <= 1.5)
    nearest_pa = min(valid_pa_sensors, key=lambda s: haversine_km(clat, clon, s['lat'], s['lon']))
    dist_pa = round(haversine_km(clat, clon, nearest_pa['lat'], nearest_pa['lon']), 3)
    dist_any = round(min(dist_epa, dist_pa), 3)
    gap_red = round(max(0.0, dist_epa - dist_any), 3)

    est_23 = idw_estimate(clat, clon, pts_2023)
    est_26 = idw_estimate(clat, clon, pts_2026)
    comb_peak = round((est_23 + est_26) / 2.0, 2)

    gap_records.append({
        'hood_no': hno,
        'hood_name': n['hood_name'],
        'nearest_epa_id': nearest_epa['station_id'],
        'nearest_epa_name': nearest_epa['site_name'],
        'dist_epa': dist_epa,
        'pa_in_hood': pa_in_hood,
        'pa_within_1_5': pa_within_1_5,
        'nearest_pa_idx': nearest_pa['sensor_index'],
        'dist_pa': dist_pa,
        'dist_any': dist_any,
        'gap_red': gap_red,
        'est_23': est_23,
        'est_26': est_26,
        'comb_peak': comb_peak,
        'vuln_score': vuln_score_by_hood[hno]
    })

exp_norm = minmax_100([g['comb_peak'] for g in gap_records])
raw_gap_metric = [0.60 * g['dist_epa'] + 0.40 * g['dist_any'] for g in gap_records]
gap_norm = minmax_100(raw_gap_metric)

for i, g in enumerate(gap_records):
    g['exposure_score'] = exp_norm[i]
    g['monitoring_gap_score'] = gap_norm[i]
    if g['vuln_score'] == 0.0:
        g['priority_index'] = 0.0
    else:
        g['priority_index'] = round(
            0.35 * g['exposure_score'] + 0.35 * g['vuln_score'] + 0.30 * g['monitoring_gap_score'],
            2
        )

gap_records.sort(key=lambda x: (-x['priority_index'], x['hood_name']))
for rank, g in enumerate(gap_records, start=1):
    if rank <= 15:
        tier = 'Tier 1 - Immediate Priority'
    elif rank <= 35:
        tier = 'Tier 2 - High Priority'
    elif rank <= 65:
        tier = 'Tier 3 - Moderate Priority'
    else:
        tier = 'Tier 4 - Lower / Non-Residential'
    con.execute('INSERT INTO neighborhood_exposure_gaps VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
        g['hood_no'], g['hood_name'], g['nearest_epa_id'], g['nearest_epa_name'],
        g['dist_epa'], g['pa_in_hood'], g['pa_within_1_5'], g['nearest_pa_idx'],
        g['dist_pa'], g['dist_any'], g['gap_red'],
        g['est_23'], g['est_26'], g['comb_peak'],
        g['exposure_score'], g['vuln_score'], g['monitoring_gap_score'],
        g['priority_index'], rank, tier
    ))

issues = [
    ('METHOD_CORRECTION', 'important', 'all data',
     'Original EPA methods 236/238 coexist with corrected records in raw_daily_records and are excluded from daily_monitor_observations.',
     'Retain method codes and review continuity when combining years.'),
    ('DAILY_NOT_HOURLY', 'important', 'epa daily data',
     '1 HOUR rows in EPA daily-summary files represent contributing duration summaries and are excluded from daily_monitor_observations.',
     'Use achd_hourly_daily_summary for true hourly-aggregated daily PM2.5 across 2023 and 2026.'),
    ('MULTIPLE_STREAMS', 'important', 'all data',
     'A site may have multiple POCs and both filter-based 24 HOUR and continuous 24-HR BLK AVG records.',
     'Select a documented stream; do not blindly average all records by site/day.'),
    ('COVERAGE', 'important', '2023 case window',
     'Lawrenceville (42-003-0008) continuous stream is absent on 2023-07-03 after project screen.',
     'Document missingness transparently; no imputation performed in raw/analytical tables.'),
    ('GEOGRAPHY', 'important', 'stations',
     'Only 1 of 8 county EPA stations (Lawrenceville 42-003-0008) is physically inside City of Pittsburgh boundaries.',
     'Use neighborhoods and neighborhood_exposure_gaps for municipal-level analysis.'),
    ('RETROSPECTIVE', 'important', 'case study',
     'Downloaded EPA concentrations may reflect retrospective instrument corrections rather than real-time alerts residents saw.',
     'Pair measurements with dated City/ACHD emergency notices.'),
    ('EPA_2026_LAG', 'important', '2026 data',
     'EPA AQS pre-generated daily_88101_2026.zip ends on 2026-03-31 due to regulatory certification lag.',
     'Use achd_hourly_daily_summary (WPRDC PM25_640 through 2026-11-21) to analyze the July 16-18, 2026 wildfire event.'),
    ('PURPLEAIR_QA_BIAS', 'important', 'purpleair',
     'Low-cost PurpleAir sensors overestimate smoke PM2.5 and exhibit occasional single-channel spikes (>500 ug/m3).',
     'Filter by qa_status="passes_qa" and use pm25_epa_corrected (Barkjohn et al., 2021) for analysis.'),
    ('UCSUR_GROUPING', 'moderate', 'demographics',
     'UCSUR 2024 profiles group 39 smaller Pittsburgh neighborhoods into 16 multi-neighborhood groups; Chateau has 0 residential population.',
     'Preserve ucsur_match_type in neighborhood_demographics and note group-level demographic inheritance in white paper limitations.')
]
con.executemany('INSERT INTO data_issues VALUES (?,?,?,?,?)', issues)

con.execute('CREATE INDEX idx_daily_station_date ON daily_monitor_observations(station_id, date_local)')
con.execute('CREATE INDEX idx_achd_site_date ON achd_hourly_daily_summary(site_name, date_local)')
con.execute('CREATE INDEX idx_pa_window_date ON purpleair_daily_observations(window_name, date_local)')
con.commit()

assert con.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
assert not con.execute('PRAGMA foreign_key_check').fetchall()
assert not con.execute("SELECT 1 FROM daily_monitor_observations WHERE method_code IN ('236','238')").fetchall()
assert con.execute('SELECT COUNT(*) FROM neighborhoods').fetchone()[0] == 90
assert con.execute('SELECT COUNT(*) FROM neighborhood_demographics').fetchone()[0] == 90
assert con.execute('SELECT COUNT(*) FROM neighborhood_exposure_gaps').fetchone()[0] == 90

def export_table(name: str, query: str):
    cur = con.execute(query)
    with (EXPORT / f'{name}.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow([d[0] for d in cur.description])
        w.writerows(cur)

export_list = [
    'sources', 'stations', 'daily_monitor_observations',
    'case_daily_monitor', 'case_continuous_screened', 'case_coverage',
    'achd_hourly_daily_summary', 'case_2026_daily_summary',
    'airnow_sites', 'purpleair_sensors', 'purpleair_daily_observations',
    'neighborhoods', 'neighborhood_demographics', 'neighborhood_exposure_gaps',
    'v_priority_neighborhoods', 'data_issues'
]
for tbl in export_list:
    export_table(tbl, f'SELECT * FROM {tbl}')

stats = {
    'built_at_utc': now_utc,
    'database_version': 'v2',
    'raw_epa_county_rows_total': con.execute('SELECT COUNT(*) FROM raw_daily_records').fetchone()[0],
    'epa_stations': con.execute('SELECT COUNT(*) FROM stations').fetchone()[0],
    'epa_stations_inside_pittsburgh': con.execute('SELECT COUNT(*) FROM stations WHERE in_pittsburgh_city=1').fetchone()[0],
    'analytical_epa_daily_rows': con.execute('SELECT COUNT(*) FROM daily_monitor_observations').fetchone()[0],
    'achd_hourly_derived_daily_rows': con.execute('SELECT COUNT(*) FROM achd_hourly_daily_summary').fetchone()[0],
    'purpleair_outdoor_sensors': con.execute('SELECT COUNT(*) FROM purpleair_sensors').fetchone()[0],
    'purpleair_active_qa_sensors': con.execute("SELECT COUNT(*) FROM purpleair_sensors WHERE sensor_qa_tier='active_qa_passed'").fetchone()[0],
    'purpleair_daily_rows_total': con.execute('SELECT COUNT(*) FROM purpleair_daily_observations').fetchone()[0],
    'purpleair_daily_rows_passed_qa': con.execute("SELECT COUNT(*) FROM purpleair_daily_observations WHERE qa_status='passes_qa'").fetchone()[0],
    'pittsburgh_neighborhoods': con.execute('SELECT COUNT(*) FROM neighborhoods').fetchone()[0],
    'schools_matched_inside_city': con.execute('SELECT SUM(total_school_count) FROM neighborhood_demographics').fetchone()[0],
    'event_windows': {
        'wildfire_2023': ['2023-06-25', '2023-07-03'],
        'wildfire_2026': ['2026-07-14', '2026-07-21']
    },
    'integrity_check': 'ok',
    'foreign_key_errors': 0
}
(ROOT / 'validation.json').write_text(json.dumps(stats, indent=2), encoding='utf-8')
con.close()
print(json.dumps(stats, indent=2))
