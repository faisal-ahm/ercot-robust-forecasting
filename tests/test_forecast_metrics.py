import numpy as np
import pandas as pd
import pytest
from ercot_robust.modeling.metrics import regression_metrics, daily_peak_metrics, add_baseline_improvements
from ercot_robust.modeling.baselines import predict_baseline, BASELINE_LAGS
from ercot_robust.features.dataset import build_supervised


def test_baselines(sample_frame, feature_settings):
    x = build_supervised(sample_frame, feature_settings)
    for name, lag in BASELINE_LAGS.items():
        np.testing.assert_equal(predict_baseline(x, name), sample_frame.demand_mwh.shift(lag).to_numpy())


def test_known_metrics():
    m = regression_metrics([10, 20, 40], [12, 16, 44])
    assert m['mae'] == pytest.approx(10 / 3)
    assert m['rmse'] == pytest.approx(np.sqrt(12))
    assert m['mape_pct'] == pytest.approx(100 / 6)
    assert m['mean_signed_error'] == pytest.approx(2 / 3)
    assert m['p95_absolute_error'] == 4


@pytest.mark.parametrize('targets', [[0, 1], [-1, 1]])
def test_mape_undefined(targets):
    assert np.isnan(regression_metrics(targets, [1, 2])['mape_pct'])


def test_nonfinite_and_mismatched_are_errors():
    with pytest.raises(ValueError):
        regression_metrics([1, np.nan], [1, 2])
    with pytest.raises(ValueError):
        regression_metrics([1, 2], [1])
    assert regression_metrics([], [])['n'] == 0


@pytest.mark.parametrize('date,hours', [('2020-03-08', 23), ('2020-11-01', 25), ('2020-05-02', 24)])
def test_complete_local_days_and_dst(date, hours):
    start = pd.Timestamp(date, tz='America/Chicago')
    ts = pd.date_range(start, start + pd.DateOffset(days=1), freq='h', inclusive='left').tz_convert('UTC')
    assert len(ts) == hours
    assert daily_peak_metrics(ts, np.arange(hours), np.arange(hours) + 2)['daily_peak_mae'] == 2
    assert daily_peak_metrics(ts[:-1], np.arange(hours - 1), np.arange(hours - 1))['complete_local_days'] == 0


def test_improvements_use_same_population():
    rows = pd.DataFrame({'period': ['all'] * 4, 'model': [*BASELINE_LAGS, 'ridge'], 'mae': [10., 20., 40., 5.]})
    scores = add_baseline_improvements(rows, ['period'])
    row = scores.loc[scores.model.eq('ridge')].iloc[0]
    assert row.improvement_vs_persistence_pct == 50
    assert row.improvement_vs_seasonal_naive_daily_pct == 75
    assert row.improvement_vs_seasonal_naive_weekly_pct == 87.5
