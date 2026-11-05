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


def test_pre2019_bulk_preserves_nulls_and_orders_hours(tmp_path):
    import json
    import zipfile
    from ercot_robust.acquisition.eia import iter_pre2019_records
    path = tmp_path / 'EBA-pre2019.zip'
    series = {'series_id': 'EBA.ERCO-ALL.D.H', 'units': 'megawatthours', 'data': [['20181231T23Z', 10], ['20181231T22Z', None], ['20181231T21Z', 8]]}
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('EBA.txt', json.dumps(series) + '\n')
    rows = list(iter_pre2019_records(path, '2018-12-31T21', '2018-12-31T23'))
    assert [r['period'] for r in rows] == ['2018-12-31T21', '2018-12-31T22', '2018-12-31T23']
    assert [r['value'] for r in rows] == [8, None, 10]


def test_acquisition_2019_boundary_without_network(tmp_path, monkeypatch):
    import json
    from ercot_robust.acquisition import eia
    (tmp_path / 'EBA-pre2019.zip').write_bytes(b'fixture')
    calls = []
    def legacy(path, start, end):
        calls.append(('bulk', start, end))
        return [{'period': '2018-12-31T23', 'value': 10}]
    def recent(start, end, **kwargs):
        calls.append(('api', start, end))
        return [{'period': '2019-01-01T00', 'value': 11}]
    monkeypatch.setattr(eia, 'iter_pre2019_records', legacy)
    monkeypatch.setattr(eia, 'iter_records', recent)
    path = eia.download_api('2018-12-31T23', '2019-01-01T00', tmp_path / 'demand.jsonl')
    assert calls == [('bulk', '2018-12-31T23', '2018-12-31T23'), ('api', '2019-01-01T00', '2019-01-01T00')]
    assert [json.loads(line)['value'] for line in path.read_text().splitlines()] == [10, 11]
