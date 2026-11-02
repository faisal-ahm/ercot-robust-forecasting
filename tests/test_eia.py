import pandas as pd
import pytest

from ercot_robust.acquisition.eia import build_params
from ercot_robust.preprocessing.eia import (
    normalize_eia_demand,
    assert_unique_hourly_index,
    complete_hourly_grid,
)
from ercot_robust.quality.audit import coverage_report


def test_eia_params_are_erco_actual_demand():
    params = build_params("2015-07-01T00", "2015-07-02T00", offset=0, length=100)
    assert ("facets[respondent][]", "ERCO") in params
    assert ("facets[type][]", "D") in params
    assert ("frequency", "hourly") in params


def test_normalize_filters_sort_and_numeric_conversion():
    raw = pd.DataFrame([
        {"period": "2015-07-01T08", "respondent": "ERCO", "type": "D", "value": "33638"},
        {"period": "2015-07-01T06", "respondent": "ERCO", "type": "D", "value": "37456"},
        {"period": "2015-07-01T07", "respondent": "OTHER", "type": "D", "value": "1"},
        {"period": "2015-07-01T07", "respondent": "ERCO", "type": "D", "value": "35119"},
    ])
    out = normalize_eia_demand(raw)
    assert out["demand_mwh"].tolist() == [37456, 35119, 33638]
    assert pd.api.types.is_datetime64_any_dtype(out["datetime_utc"])
    assert str(out["datetime_utc"].dt.tz) == "UTC"
    assert_unique_hourly_index(out)


def test_conflicting_duplicate_timestamp_is_rejected():
    raw = pd.DataFrame([
        {"period": "2015-07-01T06", "respondent": "ERCO", "type": "D", "value": "37456"},
        {"period": "2015-07-01T06", "respondent": "ERCO", "type": "D", "value": "37457"},
    ])
    out = normalize_eia_demand(raw)
    with pytest.raises(ValueError, match="Conflicting duplicate"):
        assert_unique_hourly_index(out)


def test_coverage_finds_gap():
    df = pd.DataFrame({
        "datetime_utc": pd.to_datetime(["2020-01-01T00Z", "2020-01-01T02Z"]),
        "demand_mwh": [1, 2],
    })
    rep = coverage_report(df, value_col="demand_mwh")
    assert rep["expected_hours_between_endpoints"] == 3
    assert rep["missing_timestamp_hours"] == 1


def test_complete_hourly_grid_inserts_gap_without_imputing_target():
    df = pd.DataFrame({
        "datetime_utc": pd.to_datetime(["2021-11-07T05Z", "2021-11-07T07Z"]),
        "demand_mwh": [35000.0, 36000.0],
    })
    out = complete_hourly_grid(df)
    assert len(out) == 3
    assert out.loc[1, "datetime_utc"] == pd.Timestamp("2021-11-07T06:00:00Z")
    assert pd.isna(out.loc[1, "demand_mwh"])
