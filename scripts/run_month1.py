from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

import pandas as pd

from ercot_robust.acquisition.eia import download_api
from ercot_robust.acquisition.noaa import STATIONS, download_station_year
from ercot_robust.preprocessing.eia import (
    load_jsonl,
    normalize_eia_demand,
    assert_unique_hourly_index,
    complete_hourly_grid,
)
from ercot_robust.preprocessing.noaa import load_station_csv, aggregate_station_to_hour
from ercot_robust.preprocessing.merge import merge_weather, merge_demand_weather
from ercot_robust.preprocessing.time_alignment import add_central_local_time
from ercot_robust.quality.audit import coverage_report, variable_missingness, demand_anomaly_flags
from ercot_robust.analysis.eda import basic_demand_summary, autocorrelation_table, save_demand_timeseries
from ercot_robust.utils.manifest import write_manifest

DEFAULT_START = "2015-07-01T00"
DEFAULT_END = "2025-12-31T23"


def _years(start: str, end: str) -> range:
    return range(int(start[:4]), int(end[:4]) + 1)


def acquire(root: Path, start: str, end: str, *, force: bool = False) -> None:
    """Acquire official EIA and NOAA source files without modifying them in place."""
    eia_dir = root / "data/raw/eia"
    noaa_dir = root / "data/raw/noaa"
    eia_dir.mkdir(parents=True, exist_ok=True)
    noaa_dir.mkdir(parents=True, exist_ok=True)

    eia_path = eia_dir / "erco_demand.jsonl"
    if force or not eia_path.exists():
        print(f"Downloading EIA ERCO demand {start} through {end} ...")
        download_api(start, end, eia_path)
    else:
        print(f"Using existing {eia_path}")

    noaa_files: list[Path] = []
    for key, station_id in STATIONS.items():
        for year in _years(start, end):
            p = noaa_dir / f"LCD_{station_id}_{year}.csv"
            noaa_files.append(p)
            if force or not p.exists():
                print(f"Downloading NOAA {key} {station_id} {year} ...")
                download_station_year(station_id, year, p)

    write_manifest(
        eia_dir / "manifest.json",
        source="U.S. EIA Form EIA-930 API v2; respondent=ERCO; type=D",
        files=[eia_path],
        metadata={"start": start, "end": end},
    )
    write_manifest(
        noaa_dir / "manifest.json",
        source="NOAA/NCEI LCDv2 station-year CSV",
        files=[p for p in noaa_files if p.exists()],
        metadata={"stations": STATIONS, "years": list(_years(start, end))},
    )


def process(root: Path) -> Path:
    eia_path = root / "data/raw/eia/erco_demand.jsonl"
    if not eia_path.exists():
        raise SystemExit("Raw EIA file is absent. Run with --acquire or place the official file at data/raw/eia/erco_demand.jsonl.")

    demand = normalize_eia_demand(load_jsonl(eia_path))
    assert_unique_hourly_index(demand)
    demand = complete_hourly_grid(demand)

    frames = []
    for key, station_id in STATIONS.items():
        files = sorted((root / "data/raw/noaa").glob(f"LCD_{station_id}_*.csv"))
        if not files:
            raise SystemExit(f"No NOAA files found for {station_id}. Run with --acquire or place station-year CSVs under data/raw/noaa/.")
        raw = pd.concat([load_station_csv(f, station_key=key) for f in files], ignore_index=True)
        frames.append(aggregate_station_to_hour(raw, station_key=key))

    weather = merge_weather(frames)
    merged = add_central_local_time(merge_demand_weather(demand, weather))

    processed = root / "data/processed"
    results = root / "results"
    figures = results / "figures"
    processed.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)

    out = processed / "modeling_base.parquet"
    merged.to_parquet(out, index=False)

    pd.DataFrame([coverage_report(demand, value_col="demand_mwh")]).to_csv(results / "eia_coverage.csv", index=False)
    weather_cols = [c for c in weather.columns if c != "datetime_utc"]
    variable_missingness(weather, weather_cols).to_csv(results / "weather_missingness.csv", index=False)
    demand_anomaly_flags(demand).to_csv(results / "demand_flagged.csv", index=False)
    basic_demand_summary(demand).to_csv(results / "demand_yearly_summary.csv")
    autocorrelation_table(demand).to_csv(results / "demand_autocorrelation.csv", index=False)
    save_demand_timeseries(demand, figures / "demand_timeseries.png")

    print(f"Wrote {out} with {len(merged):,} rows")
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Acquire and/or execute the Month-1 ERCOT/NOAA data pipeline.")
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument("--acquire", action="store_true", help="Download official EIA and NOAA source files before processing.")
    p.add_argument("--force", action="store_true", help="Redownload raw files when used with --acquire.")
    p.add_argument("--start", default=DEFAULT_START, help="EIA start timestamp (default: 2015-07-01T00).")
    p.add_argument("--end", default=DEFAULT_END, help="EIA end timestamp (default: 2025-12-31T23).")
    args = p.parse_args()

    if args.acquire:
        acquire(args.root, args.start, args.end, force=args.force)
    process(args.root)


if __name__ == "__main__":
    main()
