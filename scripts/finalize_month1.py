from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import shutil
import sys
import zipfile
from collections import Counter
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ercot_robust.acquisition.noaa import STATIONS
from ercot_robust.preprocessing.noaa import load_station_csv, aggregate_station_to_hour


KNOWN_DST_GAP_UTC = pd.Timestamp("2021-11-07T06:00:00Z")


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=str), encoding="utf-8")


def missing_runs(mask: pd.Series, timestamps: pd.Series | pd.DatetimeIndex) -> pd.DataFrame:
    m = pd.Series(mask).fillna(False).astype(bool).reset_index(drop=True)
    ts = pd.Series(pd.to_datetime(timestamps, utc=True)).reset_index(drop=True)
    if len(m) != len(ts):
        raise ValueError("Mask and timestamp lengths differ")
    if not m.any():
        return pd.DataFrame(columns=["start_utc", "end_utc", "hours"])
    group = m.ne(m.shift(fill_value=False)).cumsum()
    rows = []
    for _, idx in m[m].groupby(group[m]).groups.items():
        pos = list(idx)
        rows.append({
            "start_utc": ts.iloc[pos[0]],
            "end_utc": ts.iloc[pos[-1]],
            "hours": len(pos),
        })
    return pd.DataFrame(rows)


def load_modeling_base(root: Path) -> pd.DataFrame:
    path = root / "data/processed/modeling_base.parquet"
    if not path.exists():
        raise SystemExit(f"Missing {path}. Run scripts/run_month1.py first.")
    df = pd.read_parquet(path)
    if "datetime_utc" not in df or "demand_mwh" not in df:
        raise SystemExit("modeling_base.parquet lacks datetime_utc or demand_mwh")
    df = df.copy()
    df["datetime_utc"] = pd.to_datetime(df["datetime_utc"], utc=True)
    df = df.sort_values("datetime_utc", kind="stable").reset_index(drop=True)
    if df["datetime_utc"].duplicated().any():
        raise SystemExit("modeling_base.parquet contains duplicate UTC timestamps")
    expected = pd.date_range(df["datetime_utc"].min(), df["datetime_utc"].max(), freq="h", tz="UTC")
    if len(expected) != len(df) or not expected.equals(pd.DatetimeIndex(df["datetime_utc"])):
        raise SystemExit("modeling_base.parquet is not a complete monotonic hourly UTC grid")
    if "datetime_local" not in df:
        df["datetime_local"] = df["datetime_utc"].dt.tz_convert("America/Chicago")
    else:
        try:
            df["datetime_local"] = pd.to_datetime(df["datetime_local"], utc=True).dt.tz_convert("America/Chicago")
        except Exception:
            df["datetime_local"] = df["datetime_utc"].dt.tz_convert("America/Chicago")
    return df


def audit_demand(root: Path, df: pd.DataFrame, outdir: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    raw_path = root / "data/raw/eia/erco_demand.jsonl"
    if not raw_path.exists():
        raise SystemExit(f"Missing {raw_path}")
    rows = []
    with raw_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    raw = pd.DataFrame(rows)
    raw["datetime_utc"] = pd.to_datetime(raw["period"], utc=True, errors="raise")
    raw["demand_numeric"] = pd.to_numeric(raw["value"], errors="coerce")

    # Collapse only for classification. If any duplicate timestamp contains a numeric
    # value, treat the source timestamp as observed; conflicting duplicates remain a
    # separate preprocessing concern already covered by the core test suite.
    by_ts = raw.groupby("datetime_utc", sort=True)["demand_numeric"].agg(
        raw_rows="size", valid_values=lambda s: int(s.notna().sum())
    )

    classification = df[["datetime_utc", "demand_mwh"]].copy()
    classification["raw_timestamp_present"] = classification["datetime_utc"].isin(by_ts.index)
    valid_map = by_ts["valid_values"].to_dict()
    classification["raw_numeric_value_present"] = classification["datetime_utc"].map(valid_map).fillna(0).astype(int) > 0
    classification["demand_missing_reason"] = "observed"
    missing = classification["demand_mwh"].isna()
    classification.loc[missing & ~classification["raw_timestamp_present"], "demand_missing_reason"] = "source_timestamp_missing"
    classification.loc[missing & classification["raw_timestamp_present"] & ~classification["raw_numeric_value_present"], "demand_missing_reason"] = "source_value_missing"
    if KNOWN_DST_GAP_UTC in set(classification.loc[missing, "datetime_utc"]):
        classification.loc[classification["datetime_utc"] == KNOWN_DST_GAP_UTC, "demand_missing_reason"] = "documented_dst_gap"
    classification["demand_available"] = classification["demand_mwh"].notna()

    missing_cls = classification.loc[missing].copy()
    missing_cls.to_csv(outdir / "demand_missing_classification.csv", index=False)

    runs = missing_runs(missing, classification["datetime_utc"])
    run_rows = []
    for _, r in runs.iterrows():
        sub = missing_cls[(missing_cls["datetime_utc"] >= r["start_utc"]) & (missing_cls["datetime_utc"] <= r["end_utc"])]
        counts = Counter(sub["demand_missing_reason"])
        run_rows.append({
            "start_utc": r["start_utc"],
            "end_utc": r["end_utc"],
            "hours": int(r["hours"]),
            "reason_counts": "; ".join(f"{k}={v}" for k, v in sorted(counts.items())),
        })
    run_df = pd.DataFrame(run_rows)
    run_df.to_csv(outdir / "demand_missing_runs.csv", index=False)

    reason_counts = missing_cls["demand_missing_reason"].value_counts().to_dict()
    summary = {
        "raw_rows": int(len(raw)),
        "grid_rows": int(len(df)),
        "start_utc": df["datetime_utc"].min().isoformat(),
        "end_utc": df["datetime_utc"].max().isoformat(),
        "missing_demand_rows": int(missing.sum()),
        "missing_demand_pct": float(missing.mean() * 100),
        "missing_reason_counts": {str(k): int(v) for k, v in reason_counts.items()},
        "missing_run_count": int(len(run_df)),
        "longest_missing_run_hours": int(run_df["hours"].max()) if not run_df.empty else 0,
    }
    _write_json(outdir / "demand_audit_summary.json", summary)
    return classification, run_df, summary


def audit_weather(root: Path, df: pd.DataFrame, outdir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    grid = pd.DatetimeIndex(df["datetime_utc"])
    start, end = grid.min(), grid.max()
    yearly_rows = []
    run_rows = []
    multiplicity_rows = []
    all_hour_presence: dict[str, pd.Series] = {}

    for station_key, station_id in STATIONS.items():
        files = sorted((root / "data/raw/noaa").glob(f"LCD_{station_id}_*.csv"))
        if not files:
            raise SystemExit(f"No raw NOAA files found for {station_key} ({station_id})")

        parts = []
        for path in files:
            part = load_station_csv(path, station_key=station_key)
            parts.append(part)
        raw = pd.concat(parts, ignore_index=True).sort_values("datetime_utc", kind="stable")
        raw["hour_utc"] = raw["datetime_utc"].dt.floor("h")
        raw = raw[(raw["hour_utc"] >= start) & (raw["hour_utc"] <= end)].copy()

        counts = raw.groupby("hour_utc").size()
        station_present = pd.Series(grid.isin(counts.index), index=grid)
        all_hour_presence[station_key] = station_present
        multiplicity_rows.append({
            "station": station_key,
            "station_id": station_id,
            "raw_observation_rows": int(len(raw)),
            "unique_station_hours": int(counts.size),
            "hours_with_multiple_reports": int((counts > 1).sum()),
            "max_reports_in_one_hour": int(counts.max()) if len(counts) else 0,
            "mean_reports_per_present_hour": float(counts.mean()) if len(counts) else np.nan,
        })

        hourly = aggregate_station_to_hour(raw.drop(columns=["hour_utc"]), station_key=station_key).set_index("datetime_utc").reindex(grid)
        value_cols = [c for c in hourly.columns if c.startswith(f"{station_key}_")]

        years = range(start.year, end.year + 1)
        for year in years:
            year_mask = grid.year == year
            year_grid = grid[year_mask]
            if len(year_grid) == 0:
                continue
            row = {
                "station": station_key,
                "station_id": station_id,
                "year": year,
                "expected_hours": int(len(year_grid)),
                "station_hours_present": int(station_present.loc[year_grid].sum()),
                "station_hours_absent": int((~station_present.loc[year_grid]).sum()),
                "station_hour_absent_pct": float((~station_present.loc[year_grid]).mean() * 100),
            }
            for col in value_cols:
                s = hourly.loc[year_grid, col]
                row[f"{col}_missing"] = int(s.isna().sum())
                row[f"{col}_missing_pct"] = float(s.isna().mean() * 100)
            yearly_rows.append(row)

        for col in value_cols:
            s = hourly[col]
            mask = s.isna()
            runs = missing_runs(mask, grid)
            for _, r in runs.iterrows():
                run_grid = grid[(grid >= r["start_utc"]) & (grid <= r["end_utc"])]
                present = station_present.loc[run_grid]
                if (~present).all():
                    reason = "source_station_hour_absent"
                elif present.all():
                    reason = "variable_missing_despite_station_reports"
                else:
                    reason = "mixed_absent_hour_and_missing_variable"
                run_rows.append({
                    "station": station_key,
                    "station_id": station_id,
                    "variable": col,
                    "start_utc": r["start_utc"],
                    "end_utc": r["end_utc"],
                    "hours": int(r["hours"]),
                    "reason": reason,
                    "station_hours_absent_in_run": int((~present).sum()),
                    "station_hours_present_in_run": int(present.sum()),
                })

    yearly = pd.DataFrame(yearly_rows)
    runs_all = pd.DataFrame(run_rows).sort_values(["hours", "station", "variable"], ascending=[False, True, True])
    significant = runs_all[runs_all["hours"] >= 6].copy()
    multiplicity = pd.DataFrame(multiplicity_rows)

    yearly.to_csv(outdir / "weather_station_year_coverage.csv", index=False)
    runs_all.to_csv(outdir / "weather_missing_runs_all.csv", index=False)
    significant.to_csv(outdir / "weather_missing_runs_significant.csv", index=False)
    multiplicity.to_csv(outdir / "weather_observation_multiplicity.csv", index=False)

    weather_cols = [c for c in df.columns if any(c.startswith(f"{k}_") for k in STATIONS)]
    missingness_rows = []
    for col in weather_cols:
        miss = df[col].isna()
        runs = missing_runs(miss, df["datetime_utc"])
        missingness_rows.append({
            "variable": col,
            "rows": len(df),
            "missing": int(miss.sum()),
            "missing_pct": float(miss.mean() * 100),
            "longest_missing_run_hours": int(runs["hours"].max()) if not runs.empty else 0,
            "number_missing_runs": int(len(runs)),
        })
    missingness = pd.DataFrame(missingness_rows).sort_values("missing_pct", ascending=False)
    missingness.to_csv(outdir / "weather_missingness_on_model_grid.csv", index=False)

    summary = {
        "worst_variables": missingness.head(8).to_dict(orient="records"),
        "significant_gap_runs_ge_6h": int(len(significant)),
        "largest_gap_hours": int(runs_all["hours"].max()) if not runs_all.empty else 0,
    }
    _write_json(outdir / "weather_audit_summary.json", summary)
    return yearly, runs_all, missingness, summary


def _save_line_plot(x, y, path: Path, title: str, xlabel: str, ylabel: str) -> None:
    fig, ax = plt.subplots(figsize=(9.5, 4.5))
    ax.plot(x, y, marker="o" if len(x) <= 31 else None, linewidth=1.2)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def _event_plot(event: pd.DataFrame, path: Path, title: str, mean_temp_col: str = "mean_texas_temp_c") -> None:
    fig, ax1 = plt.subplots(figsize=(11, 4.8))
    ax1.plot(event["datetime_local"], event["demand_mwh"], linewidth=1.0)
    ax1.set_xlabel("Local time (America/Chicago)")
    ax1.set_ylabel("ERCOT demand (MWh for hour)")
    ax1.set_title(title)
    ax1.grid(True, alpha=0.2)
    if mean_temp_col in event:
        ax2 = ax1.twinx()
        ax2.plot(event["datetime_local"], event[mean_temp_col], linewidth=0.9, alpha=0.7)
        ax2.set_ylabel("Mean four-station temperature (°C)")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def run_eda(df: pd.DataFrame, outdir: Path) -> dict:
    figdir = outdir / "figures"
    figdir.mkdir(parents=True, exist_ok=True)
    x = df.copy()
    local = x["datetime_local"]
    x["local_hour"] = local.dt.hour
    x["local_weekday"] = local.dt.weekday
    x["local_month"] = local.dt.month
    x["local_year"] = local.dt.year
    x["is_weekend"] = x["local_weekday"] >= 5
    x["local_date"] = local.dt.date

    temp_cols = [f"{k}_temp_c" for k in STATIONS if f"{k}_temp_c" in x.columns]
    x["mean_texas_temp_c"] = x[temp_cols].mean(axis=1, skipna=True)

    hourly = x.groupby("local_hour")["demand_mwh"].agg(["count", "mean", "median", "std", "min", "max"])
    hourly.to_csv(outdir / "eda_demand_by_local_hour.csv")
    _save_line_plot(hourly.index, hourly["mean"], figdir / "demand_by_local_hour.png", "Mean ERCOT demand by local hour", "Local hour", "Mean demand (MWh for hour)")

    monthly = x.groupby("local_month")["demand_mwh"].agg(["count", "mean", "median", "std", "min", "max"])
    monthly.to_csv(outdir / "eda_demand_by_month.csv")
    _save_line_plot(monthly.index, monthly["mean"], figdir / "demand_by_month.png", "Mean ERCOT demand by month", "Month", "Mean demand (MWh for hour)")

    weekday = x.groupby(["is_weekend", "local_hour"])["demand_mwh"].mean().unstack(0)
    weekday.columns = ["weekday_mean" if not c else "weekend_mean" for c in weekday.columns]
    weekday.to_csv(outdir / "eda_weekday_weekend_hourly_profile.csv")
    fig, ax = plt.subplots(figsize=(9.5, 4.5))
    for col in weekday.columns:
        ax.plot(weekday.index, weekday[col], marker="o", linewidth=1.2, label=col.replace("_", " "))
    ax.set_title("ERCOT hourly demand: weekday vs weekend")
    ax.set_xlabel("Local hour")
    ax.set_ylabel("Mean demand (MWh for hour)")
    ax.legend()
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(figdir / "weekday_vs_weekend_profile.png", dpi=160)
    plt.close(fig)

    yearly = x.groupby("local_year")["demand_mwh"].agg(["count", "mean", "median", "std", "min", "max"])
    yearly.to_csv(outdir / "eda_demand_by_year.csv")
    _save_line_plot(yearly.index, yearly["mean"], figdir / "demand_yearly_mean.png", "Mean ERCOT hourly demand by year", "Year", "Mean demand (MWh for hour)")

    lags = [1, 2, 3, 6, 12, 24, 48, 72, 168, 336]
    s = pd.to_numeric(x["demand_mwh"], errors="coerce")
    ac = pd.DataFrame({"lag_hours": lags, "autocorrelation": [s.corr(s.shift(k)) for k in lags]})
    ac.to_csv(outdir / "eda_demand_autocorrelation.csv", index=False)
    _save_line_plot(ac["lag_hours"], ac["autocorrelation"], figdir / "demand_autocorrelation.png", "ERCOT demand autocorrelation", "Lag (hours)", "Correlation")

    corr_cols = ["demand_mwh", "mean_texas_temp_c"] + temp_cols
    pearson = x[corr_cols].corr(method="pearson")
    spearman = x[corr_cols].corr(method="spearman")
    pearson.to_csv(outdir / "eda_temperature_demand_pearson.csv")
    spearman.to_csv(outdir / "eda_temperature_demand_spearman.csv")

    station_corr = x[temp_cols].corr()
    station_corr.to_csv(outdir / "eda_station_temperature_correlation.csv")
    fig, ax = plt.subplots(figsize=(6.5, 5.5))
    im = ax.imshow(station_corr.values, vmin=-1, vmax=1)
    ax.set_xticks(range(len(temp_cols)), [c.replace("_temp_c", "") for c in temp_cols], rotation=35, ha="right")
    ax.set_yticks(range(len(temp_cols)), [c.replace("_temp_c", "") for c in temp_cols])
    ax.set_title("Station temperature correlation")
    fig.colorbar(im, ax=ax, label="Pearson correlation")
    fig.tight_layout()
    fig.savefig(figdir / "station_temperature_correlation.png", dpi=160)
    plt.close(fig)

    td = x[["mean_texas_temp_c", "demand_mwh"]].dropna().copy()
    td["temp_bin_c"] = np.floor(td["mean_texas_temp_c"]).astype(int)
    binned = td.groupby("temp_bin_c")["demand_mwh"].agg(["count", "mean", "median", "std"])
    binned = binned[binned["count"] >= 24]
    binned.to_csv(outdir / "eda_temperature_demand_binned.csv")
    _save_line_plot(binned.index, binned["mean"], figdir / "temperature_demand_binned.png", "ERCOT demand vs mean Texas temperature", "Mean four-station temperature bin (°C)", "Mean demand (MWh for hour)")

    # Event case studies.
    uri = x[(x["datetime_local"] >= pd.Timestamp("2021-02-10", tz="America/Chicago")) & (x["datetime_local"] < pd.Timestamp("2021-02-23", tz="America/Chicago"))].copy()
    uri.to_csv(outdir / "case_winter_storm_uri_2021.csv", index=False)
    _event_plot(uri, figdir / "case_winter_storm_uri_2021.png", "Winter Storm Uri period: ERCOT demand and mean temperature")

    heat = x[(x["datetime_local"] >= pd.Timestamp("2023-06-01", tz="America/Chicago")) & (x["datetime_local"] < pd.Timestamp("2023-10-01", tz="America/Chicago"))].copy()
    heat.to_csv(outdir / "case_summer_2023.csv", index=False)
    daily_heat = heat.groupby("local_date").agg(
        daily_peak_demand=("demand_mwh", "max"),
        daily_mean_demand=("demand_mwh", "mean"),
        daily_mean_temp_c=("mean_texas_temp_c", "mean"),
        daily_max_temp_c=("mean_texas_temp_c", "max"),
    ).sort_values("daily_peak_demand", ascending=False)
    daily_heat.to_csv(outdir / "case_summer_2023_daily_summary.csv")
    _event_plot(heat, figdir / "case_summer_2023.png", "Summer 2023: ERCOT demand and mean temperature")

    # Select representative complete-ish winter/summer weeks based on weekly mean
    # demand closest to the median for that season. This avoids calling an arbitrary
    # hand-picked week "ordinary".
    x["week_start"] = (local.dt.normalize() - pd.to_timedelta(local.dt.weekday, unit="D")).dt.date
    weekly = x.groupby("week_start").agg(
        hours=("demand_mwh", "size"),
        valid_demand=("demand_mwh", "count"),
        mean_demand=("demand_mwh", "mean"),
        mean_temp_c=("mean_texas_temp_c", "mean"),
    ).reset_index()
    weekly["month"] = pd.to_datetime(weekly["week_start"]).dt.month
    weekly["year"] = pd.to_datetime(weekly["week_start"]).dt.year
    weekly = weekly[(weekly["hours"] >= 160) & (weekly["valid_demand"] >= 160)]

    rep_weeks = {}
    for name, months in {"winter": [12, 1, 2], "summer": [6, 7, 8]}.items():
        cand = weekly[weekly["month"].isin(months)].copy()
        if name == "winter":
            # Exclude the Uri year from the representative winter selector.
            cand = cand[cand["year"] != 2021]
        if not cand.empty:
            med = cand["mean_demand"].median()
            row = cand.loc[(cand["mean_demand"] - med).abs().idxmin()]
            start_date = pd.Timestamp(row["week_start"], tz="America/Chicago")
            end_date = start_date + pd.Timedelta(days=7)
            evt = x[(x["datetime_local"] >= start_date) & (x["datetime_local"] < end_date)].copy()
            evt.to_csv(outdir / f"case_representative_{name}_week.csv", index=False)
            _event_plot(evt, figdir / f"case_representative_{name}_week.png", f"Representative {name} week selected from median weekly demand")
            rep_weeks[name] = {
                "week_start": str(row["week_start"]),
                "mean_demand": float(row["mean_demand"]),
                "mean_temp_c": float(row["mean_temp_c"]),
            }

    summary = {
        "demand_mean": float(s.mean()),
        "demand_median": float(s.median()),
        "demand_min": float(s.min()),
        "demand_max": float(s.max()),
        "mean_temp_demand_pearson": float(pearson.loc["demand_mwh", "mean_texas_temp_c"]),
        "mean_temp_demand_spearman": float(spearman.loc["demand_mwh", "mean_texas_temp_c"]),
        "autocorrelation": {str(int(r.lag_hours)): float(r.autocorrelation) for r in ac.itertuples()},
        "uri": {
            "hours": int(len(uri)),
            "valid_demand_hours": int(uri["demand_mwh"].notna().sum()),
            "peak_demand": float(uri["demand_mwh"].max()),
            "min_mean_station_temp_c": float(uri["mean_texas_temp_c"].min()),
        },
        "summer_2023": {
            "hours": int(len(heat)),
            "peak_demand": float(heat["demand_mwh"].max()),
            "max_mean_station_temp_c": float(heat["mean_texas_temp_c"].max()),
            "top_peak_day": str(daily_heat.index[0]) if len(daily_heat) else None,
        },
        "representative_weeks": rep_weeks,
    }
    _write_json(outdir / "eda_summary.json", summary)
    return summary


def build_anomaly_register(demand_runs: pd.DataFrame, weather_runs: pd.DataFrame, df: pd.DataFrame, outdir: Path) -> pd.DataFrame:
    rows = []
    for _, r in demand_runs.iterrows():
        rows.append({
            "source": "EIA-930 / ERCOT",
            "variable": "demand_mwh",
            "start_utc": r["start_utc"],
            "end_utc": r["end_utc"],
            "hours": int(r["hours"]),
            "classification": "missing demand target",
            "detail": r.get("reason_counts", ""),
            "treatment": "Preserve as NaN; exclude when unavailable as supervised-learning target. Do not fabricate ground truth.",
        })
    if not weather_runs.empty:
        for _, r in weather_runs[weather_runs["hours"] >= 6].iterrows():
            rows.append({
                "source": f"NOAA LCDv2 / {r['station']}",
                "variable": r["variable"],
                "start_utc": r["start_utc"],
                "end_utc": r["end_utc"],
                "hours": int(r["hours"]),
                "classification": r["reason"],
                "detail": f"absent_station_hours={int(r['station_hours_absent_in_run'])}; present_station_hours={int(r['station_hours_present_in_run'])}",
                "treatment": "Preserve natural missingness and provenance. Do not silently impute in Dataset v1.0; recovery strategies belong to later experiments.",
            })
    rows.append({
        "source": "Dataset boundary",
        "variable": "datetime_utc",
        "start_utc": df["datetime_utc"].min(),
        "end_utc": df["datetime_utc"].min(),
        "hours": 0,
        "classification": "historical coverage boundary",
        "detail": "Canonical modeling grid begins at first available integrated EIA demand hour; it does not backfill earlier July 1, 2015 hours.",
        "treatment": "Document boundary; do not manufacture pre-coverage demand.",
    })
    reg = pd.DataFrame(rows).sort_values(["start_utc", "source", "variable"], kind="stable")
    reg.to_csv(outdir / "anomaly_register.csv", index=False)
    return reg


def write_leakage_audit(df: pd.DataFrame, outdir: Path) -> None:
    current_cols = list(df.columns)
    future_like = [c for c in current_cols if any(tok in c.lower() for tok in ["lead", "future", "t+1", "next_hour", "target_"])]
    text = f"""# Month-1 Leakage and Information-Availability Audit

## Dataset inspected

- Rows: {len(df):,}
- UTC coverage: {df['datetime_utc'].min()} through {df['datetime_utc'].max()}
- Columns: {len(current_cols)}

## Findings

1. The Month-1 base table contains contemporaneous demand, station weather observations, and timestamps. It does **not** yet contain engineered lag, rolling, lead, or forecast-target columns.
2. Columns with names suggestive of future/lead information detected automatically: {future_like if future_like else 'none'}.
3. `demand_mwh` is the observed demand series. For one-hour-ahead modeling, the eventual target must be constructed as demand at `t+1`; the feature row at `t` must not contain that future value.
4. `datetime_local` is derived from the canonical UTC timestamp and is safe for calendar-feature derivation.
5. Current weather columns are observations aligned to the same canonical hour. A later operational interpretation must state the assumed observation/reporting availability at forecast time; no observed `t+1` weather may be used unless it is explicitly replaced by a legitimate weather forecast product.
6. Any rolling statistic added later must be trailing only. Centered windows are prohibited because they include future observations.
7. Missing target values remain missing. They must be excluded from target scoring rather than imputed as ground truth.
8. Missing historical load/weather inputs may be retained for the robustness study, because those are precisely the failure conditions to be simulated and repaired later.

## Month-1 decision

Dataset v1.0 is a **base observational table**, not a model-ready supervised matrix. Feature engineering and chronological splitting remain separate steps so future information cannot leak into Month-1 preprocessing.
"""
    (outdir / "leakage_audit.md").write_text(text, encoding="utf-8")


def raw_manifest(root: Path, outdir: Path) -> pd.DataFrame:
    files = sorted([p for p in (root / "data/raw").rglob("*") if p.is_file() and p.name != ".gitkeep"])
    rows = []
    for path in files:
        rows.append({
            "relative_path": str(path.relative_to(root)).replace("\\", "/"),
            "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        })
    manifest = pd.DataFrame(rows)
    manifest.to_csv(outdir / "raw_file_manifest.csv", index=False)
    return manifest


def freeze_candidate(root: Path, df: pd.DataFrame, outdir: Path, demand_summary: dict, weather_summary: dict) -> dict:
    source = root / "data/processed/modeling_base.parquet"
    candidate = root / "data/processed/candidate_v1"
    candidate.mkdir(parents=True, exist_ok=True)
    dest = candidate / "modeling_base.parquet"
    shutil.copy2(source, dest)
    manifest = {
        "status": "CANDIDATE_V1_PENDING_REVIEW",
        "created_by": "scripts/finalize_month1.py",
        "source_relative_path": "data/processed/modeling_base.parquet",
        "candidate_relative_path": "data/processed/candidate_v1/modeling_base.parquet",
        "sha256": sha256_file(dest),
        "rows": int(len(df)),
        "columns": list(df.columns),
        "start_utc": df["datetime_utc"].min().isoformat(),
        "end_utc": df["datetime_utc"].max().isoformat(),
        "missing_demand_rows": int(df["demand_mwh"].isna().sum()),
        "demand_audit": demand_summary,
        "weather_audit": weather_summary,
    }
    _write_json(candidate / "dataset_manifest.json", manifest)
    _write_json(outdir / "candidate_v1_manifest.json", manifest)
    return manifest


def environment_manifest(outdir: Path) -> dict:
    packages = {}
    for name in ["pandas", "numpy", "matplotlib", "pyarrow", "sklearn"]:
        try:
            mod = __import__(name)
            packages[name] = getattr(mod, "__version__", "unknown")
        except Exception:
            packages[name] = None
    manifest = {
        "python": sys.version,
        "platform": platform.platform(),
        "packages": packages,
    }
    _write_json(outdir / "environment_manifest.json", manifest)
    return manifest


def write_summary_md(outdir: Path, df: pd.DataFrame, demand_summary: dict, weather_summary: dict, eda_summary: dict, anomalies: pd.DataFrame, raw_files: pd.DataFrame) -> None:
    worst = weather_summary.get("worst_variables", [])
    worst_lines = "\n".join(
        f"- `{r['variable']}`: {r['missing']} missing ({r['missing_pct']:.3f}%), longest run {r['longest_missing_run_hours']} h"
        for r in worst[:8]
    ) or "- none"
    reasons = demand_summary.get("missing_reason_counts", {})
    reason_lines = "\n".join(f"- `{k}`: {v}" for k, v in reasons.items()) or "- none"
    ac = eda_summary.get("autocorrelation", {})
    md = f"""# Month-1 Finalization Audit — Generated Results

This file summarizes **computed outputs** from the real local dataset. It is not a substitute for the narrative monthly progress report; it provides the quantitative evidence that report should cite.

## Integrated dataset

- Rows: **{len(df):,}**
- UTC coverage: **{df['datetime_utc'].min()} → {df['datetime_utc'].max()}**
- Columns: **{len(df.columns)}**
- Missing ERCOT demand targets: **{demand_summary['missing_demand_rows']:,} ({demand_summary['missing_demand_pct']:.4f}%)**
- Raw files hashed for reproducibility: **{len(raw_files):,}**

## Demand missingness classification

{reason_lines}

There are **{demand_summary['missing_run_count']}** contiguous missing-demand runs; the longest is **{demand_summary['longest_missing_run_hours']} h**. Missing target values are preserved rather than imputed.

## Weather quality

{worst_lines}

Significant weather gap runs (≥6 h): **{weather_summary['significant_gap_runs_ge_6h']}**. Largest weather-variable gap: **{weather_summary['largest_gap_hours']} h**.

## Exploratory results

- Mean hourly demand: **{eda_summary['demand_mean']:.2f} MWh for hour**
- Median hourly demand: **{eda_summary['demand_median']:.2f}**
- Observed demand range: **{eda_summary['demand_min']:.2f} – {eda_summary['demand_max']:.2f}**
- Mean four-station temperature vs demand Pearson correlation: **{eda_summary['mean_temp_demand_pearson']:.4f}**
- Spearman correlation: **{eda_summary['mean_temp_demand_spearman']:.4f}**
- Demand autocorrelation at 1 h: **{ac.get('1', float('nan')):.4f}**
- Demand autocorrelation at 24 h: **{ac.get('24', float('nan')):.4f}**
- Demand autocorrelation at 168 h: **{ac.get('168', float('nan')):.4f}**

### Winter Storm Uri case window

- Hours examined: **{eda_summary['uri']['hours']}**
- Peak observed demand in window: **{eda_summary['uri']['peak_demand']:.2f}**
- Minimum four-station mean temperature: **{eda_summary['uri']['min_mean_station_temp_c']:.2f} °C**

The demand observed during forced curtailment must not be interpreted as unconstrained consumer demand.

### Summer 2023 case window

- Peak observed demand: **{eda_summary['summer_2023']['peak_demand']:.2f}**
- Maximum four-station mean temperature: **{eda_summary['summer_2023']['max_mean_station_temp_c']:.2f} °C**
- Highest-demand local day in the case window: **{eda_summary['summer_2023']['top_peak_day']}**

## Anomaly register

The generated anomaly register contains **{len(anomalies)}** entries. It includes all missing-demand runs, weather gaps of at least six hours, and the historical coverage boundary.

## Dataset freeze status

`data/processed/candidate_v1/` has been created as a **candidate**, not yet declared final. Review these outputs before promoting it to `v1`.
"""
    (outdir / "SUMMARY.md").write_text(md, encoding="utf-8")


def zip_results(outdir: Path) -> Path:
    zip_path = outdir.parent / "month1_finalization_bundle.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(outdir.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(outdir.parent))
    return zip_path


def main() -> None:
    p = argparse.ArgumentParser(description="Execute final Month-1 QA, EDA, anomaly, leakage, and reproducibility audits on the real local dataset.")
    p.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root (default: current directory)")
    args = p.parse_args()
    root = args.root.resolve()
    outdir = root / "results/month1_finalization"
    if outdir.exists():
        shutil.rmtree(outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    print("[1/8] Loading and validating modeling_base.parquet ...")
    df = load_modeling_base(root)

    print("[2/8] Auditing EIA demand provenance and missing runs ...")
    demand_class, demand_runs, demand_summary = audit_demand(root, df, outdir)

    print("[3/8] Auditing raw NOAA station/hour coverage and missingness ...")
    weather_yearly, weather_runs, weather_missingness, weather_summary = audit_weather(root, df, outdir)

    print("[4/8] Running real-data exploratory analysis and case studies ...")
    eda_summary = run_eda(df, outdir)

    print("[5/8] Building anomaly register and leakage audit ...")
    anomalies = build_anomaly_register(demand_runs, weather_runs, df, outdir)
    write_leakage_audit(df, outdir)

    print("[6/8] Hashing raw source files and recording environment ...")
    raw_files = raw_manifest(root, outdir)
    environment_manifest(outdir)

    print("[7/8] Creating candidate Dataset v1.0 snapshot ...")
    freeze_candidate(root, df, outdir, demand_summary, weather_summary)

    print("[8/8] Writing quantitative summary and upload bundle ...")
    write_summary_md(outdir, df, demand_summary, weather_summary, eda_summary, anomalies, raw_files)
    bundle = zip_results(outdir)

    print()
    print("Month-1 finalization analysis completed.")
    print(f"Results: {outdir}")
    print(f"Upload bundle: {bundle}")
    print("IMPORTANT: candidate_v1 is intentionally marked PENDING_REVIEW. Upload the bundle for interpretation before promoting it to final v1.")


if __name__ == "__main__":
    main()
