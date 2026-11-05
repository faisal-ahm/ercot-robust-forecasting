import numpy as np
import pytest
from ercot_robust.features.dataset import build_supervised, feature_sets
from ercot_robust.modeling.models import make_model, encoded_feature_count


def test_ridge_scaler_uses_training_only(sample_frame, feature_settings):
    frame = build_supervised(sample_frame, feature_settings).query('eligible_clean')
    cols = feature_sets(feature_settings)['C']
    train, test = frame.iloc[:300], frame.iloc[300:].copy()
    pipeline = make_model('ridge', cols, {'alpha': 1.})
    pipeline.fit(train[cols], train.y_true)
    scaler = pipeline.named_steps['preprocess'].named_transformers_['numerical']
    before = scaler.mean_.copy()
    test.loc[:, 'demand_lag_1'] = 1e12
    pipeline.predict(test[cols])
    np.testing.assert_equal(before, scaler.mean_)
    assert encoded_feature_count(cols) == 60


@pytest.mark.parametrize('name,params', [('random_forest', dict(n_estimators=4, max_depth=3, min_samples_leaf=5)), ('hist_gradient_boosting', dict(max_iter=4, max_leaf_nodes=5, categorical_features=None))])
def test_seeded_models_repeat(sample_frame, feature_settings, name, params):
    frame = build_supervised(sample_frame, feature_settings).query('eligible_clean')
    cols = feature_sets(feature_settings)['A']
    models = [make_model(name, cols, params, workers=1) for _ in range(2)]
    for model in models:
        model.fit(frame.iloc[:300][cols], frame.iloc[:300].y_true)
    np.testing.assert_allclose(models[0].predict(frame.iloc[300:][cols]), models[1].predict(frame.iloc[300:][cols]), rtol=0, atol=0)


def test_random_internal_validation_disabled():
    with pytest.raises(ValueError, match='early-stopping'):
        make_model('hist_gradient_boosting', ['demand_lag_1'], {'early_stopping': True})
