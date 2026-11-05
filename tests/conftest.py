from pathlib import Path
import hashlib
import numpy as np
import pandas as pd
import pytest
import yaml
from threadpoolctl import threadpool_limits
from ercot_robust.features.weather import SOURCE_WEATHER_COLUMNS


@pytest.fixture(autouse=True)
def bounded_threads():
    with threadpool_limits(limits=1):
        yield


@pytest.fixture
def feature_settings():
    return dict(demand_lags=[1, 2, 3, 24, 48, 168], rolling_windows=[24, 168], weather_bucket_lag=2, temperature_hinge_c=18.0)


@pytest.fixture
def sample_frame():
    n = 960
    t = np.arange(n)
    dates = pd.date_range('2020-01-01', periods=n, freq='h', tz='UTC')
    frame = pd.DataFrame({'datetime_utc': dates, 'demand_mwh': 40000 + 3000 * np.sin(t / 24 * 2 * np.pi) + 4 * t, 'datetime_local': dates.tz_convert('America/Chicago')})
    for i, col in enumerate(SOURCE_WEATHER_COLUMNS):
        frame[col] = 18 + i / 10 + 5 * np.sin(t / 24 * 2 * np.pi)
    return frame


@pytest.fixture
def mini_project(tmp_path, sample_frame, feature_settings):
    (tmp_path / 'configs').mkdir()
    (tmp_path / 'data').mkdir()
    frame = sample_frame.copy()
    frame.loc[190, 'demand_mwh'] = np.nan
    dataset_path = tmp_path / 'data/base.parquet'
    frame.to_parquet(dataset_path, index=False)
    validation = dict(development_end='2020-01-30T23:00Z', locked_holdout_start='2020-01-31T00:00Z', locked_holdout_end='2020-02-09T23:00Z', folds=[dict(name='V1', start='2020-01-20T00:00Z', end='2020-01-24T23:00Z'), dict(name='V2', start='2020-01-25T00:00Z', end='2020-01-30T23:00Z')])
    (tmp_path / 'configs/base.yaml').write_text(yaml.safe_dump(dict(project=dict(forecast_horizon_hours=1), validation=validation)))
    config = dict(base_config='configs/base.yaml', dataset=dict(path='data/base.parquet', sha256=hashlib.sha256(dataset_path.read_bytes()).hexdigest(), rows=len(frame), columns=len(frame.columns), start=str(frame.datetime_utc.iloc[0]), end=str(frame.datetime_utc.iloc[-1]), missing_demand=1), features=feature_settings, benchmark=dict(seed=42, workers=1, selection_tolerance=.01, reference_features='C', family_sets=['A', 'B', 'C', 'D'], ablation_sets=['E', 'F', 'G'], high_demand_quantile=.95, temperature_quantiles=[.05, .95], output='results/month2_benchmark', processed='data/month2.parquet'), models=dict(ridge=dict(fixed={}, grid=dict(alpha=[1.])), random_forest=dict(fixed=dict(n_estimators=3, max_features=1., bootstrap=True), grid=dict(max_depth=[3], min_samples_leaf=[5])), hist_gradient_boosting=dict(fixed=dict(learning_rate=.05, min_samples_leaf=20, l2_regularization=1., early_stopping=False, categorical_features=None), grid=dict(max_iter=[3], max_leaf_nodes=[5]))))
    (tmp_path / 'configs/month2.yaml').write_text(yaml.safe_dump(config))
    return tmp_path
