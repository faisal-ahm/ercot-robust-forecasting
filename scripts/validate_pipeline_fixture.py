from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from ercot_robust.preprocessing.eia import load_jsonl, normalize_eia_demand, assert_unique_hourly_index, complete_hourly_grid
from ercot_robust.preprocessing.noaa import load_station_csv, aggregate_station_to_hour
from ercot_robust.preprocessing.merge import merge_weather, merge_demand_weather
from ercot_robust.preprocessing.time_alignment import add_central_local_time
from ercot_robust.quality.audit import coverage_report, variable_missingness, demand_anomaly_flags
from ercot_robust.analysis.eda import basic_demand_summary, autocorrelation_table, save_demand_timeseries

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "data/test_fixtures"
OUT = ROOT / "results/fixture_validation"


def create_fixture() -> None:
    FIX.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)
    ts = pd.date_range("2021-03-10T00:00:00Z", periods=240, freq="h")
    hour = ts.hour.to_numpy()
    trend = np.arange(len(ts)) * 2.0
    demand = 45000 + 6000 * np.sin(2*np.pi*(hour-15)/24) + trend + rng.normal(0, 250, len(ts))
    # Insert one explicit missing hour to exercise coverage logic.
    eia_rows = []
    for i,(t,v) in enumerate(zip(ts,demand)):
        if i == 77:
            continue
        eia_rows.append({"period": t.strftime("%Y-%m-%dT%H"), "respondent": "ERCO", "type": "D", "value": f"{v:.3f}"})
    with (FIX / "eia_fixture.jsonl").open("w", encoding="utf-8") as fh:
        for row in eia_rows:
            fh.write(json.dumps(row) + "\n")

    stations = {
        "dfw": ("USW00003927", 0.0),
        "houston": ("USW00012960", 1.7),
        "austin": ("USW00013958", 1.0),
        "san_antonio": ("USW00012921", 1.3),
    }
    for key,(sid,offset) in stations.items():
        rows=[]
        for i,t in enumerate(ts):
            # Use :53 observations to validate within-hour flooring.
            obs=t+pd.Timedelta(minutes=53)
            temp=18+9*np.sin(2*np.pi*(t.hour-14)/24)+offset
            dew=temp-7
            rh=55-8*np.sin(2*np.pi*(t.hour-14)/24)
            wind=3+0.8*np.cos(2*np.pi*t.hour/24)
            # Controlled source-style missingness in one station only.
            temp_cell="" if (key=="austin" and 120 <= i < 124) else f"{temp:.1f}"
            rows.append({
                "STATION": sid,
                "DATE": obs.strftime("%Y-%m-%dT%H:%M:%S"),
                "HourlyDryBulbTemperature": temp_cell,
                "HourlyDewPointTemperature": f"{dew:.1f}",
                "HourlyRelativeHumidity": f"{rh:.0f}",
                "HourlyWindSpeed": f"{wind:.1f}",
            })
        pd.DataFrame(rows).to_csv(FIX/f"LCD_{sid}_fixture.csv", index=False)


def run() -> None:
    create_fixture()
    OUT.mkdir(parents=True, exist_ok=True)
    demand=normalize_eia_demand(load_jsonl(FIX/"eia_fixture.jsonl"))
    assert_unique_hourly_index(demand)
    demand=complete_hourly_grid(demand)
    station_frames=[]
    for key,sid in [("dfw","USW00003927"),("houston","USW00012960"),("austin","USW00013958"),("san_antonio","USW00012921")]:
        raw=load_station_csv(FIX/f"LCD_{sid}_fixture.csv", station_key=key)
        station_frames.append(aggregate_station_to_hour(raw, station_key=key))
    weather=merge_weather(station_frames)
    merged=add_central_local_time(merge_demand_weather(demand, weather))
    assert len(demand) == len(weather) == len(merged) == 240
    assert demand.demand_mwh.isna().sum() == 1
    assert merged.datetime_utc.is_unique
    assert merged.datetime_utc.diff().iloc[1:].eq(pd.Timedelta(hours=1)).all()
    assert merged.austin_temp_c.isna().sum() == 4
    assert pd.isna(merged.loc[77, "demand_mwh"])

    pd.DataFrame([coverage_report(demand, value_col="demand_mwh")]).to_csv(OUT/"eia_coverage.csv", index=False)
    cols=[c for c in weather if c != "datetime_utc"]
    variable_missingness(weather, cols).to_csv(OUT/"weather_missingness.csv", index=False)
    demand_anomaly_flags(demand).to_csv(OUT/"demand_flagged.csv", index=False)
    basic_demand_summary(demand).to_csv(OUT/"demand_summary.csv")
    autocorrelation_table(demand).to_csv(OUT/"autocorrelation.csv", index=False)
    merged.to_csv(OUT/"merged_fixture.csv", index=False)
    save_demand_timeseries(demand, OUT/"demand_timeseries.png", title="Synthetic fixture — pipeline validation only")

    print("fixture rows demand", len(demand))
    print("fixture rows weather", len(weather))
    print("fixture rows merged", len(merged))
    print("demand coverage", coverage_report(demand, value_col="demand_mwh"))
    print(variable_missingness(weather, ["austin_temp_c"]).to_string(index=False))


if __name__ == "__main__":
    run()
