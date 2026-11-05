import hashlib
import pandas as pd
import pytest
import yaml
from ercot_robust.modeling.benchmark import Benchmark, validate_matched_predictions


def test_end_to_end_frozen_selection_and_reproducibility(mini_project):
    b = Benchmark(mini_project)
    original_hash = hashlib.sha256((mini_project / 'data/base.parquet').read_bytes()).hexdigest()
    with pytest.raises(FileNotFoundError):
        b.holdout()
    b.validate()
    spec = b.freeze()
    assert spec['reference_model'] in spec['models']
    b.holdout()
    from ercot_robust.analysis.forecasting import analyze_benchmark
    report = mini_project / 'reports/monthly/2026-10_progress_report.tex'
    report.parent.mkdir(parents=True)
    report.write_text('% BEGIN GENERATED TABLES\n% END GENERATED TABLES\n')
    analyze_benchmark(b)
    assert 'ReferenceMAE' in report.read_text()
    assert len(list((b.output / 'figures').glob('*.png'))) == 6
    assert (b.output / 'slice_metrics.csv').is_file()
    b.verify()
    predictions = pd.read_parquet(b.output / 'predictions_holdout.parquet')
    assert predictions.model.nunique() == 6
    assert predictions.groupby('model').size().nunique() == 1
    validate_matched_predictions(predictions)
    assert hashlib.sha256((mini_project / 'data/base.parquet').read_bytes()).hexdigest() == original_hash
    with pytest.raises(ValueError, match='frozen'):
        b.validate()
    with (b.output / 'feature_comparison.csv').open('a') as handle:
        handle.write('\n')
    with pytest.raises(ValueError, match='artifact changed'):
        b.load_spec()


def test_selection_rejects_stale_config(mini_project):
    b = Benchmark(mini_project)
    b.validate()
    path = mini_project / 'configs/month2.yaml'
    config = yaml.safe_load(path.read_text())
    config['benchmark']['seed'] = 43
    path.write_text(yaml.safe_dump(config))
    with pytest.raises(ValueError, match='artifacts do not match'):
        Benchmark(mini_project).freeze()


def test_common_cohort_rejects_missing_prediction():
    ts = pd.date_range('2020-01-01', periods=3, freq='h', tz='UTC')
    a = pd.DataFrame(dict(target_time=ts, origin_time=ts - pd.Timedelta(hours=1), y_true=[1., 2., 3.], y_pred=[1., 2., 3.], model='a'))
    b = a.iloc[:2].assign(model='b')
    with pytest.raises(ValueError, match='identical'):
        validate_matched_predictions(pd.concat([a, b]))
