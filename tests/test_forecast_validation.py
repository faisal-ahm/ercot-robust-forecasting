import pandas as pd
import pytest
import yaml
from pathlib import Path
from ercot_robust.features.dataset import build_supervised
from ercot_robust.modeling.validation import validation_folds, split_fold, Fold


def test_september_validation_boundaries():
    config = yaml.safe_load((Path(__file__).parents[1] / 'configs/month1.yaml').read_text())
    folds = validation_folds(config['validation'])
    assert [f.start.year for f in folds] == [2019, 2020, 2021, 2022]
    assert len(pd.date_range(folds[1].start, folds[1].end, freq='h')) == 8784


def test_history_crosses_boundary_without_future_leakage(sample_frame, feature_settings):
    frame = build_supervised(sample_frame, feature_settings)
    fold = Fold('V1', frame.target_time.iloc[500], frame.target_time.iloc[700])
    train, valid = split_fold(frame, fold)
    assert train.target_time.max() == valid.origin_time.min()
    assert valid.iloc[0].demand_lag_1 == train.iloc[-1].y_true
    assert valid.iloc[1].demand_lag_1 == valid.iloc[0].y_true


@pytest.mark.parametrize('kind', ['overlap', 'holdout', 'reversed'])
def test_invalid_boundaries(kind):
    config = dict(development_end='2022-12-31T23:00Z', locked_holdout_start='2023-01-01T00:00Z', locked_holdout_end='2025-12-31T23:00Z', rolling_validation_years=[2019, 2020, 2021, 2022])
    if kind == 'overlap':
        config['rolling_validation_years'] = [2020, 2020]
    if kind == 'holdout':
        config['development_end'] = '2023-02-01T00:00Z'
    if kind == 'reversed':
        config['rolling_validation_years'] = [2020, 2019]
    with pytest.raises(ValueError):
        validation_folds(config)
