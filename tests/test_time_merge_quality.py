import pandas as pd

from ercot_robust.preprocessing.time_alignment import add_central_local_time, expected_hours
from ercot_robust.preprocessing.merge import merge_weather, merge_demand_weather
from ercot_robust.quality.audit import missing_runs, variable_missingness


def test_utc_to_chicago_handles_dst_without_fixed_offset():
    df = pd.DataFrame({"datetime_utc": pd.to_datetime([
        "2021-03-14T07:00:00Z",  # 01:00 CST
        "2021-03-14T08:00:00Z",  # 03:00 CDT; 02:00 local does not exist
        "2021-11-07T06:00:00Z",  # 01:00 CDT
        "2021-11-07T07:00:00Z",  # 01:00 CST; repeated local clock hour
    ])})
    out = add_central_local_time(df)
    local = [x.strftime("%Y-%m-%d %H:%M %z") for x in out["datetime_local"]]
    assert local[0].endswith("01:00 -0600")
    assert local[1].endswith("03:00 -0500")
    assert local[2].endswith("01:00 -0500")
    assert local[3].endswith("01:00 -0600")


def test_expected_hours_inclusive():
    assert expected_hours("2020-01-01T00:00:00Z", "2020-01-01T23:00:00Z") == 24


def test_merge_is_one_to_one():
    ts = pd.to_datetime(["2020-01-01T00Z", "2020-01-01T01Z"])
    d = pd.DataFrame({"datetime_utc": ts, "demand_mwh": [10, 11]})
    w1 = pd.DataFrame({"datetime_utc": ts, "dfw_temp_c": [10.0, 11.0]})
    w2 = pd.DataFrame({"datetime_utc": ts, "houston_temp_c": [12.0, 13.0]})
    weather = merge_weather([w1, w2])
    merged = merge_demand_weather(d, weather)
    assert len(merged) == 2
    assert merged.columns.tolist() == ["datetime_utc", "demand_mwh", "dfw_temp_c", "houston_temp_c"]


def test_missing_run_lengths():
    m = pd.Series([False, True, True, False, True, True, True, False])
    r = missing_runs(m)
    assert r["length"].tolist() == [2, 3]
    df = pd.DataFrame({"x": [1, None, None, 2, None, None, None, 3]})
    q = variable_missingness(df, ["x"])
    assert q.loc[0, "longest_missing_run"] == 3
