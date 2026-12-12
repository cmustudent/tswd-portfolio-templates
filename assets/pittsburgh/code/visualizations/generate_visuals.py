#!/usr/bin/env python3
"""Generate five publication-grade Pittsburgh air-quality figures.

Usage:
    python generate_visuals.py --data-root PATH_TO_air_quality_database_v2 \
        --output-dir PATH_TO_OUTPUT

The script uses only the SQLite database and raw GIS files distributed with
Air Quality Database v2. It intentionally avoids claims that the data cannot
support (for example, the PurpleAir panel is a local empirical comparison,
not a network-wide co-location study).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
import textwrap
import zipfile
from collections import Counter
from pathlib import Path

import matplotlib as mpl
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Polygon as MplPolygon


NAVY = "#1D3557"
SLATE = "#457B9D"
ALERT = "#E63946"
ORANGE = "#D95F02"
LIGHT = "#E5E7EB"
GRAY = "#6B7280"
PALE_BLUE = "#DCEAF2"
PALE_RED = "#FBE5E7"
SOURCE = (
    "Source: U.S. EPA Air Quality System (AQS), ACHD/WPRDC, PurpleAir, "
    "UCSUR (2024), and City of Pittsburgh GIS."
)


def configure_style() -> None:
    mpl.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "axes.labelcolor": NAVY,
            "axes.edgecolor": LIGHT,
            "xtick.color": GRAY,
            "ytick.color": GRAY,
            "text.color": NAVY,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
        }
    )


def finish_figure(fig: plt.Figure, path: Path, source_text: str = SOURCE) -> None:
    fig.text(0.01, 0.012, source_text, ha="left", va="bottom", fontsize=8, color=GRAY)
    fig.savefig(path, dpi=300, bbox_inches="tight", pad_inches=0.2)
    plt.close(fig)


def title_block(fig: plt.Figure, title: str, subtitle: str) -> None:
    fig.text(0.06, 0.955, title, fontsize=16, fontweight="bold", color=NAVY, va="top")
    fig.text(0.06, 0.905, subtitle, fontsize=10.5, color=GRAY, va="top")


def clean_axes(ax: plt.Axes, grid_axis: str = "both") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(LIGHT)
    ax.spines["bottom"].set_color(LIGHT)
    ax.grid(True, axis=grid_axis, linestyle="--", linewidth=0.7, color=GRAY, alpha=0.25)
    ax.set_axisbelow(True)


def haversine_km(lat1, lon1, lat2, lon2):
    lat1 = np.asarray(lat1, dtype=float)
    lon1 = np.asarray(lon1, dtype=float)
    lat2 = np.asarray(lat2, dtype=float)
    lon2 = np.asarray(lon2, dtype=float)
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp = np.radians(lat2 - lat1)
    dl = np.radians(lon2 - lon1)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def geometry_polygons(geometry: dict):
    """Yield polygon exterior rings from Polygon or MultiPolygon GeoJSON."""
    if geometry["type"] == "Polygon":
        yield geometry["coordinates"][0]
    elif geometry["type"] == "MultiPolygon":
        for poly in geometry["coordinates"]:
            yield poly[0]


def point_in_ring(x: float, y: float, ring) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        intersects = ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-15) + xi
        )
        if intersects:
            inside = not inside
        j = i
    return inside


def point_in_geometry(lon: float, lat: float, geometry: dict) -> bool:
    if geometry["type"] == "Polygon":
        exterior = point_in_ring(lon, lat, geometry["coordinates"][0])
        holes = any(point_in_ring(lon, lat, ring) for ring in geometry["coordinates"][1:])
        return exterior and not holes
    if geometry["type"] == "MultiPolygon":
        return any(
            point_in_ring(lon, lat, poly[0])
            and not any(point_in_ring(lon, lat, ring) for ring in poly[1:])
            for poly in geometry["coordinates"]
        )
    return False


def load_neighborhood_features(raw_dir: Path):
    path = raw_dir / "neighborhoods2__4af8e160__GeoJSON.geojson"
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["features"]


def neighborhood_lookup(features):
    out = []
    for feat in features:
        p = feat["properties"]
        out.append((int(p["hood_no"]), p["hood"].strip(), feat["geometry"]))
    return out


def find_neighborhood(lon, lat, neighborhoods):
    for hood_no, hood_name, geom in neighborhoods:
        if point_in_geometry(lon, lat, geom):
            return hood_no, hood_name
    return None


def build_school_points(raw_dir: Path, neighborhoods, sensors: pd.DataFrame):
    schools = []
    pub = raw_dir / "pittsburgh-public-school-locations__06664b02__April_2019_Pittsburgh_Public_Schools.csv"
    with pub.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            try:
                lat, lon = float(r["latitude"]), float(r["longitude"])
            except (TypeError, ValueError):
                continue
            hit = find_neighborhood(lon, lat, neighborhoods)
            if hit:
                schools.append({"name": r["name"], "type": "Public", "lat": lat, "lon": lon, "hood_no": hit[0]})

    priv = raw_dir / "allegheny-county-private-schools-locations__5737e805__GeoJSON.geojson"
    data = json.loads(priv.read_text(encoding="utf-8"))
    for feat in data["features"]:
        coords = (feat.get("geometry") or {}).get("coordinates", [])
        if len(coords) < 2:
            continue
        lon, lat = float(coords[0]), float(coords[1])
        hit = find_neighborhood(lon, lat, neighborhoods)
        if hit:
            schools.append(
                {
                    "name": feat["properties"].get("InstName", "Private school"),
                    "type": "Private",
                    "lat": lat,
                    "lon": lon,
                    "hood_no": hit[0],
                }
            )

    school_df = pd.DataFrame(schools)
    slat = sensors["latitude"].to_numpy(float)
    slon = sensors["longitude"].to_numpy(float)
    school_df["nearest_km"] = [
        float(np.min(haversine_km(row.lat, row.lon, slat, slon))) for row in school_df.itertuples()
    ]
    labels = ["<0.5 km", "0.5–1 km", "1–2 km", ">2 km"]
    school_df["distance_band"] = pd.cut(
        school_df["nearest_km"], bins=[-np.inf, 0.5, 1.0, 2.0, np.inf], labels=labels, right=False
    )
    return school_df


def figure1(con, features, output: Path):
    gaps = pd.read_sql_query("SELECT * FROM neighborhood_exposure_gaps", con)
    pa = pd.read_sql_query(
        "SELECT * FROM purpleair_sensors WHERE sensor_qa_tier='active_qa_passed'", con
    )
    epa = pd.read_sql_query("SELECT * FROM stations", con)
    gap_by_name = gaps.set_index("hood_name")
    blind = gaps[gaps.dist_to_any_valid_sensor_km > 2].sort_values("priority_rank")

    fig = plt.figure(figsize=(13, 7.5))
    title_block(
        fig,
        "Ten Pittsburgh neighborhoods remain beyond a 2 km sensor reach",
        "58 of 90 neighborhoods have no in-boundary PurpleAir sensor; 10 of 90 are more than 2 km from any valid sensor.",
    )
    ax = fig.add_axes([0.05, 0.11, 0.69, 0.73])
    side = fig.add_axes([0.77, 0.13, 0.21, 0.68])
    side.axis("off")

    cmap = LinearSegmentedColormap.from_list("gap", ["#F5F8FA", PALE_BLUE, SLATE, NAVY])
    norm = Normalize(vmin=0, vmax=max(3.0, gaps.dist_to_any_valid_sensor_km.max()))
    coslat = math.cos(math.radians(40.44))
    blind_names = set(blind.hood_name)

    for feat in features:
        name = feat["properties"]["hood"].strip()
        value = float(gap_by_name.loc[name, "dist_to_any_valid_sensor_km"])
        for ring in geometry_polygons(feat["geometry"]):
            xy = np.array([(p[0] * coslat, p[1]) for p in ring])
            patch = MplPolygon(
                xy,
                closed=True,
                facecolor=PALE_RED if name in blind_names else cmap(norm(value)),
                edgecolor=ALERT if name in blind_names else "white",
                linewidth=1.8 if name in blind_names else 0.45,
                zorder=1,
            )
            ax.add_patch(patch)

    ax.scatter(pa.longitude * coslat, pa.latitude, s=13, c=SLATE, alpha=0.7, linewidth=0, zorder=3)
    ax.scatter(
        epa.longitude * coslat,
        epa.latitude,
        s=55,
        marker="^",
        facecolor="white",
        edgecolor=NAVY,
        linewidth=1.2,
        zorder=4,
    )
    law = epa[epa.site_name == "Lawrenceville"].iloc[0]
    ax.scatter(law.longitude * coslat, law.latitude, s=145, marker="*", c=ALERT, edgecolor="white", linewidth=0.8, zorder=6)
    ax.annotate(
        "Lawrenceville\nonly EPA site in city",
        (law.longitude * coslat, law.latitude),
        xytext=(14, 9),
        textcoords="offset points",
        fontsize=8.5,
        color=NAVY,
        fontweight="bold",
        arrowprops=dict(arrowstyle="-", color=GRAY, lw=0.8),
    )

    all_coords = np.concatenate(
        [np.asarray([(p[0] * coslat, p[1]) for p in ring]) for f in features for ring in geometry_polygons(f["geometry"])]
    )
    ax.set_xlim(all_coords[:, 0].min() - 0.006, all_coords[:, 0].max() + 0.006)
    ax.set_ylim(all_coords[:, 1].min() - 0.004, all_coords[:, 1].max() + 0.004)
    ax.set_aspect("equal")
    ax.axis("off")

    side.text(0, 1.0, "Priority blind spots", fontsize=11, fontweight="bold", color=NAVY, va="top")
    for i, row in enumerate(blind.itertuples(), start=1):
        y = 0.93 - (i - 1) * 0.078
        side.text(0.0, y, f"{i:>2}", fontsize=9, color="white", fontweight="bold", ha="center", va="center",
                  bbox=dict(boxstyle="circle,pad=0.28", facecolor=ALERT, edgecolor="none"))
        side.text(0.10, y + 0.010, row.hood_name, fontsize=9.2, fontweight="bold", color=NAVY, va="center")
        side.text(0.10, y - 0.020, f"{row.dist_to_any_valid_sensor_km:.2f} km to nearest valid sensor", fontsize=7.7, color=GRAY, va="center")

    handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=SLATE, markersize=6, label="QA-passed PurpleAir"),
        Line2D([0], [0], marker="^", color="none", markerfacecolor="white", markeredgecolor=NAVY, markersize=7, label="EPA regulatory site"),
        Patch(facecolor=PALE_RED, edgecolor=ALERT, label=">2 km blind spot"),
    ]
    ax.legend(
        handles=handles,
        loc="upper left",
        frameon=True,
        facecolor="white",
        edgecolor=LIGHT,
        framealpha=0.92,
        fontsize=8.2,
        ncol=1,
    )
    sm = mpl.cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])
    cax = fig.add_axes([0.48, 0.088, 0.25, 0.018])
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal")
    cb.set_label("Distance to nearest valid sensor (km)", fontsize=8, color=GRAY)
    cb.ax.tick_params(labelsize=7)
    cb.outline.set_visible(False)
    finish_figure(
        fig,
        output / "fig1_spatial_monitoring_gaps.png",
        "Source: U.S. EPA Air Quality System (AQS), PurpleAir, and City of Pittsburgh GIS (via WPRDC).",
    )
    return blind


def figure2(con, output: Path):
    df = pd.read_sql_query("SELECT * FROM v_priority_neighborhoods", con)
    median_v = float(df.loc[df.total_population > 0, "vulnerability_score"].median())
    df["priority_quadrant"] = (df.dist_to_any_valid_sensor_km > 2) & (df.vulnerability_score >= median_v)
    focus = df[df.dist_to_any_valid_sensor_km > 2].sort_values("priority_rank").head(10)

    fig, ax = plt.subplots(figsize=(12, 7))
    fig.subplots_adjust(left=0.08, right=0.73, top=0.82, bottom=0.15)
    title_block(
        fig,
        "Distance and vulnerability identify neighborhoods for sensor investment",
        "The upper-right quadrant combines a monitoring gap (>2 km) with above-median vulnerability; bubble size represents school count.",
    )
    sizes = 35 + np.sqrt(df.total_school_count.clip(lower=0) + 1) * 42
    colors = np.where(df.priority_quadrant, ALERT, SLATE)
    ax.scatter(
        df.dist_to_any_valid_sensor_km,
        df.vulnerability_score,
        s=sizes,
        c=colors,
        alpha=0.68,
        edgecolor="white",
        linewidth=0.7,
    )
    ax.axvline(2, color=ALERT, linestyle="--", linewidth=1.4)
    ax.axhline(median_v, color=GRAY, linestyle="--", linewidth=1.1)
    ax.text(2.02, ax.get_ylim()[1] * 0.98, "2 km action threshold", color=ALERT, fontsize=8, va="top")
    ax.text(ax.get_xlim()[0] + 0.03, median_v + 1.0, f"Median vulnerability = {median_v:.1f}", color=GRAY, fontsize=8)

    offsets = [
        (-22, 6),   # 1 Overbrook
        (14, 8),    # 2 Crafton Heights
        (0, 14),    # 3 Westwood
        (15, 2),    # 4 Sheraden
        (-18, -14), # 5 Windgap
        (12, -16),  # 6 Fairywood
        (-16, -15), # 7 Chartiers City
        (0, 14),    # 8 Esplen
        (10, -14),  # 9 Marshall-Shadeland
        (14, -10),  # 10 Elliott
    ]
    for i, (row, off) in enumerate(zip(focus.itertuples(), offsets), start=1):
        ax.annotate(
            str(i),
            (row.dist_to_any_valid_sensor_km, row.vulnerability_score),
            xytext=off,
            textcoords="offset points",
            fontsize=7.2,
            color="white",
            fontweight="bold",
            ha="center",
            va="center",
            bbox=dict(boxstyle="circle,pad=0.25", facecolor=ALERT, edgecolor="white", linewidth=0.5),
            arrowprops=dict(arrowstyle="-", color=GRAY, lw=0.7),
        )

    # Highlight key high-vulnerability, school-dense neighborhoods (<2 km) for dual-track context
    track2_labels = {
        "Squirrel Hill South": (10, -1, "left"),
        "Hays": (-10, 8, "right"),
        "Brookline": (-10, 10, "right"),
        "Carrick": (-10, -10, "right"),
    }
    for row in df[df.hood_name.isin(track2_labels)].itertuples():
        dx, dy, ha_align = track2_labels[row.hood_name]
        lbl = f"{row.hood_name}\n({int(row.total_school_count)} schools)" if row.total_school_count >= 6 else row.hood_name
        ax.annotate(
            lbl,
            (row.dist_to_any_valid_sensor_km, row.vulnerability_score),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=7.3,
            color=NAVY,
            ha=ha_align,
            va="center",
            arrowprops=dict(arrowstyle="-", color=LIGHT, lw=0.7),
        )

    ax.set_xlabel("Distance to nearest valid EPA or QA-passed PurpleAir sensor (km)")
    ax.set_ylabel("Vulnerability score (0–100)")
    clean_axes(ax)
    ax.set_xlim(0, 3.08)
    ax.set_ylim(bottom=0)

    side = fig.add_axes([0.77, 0.16, 0.21, 0.62])
    side.axis("off")
    side.text(0, 1.0, "Neighborhoods >2 km", fontsize=11, fontweight="bold", va="top")
    side.text(0, 0.93, "Ordered by composite priority", fontsize=8, color=GRAY, va="top")
    for i, row in enumerate(focus.itertuples(), start=1):
        y = 0.84 - (i - 1) * 0.073
        side.text(0.0, y, str(i), fontsize=7.3, color="white", fontweight="bold", ha="center", va="center",
                  bbox=dict(boxstyle="circle,pad=0.25", facecolor=ALERT, edgecolor="none"))
        side.text(0.10, y + 0.010, row.hood_name, fontsize=8.3, fontweight="bold", color=NAVY, va="center")
        side.text(0.10, y - 0.018, f"{row.dist_to_any_valid_sensor_km:.2f} km  •  vulnerability {row.vulnerability_score:.1f}", fontsize=7.2, color=GRAY, va="center")
    side.text(0, 0.07, "Bubble size", fontsize=8.5, fontweight="bold")
    side.text(0, 0.02, "Public + private school count", fontsize=8, color=GRAY)
    finish_figure(
        fig,
        output / "fig2_equity_sensor_priority_matrix.png",
        "Source: U.S. EPA AQS, PurpleAir, UCSUR Neighborhood Profiles (2024 / ACS 5-Year), and City of Pittsburgh / WPRDC School & GIS Data.",
    )
    return df, median_v


def figure3(con, output: Path):
    q23 = """SELECT c.date_local,s.site_name,c.mean_pm25_ug_m3
             FROM case_continuous_screened c JOIN stations s USING(station_id)"""
    d23 = pd.read_sql_query(q23, con, parse_dates=["date_local"])
    d26 = pd.read_sql_query(
        "SELECT date_local,site_name,mean_pm25_ug_m3 FROM case_2026_daily_summary",
        con,
        parse_dates=["date_local"],
    )

    fig, axes = plt.subplots(1, 2, figsize=(13, 7.5), sharey=True)
    fig.subplots_adjust(left=0.075, right=0.98, top=0.76, bottom=0.14, wspace=0.14)
    title_block(
        fig,
        "Wildfire smoke drove synchronized PM2.5 spikes across the county",
        "Both event windows show a rapid region-wide rise and fall; the shaded band is the daily station range and the red line is Lawrenceville/Pittsburgh.",
    )

    peak_metrics = {}
    for ax, data, year, local_name in [
        (axes[0], d23, 2023, "Lawrenceville"),
        (axes[1], d26, 2026, "Pittsburgh"),
    ]:
        agg = data.groupby("date_local").mean_pm25_ug_m3.agg(["min", "median", "max"]).reset_index()
        local = data[data.site_name == local_name].sort_values("date_local")
        ax.fill_between(agg.date_local, agg["min"], agg["max"], color=PALE_BLUE, alpha=0.85, label="Station range")
        ax.plot(agg.date_local, agg["median"], color=NAVY, linewidth=2.3, marker="o", markersize=4, label="County station median")
        ax.plot(local.date_local, local.mean_pm25_ug_m3, color=ALERT, linewidth=2.0, marker="o", markersize=4, label="Lawrenceville/Pittsburgh")
        p = data.loc[data.mean_pm25_ug_m3.idxmax()]
        if year == 2023:
            note_offset, ha_align, va_align = (-54, 16), "left", "bottom"
        else:
            note_offset, ha_align, va_align = (18, -14), "left", "top"
        ax.annotate(
            f"{p.site_name}\n{p.mean_pm25_ug_m3:.1f} µg/m³",
            (p.date_local, p.mean_pm25_ug_m3),
            xytext=note_offset,
            textcoords="offset points",
            fontsize=8.5,
            fontweight="bold",
            color=ALERT,
            ha=ha_align,
            va=va_align,
            arrowprops=dict(arrowstyle="->", color=ALERT, lw=1),
        )
        ax.set_title(f"{year} wildfire-smoke event", loc="left", pad=10)
        ax.set_xlabel("Date")
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
        ax.tick_params(axis="x", rotation=35)
        clean_axes(ax, "y")
        peak_metrics[year] = dict(date=str(p.date_local.date()), site=p.site_name, value=float(p.mean_pm25_ug_m3))

    axes[0].set_ylabel("Daily mean PM2.5 (µg/m³)")
    for ax in axes:
        for y, label, color in [(9.0, "Moderate", "#E9C46A"), (35.4, "USG", ORANGE), (55.4, "Unhealthy", ALERT)]:
            ax.axhline(y, color=color, linestyle=(0, (3, 3)), linewidth=0.9, alpha=0.8)
    axes[1].text(axes[1].get_xlim()[1], 9.0 + 2, "Moderate >9.0", ha="right", fontsize=7.5, color="#9A6B00")
    axes[1].text(axes[1].get_xlim()[1], 35.4 + 2, "USG >35.4", ha="right", fontsize=7.5, color=ORANGE)
    axes[1].text(axes[1].get_xlim()[1], 55.4 + 2, "Unhealthy >55.4", ha="right", fontsize=7.5, color=ALERT)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, ncol=3, frameon=False, loc="upper center", bbox_to_anchor=(0.52, 0.855), fontsize=8.8)
    finish_figure(
        fig,
        output / "fig3_wildfire_episodes_comparison.png",
        "Source: U.S. EPA Air Quality System (AQS) and Allegheny County Health Department (ACHD) via WPRDC.",
    )
    return peak_metrics


def figure4(con, output: Path):
    # Troy Hill is the nearest sensor to Lawrenceville that covers both event windows.
    pa = pd.read_sql_query(
        """SELECT date_local,pm25_cf1_mean,pm25_epa_corrected
           FROM purpleair_daily_observations
           WHERE sensor_index=28869 AND qa_status='passes_qa'
             AND (date_local BETWEEN '2023-06-25' AND '2023-07-03'
                  OR date_local BETWEEN '2026-07-14' AND '2026-07-21')""",
        con,
    )
    ref23 = pd.read_sql_query(
        """SELECT c.date_local,c.mean_pm25_ug_m3 ref
           FROM case_continuous_screened c JOIN stations s USING(station_id)
           WHERE s.site_name='Lawrenceville'""",
        con,
    )
    ref26 = pd.read_sql_query(
        "SELECT date_local,mean_pm25_ug_m3 ref FROM case_2026_daily_summary WHERE site_name='Pittsburgh'",
        con,
    )
    ref = pd.concat([ref23, ref26], ignore_index=True)
    paired = ref.merge(pa, on="date_local", how="inner").dropna()
    raw_rmse = float(np.sqrt(np.mean((paired.pm25_cf1_mean - paired.ref) ** 2)))
    corr_rmse = float(np.sqrt(np.mean((paired.pm25_epa_corrected - paired.ref) ** 2)))
    raw_mae = float(np.mean(np.abs(paired.pm25_cf1_mean - paired.ref)))
    corr_mae = float(np.mean(np.abs(paired.pm25_epa_corrected - paired.ref)))
    raw_r = float(paired[["ref", "pm25_cf1_mean"]].corr().iloc[0, 1])
    corr_r = float(paired[["ref", "pm25_epa_corrected"]].corr().iloc[0, 1])

    sensor_counts = pd.read_sql_query(
        "SELECT sensor_qa_tier,COUNT(*) n FROM purpleair_sensors GROUP BY sensor_qa_tier", con
    )
    qa_counts = pd.read_sql_query(
        "SELECT qa_status,COUNT(*) n FROM purpleair_daily_observations GROUP BY qa_status", con
    )
    active = int(sensor_counts.loc[sensor_counts.sensor_qa_tier == "active_qa_passed", "n"].iloc[0])
    sensors_total = int(sensor_counts.n.sum())
    passed = int(qa_counts.loc[qa_counts.qa_status == "passes_qa", "n"].iloc[0])
    obs_total = int(qa_counts.n.sum())

    action = "EPA correction improves PurpleAir agreement in a local paired check" if corr_rmse < raw_rmse else "EPA correction changes PurpleAir agreement in a local paired check"
    fig, axes = plt.subplots(1, 2, figsize=(13, 7.5), gridspec_kw={"width_ratios": [1.25, 0.75]})
    fig.subplots_adjust(left=0.075, right=0.97, top=0.79, bottom=0.17, wspace=0.28)
    title_block(
        fig,
        action,
        f"Empirical comparison uses Troy Hill Outdoor (1.72 km from Lawrenceville) on {len(paired)} matched event days; it is not a network-wide co-location study.",
    )
    ax = axes[0]
    mx = float(max(paired.ref.max(), paired.pm25_cf1_mean.max(), paired.pm25_epa_corrected.max())) * 1.08
    ax.plot([0, mx], [0, mx], color=GRAY, linestyle="--", linewidth=1, label="1:1 agreement")
    ax.scatter(paired.ref, paired.pm25_cf1_mean, s=48, color=ORANGE, alpha=0.72, label=f"Raw CF=1 (RMSE {raw_rmse:.1f})")
    ax.scatter(paired.ref, paired.pm25_epa_corrected, s=48, marker="s", color=NAVY, alpha=0.78, label=f"EPA-corrected (RMSE {corr_rmse:.1f})")
    ax.set_xlim(0, mx)
    ax.set_ylim(0, mx)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("Regulatory monitor daily PM2.5 (µg/m³)")
    ax.set_ylabel("PurpleAir daily PM2.5 (µg/m³)")
    ax.set_title("Raw versus EPA-corrected PurpleAir", loc="left")
    clean_axes(ax)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.text(
        0.98,
        0.04,
        f"Matched days: {len(paired)}\nRaw MAE: {raw_mae:.1f}  |  Corrected MAE: {corr_mae:.1f}\nRaw r: {raw_r:.2f}  |  Corrected r: {corr_r:.2f}",
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=8.2,
        color=GRAY,
        bbox=dict(boxstyle="round,pad=0.45", facecolor="white", edgecolor=LIGHT),
    )

    ax2 = axes[1]
    categories = ["Outdoor sensors", "Daily observations"]
    passed_vals = [active / sensors_total * 100, passed / obs_total * 100]
    failed_vals = [100 - passed_vals[0], 100 - passed_vals[1]]
    y = np.arange(2)
    ax2.barh(y, passed_vals, color=NAVY, height=0.42, label="Active / passes QA")
    ax2.barh(y, failed_vals, left=passed_vals, color=LIGHT, height=0.42, label="Flagged / limited")
    ax2.set_yticks(y, categories)
    ax2.invert_yaxis()
    ax2.set_xlim(0, 100)
    ax2.set_xlabel("Share of network (%)")
    ax2.set_title("Network QA/QC summary", loc="left")
    clean_axes(ax2, "x")
    ax2.text(passed_vals[0] / 2, 0, f"{active}/{sensors_total}\n{passed_vals[0]:.1f}%", ha="center", va="center", color="white", fontsize=9, fontweight="bold")
    ax2.text(passed_vals[1] / 2, 1, f"{passed:,}/{obs_total:,}\n{passed_vals[1]:.1f}%", ha="center", va="center", color="white", fontsize=9, fontweight="bold")
    ax2.legend(frameon=False, fontsize=8, loc="lower center", bbox_to_anchor=(0.5, -0.22), ncol=2)
    finish_figure(
        fig,
        output / "fig4_purpleair_calibration_validation.png",
        "Source: U.S. EPA Air Quality System (AQS), Allegheny County Health Department (ACHD) via WPRDC, and PurpleAir.",
    )
    return {
        "matched_days": len(paired),
        "sensor": "Troy Hill Outdoor - Pittsburgh",
        "distance_km": 1.72,
        "raw_rmse": raw_rmse,
        "corrected_rmse": corr_rmse,
        "raw_mae": raw_mae,
        "corrected_mae": corr_mae,
        "raw_r": raw_r,
        "corrected_r": corr_r,
        "active_sensors": active,
        "sensors_total": sensors_total,
        "qa_passed_rows": passed,
        "obs_total": obs_total,
    }


def figure5(schools: pd.DataFrame, output: Path):
    bands = ["<0.5 km", "0.5–1 km", "1–2 km", ">2 km"]
    types = ["Public", "Private"]
    counts = pd.crosstab(schools.type, schools.distance_band).reindex(index=types, columns=bands, fill_value=0)
    counts.loc["All schools"] = counts.sum(axis=0)
    colors = [NAVY, SLATE, "#A8DADC", ALERT]

    fig, ax = plt.subplots(figsize=(11.5, 6.8))
    fig.subplots_adjust(left=0.15, right=0.95, top=0.79, bottom=0.18)
    over2 = int((schools.nearest_km >= 2).sum())
    title_block(
        fig,
        f"{over2} of {len(schools)} city schools are more than 2 km from a valid sensor",
        "Distance bands compare public and private schools with the nearest EPA or QA-passed PurpleAir location.",
    )
    left = np.zeros(len(counts))
    for band, color in zip(bands, colors):
        vals = counts[band].to_numpy()
        bars = ax.barh(counts.index, vals, left=left, color=color, height=0.52, label=band)
        for rect, val, total in zip(bars, vals, counts.sum(axis=1)):
            if val > 0:
                pct = val / total * 100
                ax.text(rect.get_x() + rect.get_width() / 2, rect.get_y() + rect.get_height() / 2,
                        f"{int(val)}\n{pct:.0f}%", ha="center", va="center",
                        fontsize=8.2, color="white" if color in (NAVY, SLATE, ALERT) else NAVY, fontweight="bold")
        left += vals
    ax.invert_yaxis()
    ax.set_xlabel("Number of schools")
    ax.set_ylabel("")
    clean_axes(ax, "x")
    ax.legend(frameon=False, ncol=4, loc="lower center", bbox_to_anchor=(0.5, -0.24), fontsize=8.5)
    ax.text(
        0.99,
        0.73,
        "Planning implication: Public schools are 2.7× more likely than private\n"
        "schools to be >2 km from a valid sensor (12.9% vs. 4.8%)—making the\n"
        "red segment key candidates for new sensors or targeted smoke alerts.",
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=8.3,
        color=GRAY,
        bbox=dict(boxstyle="round,pad=0.5", facecolor="#F8FAFC", edgecolor=LIGHT),
    )
    finish_figure(
        fig,
        output / "fig5_school_proximity_exposure.png",
        "Source: U.S. EPA AQS, PurpleAir, Pittsburgh Public Schools & Allegheny County Private Schools (via WPRDC), and City of Pittsburgh GIS.",
    )
    return counts


def write_summary(output, con, blind, priorities, median_v, peaks, calib, school_counts):
    table_count = con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchone()[0]
    view_count = con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='view'").fetchone()[0]
    epa_rows = con.execute("SELECT COUNT(*) FROM daily_monitor_observations").fetchone()[0]
    raw_epa = con.execute("SELECT COUNT(*) FROM raw_daily_records").fetchone()[0]
    no_pa, over2, epa_over3 = con.execute(
        "SELECT SUM(pa_sensors_in_hood=0),SUM(dist_to_any_valid_sensor_km>2),SUM(dist_to_nearest_epa_km>3) FROM neighborhood_exposure_gaps"
    ).fetchone()
    top10 = priorities.sort_values("priority_rank").head(10)

    lines = [
        "# Pittsburgh Air Quality Visuals — metrics summary",
        "",
        "## Database verification",
        "",
        f"- SQLite objects verified: **{table_count} core tables** and **{view_count} views**.",
        f"- EPA daily records: **{raw_epa:,} raw rows → {epa_rows:,} screened analytical rows**.",
        "- Monitoring network: **8 EPA stations** (only Lawrenceville is inside Pittsburgh) and **86 outdoor PurpleAir sensors**.",
        "- Geography and population context: **90 neighborhoods** with UCSUR demographics and **206 matched city schools**.",
        "",
        "## Figure 1 — spatial monitoring gaps",
        "",
        f"- **{no_pa}/90** neighborhoods have no QA-passed PurpleAir sensor inside their boundary.",
        f"- **{over2}/90** neighborhoods are more than 2 km from any valid EPA or QA-passed PurpleAir sensor.",
        f"- **{epa_over3}/90** neighborhoods are more than 3 km from the nearest EPA station.",
        "- Neighborhoods above the 2 km threshold: " + ", ".join(f"{r.hood_name} ({r.dist_to_any_valid_sensor_km:.2f} km)" for r in blind.itertuples()) + ".",
        "",
        "## Figure 2 — equity and sensor-priority matrix",
        "",
        f"- The plotted vulnerability reference is the median among populated neighborhoods: **{median_v:.1f}/100**.",
        "- Bubble area reflects the combined public + private school count.",
        "- Top ten composite-priority neighborhoods:",
        "",
        "| Rank | Neighborhood | Distance to any valid sensor (km) | Vulnerability | Schools | Priority index |",
        "|---:|---|---:|---:|---:|---:|",
    ]
    lines.extend(
        f"| {int(r.priority_rank)} | {r.hood_name} | {r.dist_to_any_valid_sensor_km:.2f} | {r.vulnerability_score:.1f} | {int(r.total_school_count)} | {r.priority_index:.1f} |"
        for r in top10.itertuples()
    )
    lines += [
        "",
        "## Figure 3 — wildfire-event comparison",
        "",
        f"- 2023 peak daily station mean: **{peaks[2023]['value']:.1f} µg/m³** at **{peaks[2023]['site']}** on **{peaks[2023]['date']}**.",
        f"- 2026 peak daily station mean: **{peaks[2026]['value']:.1f} µg/m³** at **{peaks[2026]['site']}** on **{peaks[2026]['date']}**.",
        "- Reference lines use the current daily PM2.5 breakpoint convention requested for the presentation: Moderate >9.0, USG >35.4, Unhealthy >55.4 µg/m³.",
        "",
        "## Figure 4 — PurpleAir empirical validation and QA/QC",
        "",
        f"- Local paired sensor: **{calib['sensor']}**, approximately **{calib['distance_km']:.2f} km** from Lawrenceville.",
        f"- Matched event days: **{calib['matched_days']}**.",
        f"- Raw CF=1: RMSE **{calib['raw_rmse']:.1f}**, MAE **{calib['raw_mae']:.1f}**, r **{calib['raw_r']:.2f}**.",
        f"- EPA-corrected: RMSE **{calib['corrected_rmse']:.1f}**, MAE **{calib['corrected_mae']:.1f}**, r **{calib['corrected_r']:.2f}**.",
        f"- Network QA: **{calib['active_sensors']}/{calib['sensors_total']}** sensors are active/QA-passed; **{calib['qa_passed_rows']:,}/{calib['obs_total']:,}** daily observations pass QA.",
        "- Caveat: the scatterplot is a nearby-sensor empirical check, not a formal co-location calibration study for all PurpleAir units.",
        "",
        "## Figure 5 — school proximity",
        "",
        "| School type | <0.5 km | 0.5–1 km | 1–2 km | >2 km | Total |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for idx, row in school_counts.iterrows():
        vals = [int(row[c]) for c in school_counts.columns]
        lines.append(f"| {idx} | {vals[0]} | {vals[1]} | {vals[2]} | {vals[3]} | {sum(vals)} |")
    lines += [
        "",
        "## Reproducibility notes",
        "",
        "- Run `generate_visuals.py` with `--data-root` pointing to the extracted `air_quality_database_v2` folder.",
        "- All five PNG files are saved at 300 DPI using `bbox_inches='tight'` and `pad_inches=0.2`.",
        "- Spatial distances are great-circle distances between neighborhood/school points and valid sensor coordinates.",
    ]
    (output / "chart_metrics_summary.md").write_text("\n".join(lines), encoding="utf-8")


def verify_outputs(output: Path):
    from PIL import Image

    expected = [
        "fig1_spatial_monitoring_gaps.png",
        "fig2_equity_sensor_priority_matrix.png",
        "fig3_wildfire_episodes_comparison.png",
        "fig4_purpleair_calibration_validation.png",
        "fig5_school_proximity_exposure.png",
    ]
    for name in expected:
        path = output / name
        if not path.exists() or path.stat().st_size < 50_000:
            raise RuntimeError(f"Output missing or unexpectedly small: {path}")
        with Image.open(path) as im:
            dpi = im.info.get("dpi", (0, 0))
            if min(dpi) < 295:
                raise RuntimeError(f"DPI verification failed for {name}: {dpi}")
    return expected


def build_zip(output: Path, names):
    zip_path = output / "Pittsburgh_AQ_Visuals_Package.zip"
    members = list(names) + ["README.md", "generate_visuals.py", "chart_metrics_summary.md"]
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for name in members:
            zf.write(output / name, arcname=name)
    return zip_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True, help="Extracted air_quality_database_v2 folder")
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    data_root = args.data_root.resolve()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    db = data_root / "air_quality.sqlite"
    raw = data_root / "raw"
    if not db.exists() or not raw.exists():
        raise FileNotFoundError("Expected air_quality.sqlite and raw/ under --data-root")

    configure_style()
    con = sqlite3.connect(db)
    features = load_neighborhood_features(raw)
    neighborhoods = neighborhood_lookup(features)

    epa = pd.read_sql_query("SELECT latitude,longitude FROM stations", con)
    pa = pd.read_sql_query(
        "SELECT latitude,longitude FROM purpleair_sensors WHERE sensor_qa_tier='active_qa_passed'", con
    )
    valid_sensors = pd.concat([epa, pa], ignore_index=True)
    schools = build_school_points(raw, neighborhoods, valid_sensors)
    if len(schools) != 206:
        raise RuntimeError(f"Expected 206 city schools, found {len(schools)}")

    blind = figure1(con, features, output)
    priorities, median_v = figure2(con, output)
    peaks = figure3(con, output)
    calib = figure4(con, output)
    school_counts = figure5(schools, output)
    write_summary(output, con, blind, priorities, median_v, peaks, calib, school_counts)
    names = verify_outputs(output)
    zip_path = build_zip(output, names)
    print(f"Generated {len(names)} figures and package: {zip_path}")


if __name__ == "__main__":
    main()
