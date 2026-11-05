import numpy as np
import pandas as pd
import pytest
from ercot_robust.features.calendar import calendar_features
from ercot_robust.features.demand import demand_features
from ercot_robust.features.weather import weather_features, SOURCE_WEATHER_COLUMNS
from ercot_robust.features.dataset import build_supervised, feature_sets


def test_lags_and_shifted_rolling():
    y = pd.Series(np.arange(200, dtype=float))
    x = demand_features(y)
    assert x.loc[168, 'demand_lag_168'] == 0
    assert x.loc[168, 'demand_lag_1'] == 167
    assert x.loc[168, 'demand_mean_24'] == np.mean(np.arange(144, 168))
    assert x.loc[168, 'demand_std_24'] == pytest.approx(np.std(np.arange(144, 168), ddof=0))
    assert x.loc[168, 'demand_change_1h'] == 1
    assert pd.isna(x.loc[167, 'demand_mean_168'])


def test_missing_history_propagates_without_compression():
    y = pd.Series(np.arange(400, dtype=float))
    y.iloc[200] = np.nan
    x = demand_features(y)
    assert pd.isna(x.loc[201, 'demand_lag_1'])
    assert x.loc[202, 'demand_lag_1'] == 201
    assert pd.isna(x.loc[368, 'demand_mean_168'])
    assert np.isfinite(x.loc[369, 'demand_mean_168'])


def test_calendar_dst_and_year_boundary():
    times = pd.Series(pd.to_datetime(['2020-03-08T07:00Z', '2020-03-08T08:00Z', '2020-11-01T06:00Z', '2020-11-01T07:00Z', '2021-01-01T00:00Z']))
    c = calendar_features(times)
    assert c.target_hour.tolist() == [1, 3, 1, 1, 18]
    assert c.target_month.tolist()[-1] == 12
    assert c.is_weekend.tolist()[:4] == [True] * 4


def test_weather_completed_bucket_and_strict_mean(sample_frame):
    x = weather_features(sample_frame)
    assert x.loc[20, 'dfw_temp_c_available'] == sample_frame.loc[18, 'dfw_temp_c']
    assert x.loc[20, 'mean_temperature_c'] == pytest.approx(sample_frame.loc[18, [c for c in SOURCE_WEATHER_COLUMNS if c.endswith('temp_c')]].mean())
    sample_frame.loc[18, 'austin_temp_c'] = np.nan
    assert pd.isna(weather_features(sample_frame).loc[20, 'mean_temperature_c'])


def test_weather_hinges(sample_frame):
    for col in [c for c in SOURCE_WEATHER_COLUMNS if c.endswith('temp_c')]:
        sample_frame[col] = 10.
    x = weather_features(sample_frame)
    assert x.loc[20, 'heating_degree_c'] == 8
    assert x.loc[20, 'cooling_degree_c'] == 0


def test_report_within_origin_hour_unavailable(sample_frame, feature_settings):
    # A report at 12:53 belongs to bucket 12:00, which closes at 13:00.
    sample_frame.loc[12, 'dfw_temp_c'] = 99.
    x = build_supervised(sample_frame, feature_settings)
    assert x.loc[13, 'origin_time'].hour == 12
    assert x.loc[13, 'dfw_temp_c_available'] != 99.
    assert x.loc[14, 'dfw_temp_c_available'] == 99.


def test_future_perturbation_invariance(sample_frame, feature_settings):
    expected = build_supervised(sample_frame, feature_settings)
    altered = sample_frame.copy()
    altered.loc[500:, 'demand_mwh'] = 999999.
    altered.loc[499:, SOURCE_WEATHER_COLUMNS] = 999999.
    actual = build_supervised(altered, feature_settings)
    columns = list(dict.fromkeys(c for group in feature_sets(feature_settings).values() for c in group))
    pd.testing.assert_frame_equal(expected.loc[:500, columns], actual.loc[:500, columns])


def test_prefix_invariance(sample_frame, feature_settings):
    a = build_supervised(sample_frame, feature_settings)
    b = build_supervised(sample_frame.iloc[:500], feature_settings)
    pd.testing.assert_frame_equal(a.iloc[:500], b)


def test_reject_current_weather(sample_frame):
    with pytest.raises(ValueError, match='completed-bucket'):
        weather_features(sample_frame, bucket_lag=1)
