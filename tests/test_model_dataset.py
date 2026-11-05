import numpy as np
import pytest
from ercot_robust.features.dataset import assert_hourly_frame, build_supervised, feature_sets, model_matrix, cohort_summary, load_frozen
from ercot_robust.modeling.benchmark import read_config


@pytest.mark.parametrize('fault', ['duplicate', 'gap', 'unordered', 'naive', 'subhour'])
def test_reject_invalid_time_grid(sample_frame, fault):
    x = sample_frame.copy()
    if fault == 'duplicate':
        x.loc[2, 'datetime_utc'] = x.loc[1, 'datetime_utc']
    if fault == 'gap':
        x = x.drop(index=2)
    if fault == 'unordered':
        x = x.iloc[::-1]
    if fault == 'naive':
        x['datetime_utc'] = x.datetime_utc.dt.tz_localize(None)
    if fault == 'subhour':
        x['datetime_utc'] += __import__('pandas').Timedelta(minutes=1)
    with pytest.raises(ValueError):
        assert_hourly_frame(x)


def test_missing_target_is_preserved(sample_frame, feature_settings):
    sample_frame.loc[300, 'demand_mwh'] = np.nan
    x = build_supervised(sample_frame, feature_settings)
    assert len(x) == len(sample_frame)
    assert np.isnan(x.loc[300, 'y_true'])
    assert not x.loc[300, 'eligible_clean']
    assert not x.loc[301, 'eligible_clean']
    assert x.loc[302, 'demand_lag_1'] == sample_frame.loc[301, 'demand_mwh']


def test_union_cohort_for_all_feature_sets(sample_frame, feature_settings):
    sample_frame.loc[400, 'austin_wind_speed_ms'] = np.nan
    x = build_supervised(sample_frame, feature_settings)
    assert not x.loc[402, 'eligible_clean']
    for cols in feature_sets(feature_settings).values():
        matrix = model_matrix(x.loc[x.eligible_clean], cols, feature_settings)
        assert len(matrix) == x.eligible_clean.sum()
        assert np.isfinite(matrix).all().all()


@pytest.mark.parametrize('column', ['y_true', 'target_time', 'eligible_clean', 'season'])
def test_target_and_diagnostics_not_model_inputs(sample_frame, feature_settings, column):
    x = build_supervised(sample_frame, feature_settings)
    with pytest.raises(ValueError, match='allowlist'):
        model_matrix(x.loc[x.eligible_clean], [column], feature_settings)


def test_exclusion_accounting(sample_frame, feature_settings):
    x = build_supervised(sample_frame, feature_settings)
    totals = cohort_summary(x).iloc[0]
    assert totals.grid_rows == totals.eligible_rows + totals.excluded_union
    assert totals.excluded_warmup == 168


def test_frozen_checksum(mini_project):
    config = read_config(mini_project, 'configs/month2.yaml')
    assert len(load_frozen(mini_project, config['dataset'])) == 960
    with (mini_project / config['dataset']['path']).open('ab') as handle:
        handle.write(b'x')
    with pytest.raises(ValueError, match='checksum'):
        load_frozen(mini_project, config['dataset'])
