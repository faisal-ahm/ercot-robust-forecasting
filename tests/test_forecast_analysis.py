import numpy as np
import pandas as pd
from ercot_robust.analysis.forecasting import residual_autocorrelation, attach_context, slice_metrics
from ercot_robust.modeling.benchmark import summarize_predictions, prediction_frame
from ercot_robust.features.dataset import build_supervised


def test_residual_lags_use_elapsed_hours_and_do_not_cross_folds():
    times = pd.to_datetime(['2020-01-01T00:00Z', '2020-01-01T01:00Z', '2020-01-01T03:00Z', '2020-01-01T04:00Z', '2020-01-01T05:00Z'])
    frame = pd.DataFrame(dict(target_time=times, residual=[1., 2., 8., 9., 10.], fold=['V1', 'V1', 'V1', 'V2', 'V2']))
    row = residual_autocorrelation(frame, 1)
    assert row['paired_hours'] == 2
    np.testing.assert_allclose(row['residual_autocorrelation'], 1.)


def test_pooled_rmse_uses_all_squared_errors():
    times = pd.to_datetime(['2020-12-31T23:00Z', '2021-01-01T00:00Z'])
    frame = pd.DataFrame(dict(target_time=times, y_true=[10., 10.], y_pred=[10., 14.], phase='holdout', model='persistence', feature_set='baseline', high_demand_threshold=5.))
    scores = summarize_predictions(frame)
    pooled = scores.loc[scores.period.eq('pooled')].iloc[0]
    assert pooled.rmse == np.sqrt(8)
    assert pooled.rmse != scores.loc[~scores.period.eq('pooled'), 'rmse'].mean()


def test_slice_counts_reconcile(sample_frame, feature_settings):
    frame = build_supervised(sample_frame, feature_settings).query('eligible_clean')
    predictions = prediction_frame(frame, frame.y_true + 2, 'persistence', 'baseline', 'V1', 'validation', dict(high_demand_threshold=44000, cold_threshold=14, hot_threshold=22))
    rows = slice_metrics(attach_context(predictions, frame))
    for kind in ['hour', 'season', 'day_type', 'temperature', 'demand']:
        selected = rows.loc[rows.period.eq('pooled') & rows.slice_type.eq(kind)]
        assert selected.n.sum() == len(frame)
        np.testing.assert_allclose(selected.mae, 2.)
