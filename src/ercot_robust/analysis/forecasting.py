"""Research diagnostics and figures for matched one-hour-ahead forecasts."""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from ercot_robust.modeling.baselines import BASELINE_LAGS
from ercot_robust.modeling.benchmark import validate_matched_predictions, summarize_predictions
from ercot_robust.modeling.metrics import regression_metrics, add_baseline_improvements

MODEL_LABELS = {'persistence': 'Persistence', 'seasonal_naive_daily': 'Daily naive', 'seasonal_naive_weekly': 'Weekly naive', 'ridge': 'Ridge', 'random_forest': 'Random Forest', 'hist_gradient_boosting': 'HistGradientBoosting'}
MODEL_COLORS = dict(zip(MODEL_LABELS, ['#888888', '#aaaaaa', '#cccccc', '#1f4e79', '#c57920', '#298364']))
EVENTS = {
    'winter_2019': ('2019-02-04T00:00Z', '2019-02-11T23:00Z'),
    'summer_2020': ('2020-08-03T00:00Z', '2020-08-10T23:00Z'),
    'winter_storm_uri_2021': ('2021-02-10T00:00Z', '2021-02-23T23:00Z'),
    'summer_peak_2023': ('2023-08-07T00:00Z', '2023-08-14T23:00Z'),
}


def attach_context(predictions, frame):
    columns = ['target_time', 'target_hour', 'target_weekday', 'target_month', 'is_weekend', 'season', 'local_date', 'mean_temperature_c']
    result = predictions.merge(frame[columns], on='target_time', how='left', validate='many_to_one')
    result['residual'] = result.y_pred - result.y_true
    result['day_type'] = np.where(result.is_weekend, 'weekend', 'weekday')
    result['demand_band'] = np.where(result.y_true >= result.high_demand_threshold, 'high', 'ordinary')
    result['temperature_band'] = np.select([result.mean_temperature_c <= result.cold_threshold, result.mean_temperature_c >= result.hot_threshold], ['cold', 'hot'], default='middle')
    return result


def slice_metrics(frame):
    rows = []
    for (phase, model), g in frame.groupby(['phase', 'model']):
        for period, population in [(str(y), p) for y, p in g.groupby(g.target_time.dt.year)] + [('pooled', g)]:
            for kind, column in [('hour', 'target_hour'), ('season', 'season'), ('day_type', 'day_type'), ('demand', 'demand_band'), ('temperature', 'temperature_band')]:
                for value, part in population.groupby(column):
                    rows.append(dict(phase=phase, model=model, period=period, slice_type=kind, slice_value=str(value), **regression_metrics(part.y_true, part.y_pred)))
        for event, (start, end) in EVENTS.items():
            part = g.loc[g.target_time.between(pd.Timestamp(start), pd.Timestamp(end))]
            if len(part):
                rows.append(dict(phase=phase, model=model, period='event', slice_type='event', slice_value=event, **regression_metrics(part.y_true, part.y_pred)))
    return add_baseline_improvements(pd.DataFrame(rows), ['phase', 'period', 'slice_type', 'slice_value'])


def residual_autocorrelation(frame, lag):
    """Pair actual elapsed hours; never compress gaps or join separate fold fits."""
    current, past = [], []
    for _, g in frame.groupby('fold'):
        series = pd.Series(g.residual.to_numpy(), index=pd.DatetimeIndex(g.target_time))
        if series.index.has_duplicates:
            raise ValueError('Residual timestamps must be unique within a fold')
        previous = series.reindex(series.index - pd.Timedelta(hours=lag)).to_numpy()
        values = series.to_numpy()
        good = np.isfinite(values) & np.isfinite(previous)
        current.extend(values[good])
        past.extend(previous[good])
    n = len(current)
    correlation = float(np.corrcoef(current, past)[0, 1]) if n > 1 and np.std(current) > 0 and np.std(past) > 0 else np.nan
    return dict(lag_hours=lag, paired_hours=n, residual_autocorrelation=correlation)


def residual_diagnostics(frame):
    rows = []
    for (phase, model), g in frame.groupby(['phase', 'model']):
        for period, part in [(str(y), p) for y, p in g.groupby(g.target_time.dt.year)] + [('pooled', g)]:
            for lag in [1, 24, 168]:
                rows.append(dict(phase=phase, model=model, period=period, n=len(part), mean_signed_error=float(part.residual.mean()), residual_std=float(part.residual.std(ddof=0)), **residual_autocorrelation(part, lag)))
    return pd.DataFrame(rows)


def extend_cohort_summary(benchmark, predictions):
    table = pd.read_csv(benchmark.output / 'cohort_summary.csv', dtype={'period': str})
    table = table.loc[~table.grouping.eq('high_demand_year')]
    rows = []
    for year, g in predictions.loc[predictions.model.eq('persistence')].groupby(predictions.target_time.dt.year):
        threshold = float(g.high_demand_threshold.iloc[0])
        full = benchmark.frame.loc[benchmark.frame.target_time.dt.year.eq(year)]
        high = full.loc[full.y_true >= threshold]
        rows.append(dict(grouping='high_demand_year', period=str(year), grid_rows=len(high), eligible_rows=int(high.eligible_clean.sum()), excluded_union=int((~high.eligible_clean).sum()), coverage_pct=100 * high.eligible_clean.mean(), high_demand_threshold=threshold))
    pd.concat([table, pd.DataFrame(rows)], ignore_index=True).to_csv(benchmark.output / 'cohort_summary.csv', index=False)


def _save(fig, directory, name):
    fig.savefig(directory / f'{name}.png', dpi=170, bbox_inches='tight', metadata={'Author': 'Faisal Ahmad'})
    plt.close(fig)


def plot_figures(benchmark, context, slices, residuals, comparisons, spec):
    directory = benchmark.output / 'figures'
    directory.mkdir(exist_ok=True)
    plt.rcParams.update({'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.titleweight': 'bold', 'figure.facecolor': 'white'})
    summary = summarize_predictions(context)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    for ax, phase, title in zip(axes, ['validation', 'holdout'], ['Validation: 2019–2022', 'Holdout: 2023–2025']):
        rows = summary.loc[summary.phase.eq(phase) & summary.period.eq('pooled')].set_index('model').reindex(MODEL_LABELS)
        bars = ax.barh([MODEL_LABELS[m] for m in rows.index], rows.mae, color=[MODEL_COLORS[m] for m in rows.index])
        ax.bar_label(bars, fmt='%.0f', padding=3, fontsize=9)
        ax.invert_yaxis()
        ax.set_xlim(0, rows.mae.max() * 1.2)
        ax.set(xlabel='MAE (MWh)', title=title)
    fig.tight_layout()
    _save(fig, directory, 'model_comparison')

    selected_models = ['persistence', 'ridge', 'random_forest', 'hist_gradient_boosting']
    fig, ax = plt.subplots(figsize=(8.5, 4))
    for model in selected_models:
        rows = summary.loc[summary.phase.eq('validation') & summary.model.eq(model) & ~summary.period.eq('pooled')].sort_values('period')
        ax.plot(rows.period, rows.mae, marker='o', label=MODEL_LABELS[model], color=MODEL_COLORS[model])
    ax.set(xlabel='Validation year', ylabel='MAE (MWh)', title='Stability across expanding-window validation folds')
    ax.legend(ncol=2)
    fig.tight_layout()
    _save(fig, directory, 'validation_stability')

    fig, axes = plt.subplots(1, 3, figsize=(11, 3.4), sharey=True)
    for model, ax in zip(['ridge', 'random_forest', 'hist_gradient_boosting'], axes):
        row = comparisons.loc[comparisons.model.eq(model)].groupby('feature_set').mae.mean().reindex(list('ABCDEFG'))
        ax.bar(row.index, row, color=MODEL_COLORS[model])
        ax.set(title=MODEL_LABELS[model], xlabel='Feature set')
    axes[0].set_ylabel('Mean annual validation MAE (MWh)')
    fig.tight_layout()
    _save(fig, directory, 'feature_comparison')

    fig, axes = plt.subplots(2, 2, figsize=(10, 6.5))
    hold = slices.loc[slices.phase.eq('holdout') & slices.period.eq('pooled')]
    for ax, kind, order, title in zip(axes.flat, ['hour', 'season', 'temperature', 'day_type'], [[str(x) for x in range(24)], ['DJF', 'MAM', 'JJA', 'SON'], ['cold', 'middle', 'hot'], ['weekday', 'weekend']], ['Target local hour', 'Season', 'Available temperature band', 'Day type']):
        for model in selected_models:
            rows = hold.loc[hold.model.eq(model) & hold.slice_type.eq(kind)].set_index('slice_value').reindex(order)
            ax.plot(range(len(order)), rows.mae, marker='o', markersize=3, label=MODEL_LABELS[model], color=MODEL_COLORS[model])
        positions = range(0, len(order), 3) if kind == 'hour' else range(len(order))
        ax.set_xticks(list(positions), [order[p] for p in positions])
        ax.set(title=title, ylabel='MAE (MWh)')
    axes[0, 0].legend(fontsize=8, ncol=2)
    fig.tight_layout()
    _save(fig, directory, 'error_profiles')

    reference = spec['reference_model']
    reference_rows = context.loc[context.model.eq(reference) & context.phase.eq('holdout')]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    lower, upper = reference_rows.residual.quantile([.005, .995])
    axes[0].hist(reference_rows.residual, bins=60, range=(lower, upper), color=MODEL_COLORS[reference], alpha=.85)
    axes[0].set(title='Reference residuals: central 99% shown', xlabel='Prediction − observed demand (MWh)', ylabel='Hours')
    for model in selected_models[1:]:
        rows = residuals.loc[residuals.phase.eq('holdout') & residuals.period.eq('pooled') & residuals.model.eq(model)]
        axes[1].plot(range(len(rows)), rows.residual_autocorrelation, marker='o', color=MODEL_COLORS[model], label=MODEL_LABELS[model])
    axes[1].set_xticks([0, 1, 2], ['1', '24', '168'])
    axes[1].set(title='Residual correlation at elapsed-hour lags', xlabel='Lag (hours)', ylabel='Correlation', ylim=(-.1, 1))
    axes[1].legend(fontsize=8)
    fig.tight_layout()
    _save(fig, directory, 'residual_diagnostics')

    fig, axes = plt.subplots(2, 2, figsize=(11, 6.4))
    for ax, (event, (start, end)) in zip(axes.flat, EVENTS.items()):
        grid = benchmark.frame.loc[benchmark.frame.target_time.between(pd.Timestamp(start), pd.Timestamp(end)), ['target_time', 'y_true']]
        ax.plot(grid.target_time, grid.y_true / 1000, color='#333333', label='Observed', linewidth=1.5)
        for model in dict.fromkeys(['persistence', reference, 'ridge']):
            pred = context.loc[context.model.eq(model), ['target_time', 'y_pred']]
            joined = grid.merge(pred, on='target_time', how='left', validate='one_to_one')
            ax.plot(joined.target_time, joined.y_pred / 1000, label=MODEL_LABELS[model], color=MODEL_COLORS[model], linewidth=1)
        ax.set(title=event.replace('_', ' ').title(), ylabel='Hourly demand (thousand MWh)')
        ax.tick_params(axis='x', labelrotation=25, labelsize=8)
    axes[0, 0].legend(fontsize=8)
    fig.tight_layout()
    _save(fig, directory, 'event_forecasts')


def write_report_tables(benchmark, context, comparisons, slices, spec):
    summary = summarize_predictions(context)
    reference = spec['reference_model']
    row = summary.loc[summary.phase.eq('holdout') & summary.period.eq('pooled') & summary.model.eq(reference)].iloc[0]
    unique = context.loc[context.model.eq(reference)]
    values = dict(ReferenceModel=MODEL_LABELS[reference], ReferenceSet=spec['models'][reference]['feature_set'], ReferenceMAE=f'{row.mae:,.1f}', ReferenceRMSE=f'{row.rmse:,.1f}', ReferenceMAPE=f'{row.mape_pct:.2f}', ReferenceImprovement=f'{row.improvement_vs_persistence_pct:.1f}', ReferenceBias=f'{row.mean_signed_error:,.1f}', ReferenceHighMAE=f'{row.high_demand_mae:,.1f}', ReferenceDailyPeakMAE=f'{row.daily_peak_mae:,.1f}', PeakDays=f'{int(row.complete_local_days):,}', CleanRows=f'{int(benchmark.frame.eligible_clean.sum()):,}', CleanCoverage=f'{benchmark.frame.eligible_clean.mean()*100:.2f}', ValidationRows=f'{sum(unique.phase.eq("validation")):,}', HoldoutRows=f'{sum(unique.phase.eq("holdout")):,}')
    lines = ['% Generated from Month 2 result tables. Author: Faisal Ahmad.']
    def macro(name, value):
        lines.append('\\newcommand{\\' + name + '}{' + value + '}')
    best = summary.loc[summary.phase.eq('holdout') & summary.period.eq('pooled')].sort_values('mae').iloc[0]
    values.update(HoldoutBestModel=MODEL_LABELS[best.model], HoldoutBestMAE=f'{best.mae:,.1f}', HoldoutBestRMSE=f'{best.rmse:,.1f}', HoldoutBestImprovement=f'{best.improvement_vs_persistence_pct:.1f}')
    for name, value in values.items():
        macro(name, value)
    rows = []
    for model, label in MODEL_LABELS.items():
        selected = summary.loc[summary.period.eq('pooled') & summary.model.eq(model)].set_index('phase')
        v, h = selected.loc['validation'], selected.loc['holdout']
        rows.append(f'{label} & {v.mae:,.1f} & {h.mae:,.1f} & {h.rmse:,.1f} & {h.mape_pct:.2f} & {h.improvement_vs_persistence_pct:.1f} \\\\')
    macro('BenchmarkTable', '\n'.join(rows))
    rows = []
    for _, r in summary.loc[summary.model.eq(reference) & summary.phase.eq('holdout') & ~summary.period.eq('pooled')].iterrows():
        rows.append(f'{r.period} & {int(r.n):,} & {r.mae:,.1f} & {r.rmse:,.1f} & {r.mean_signed_error:,.1f} & {r.high_demand_mae:,.1f} \\\\')
    macro('AnnualTable', '\n'.join(rows))
    rows = []
    for group in 'ABCDEFG':
        numbers = []
        for model in ['ridge', 'random_forest', 'hist_gradient_boosting']:
            part = comparisons.loc[comparisons.model.eq(model) & comparisons.feature_set.eq(group)]
            numbers.append(f'{part.mae.mean():,.1f}' if len(part) else '--')
        rows.append(group + ' & ' + ' & '.join(numbers) + ' \\\\')
    macro('FeatureTable', '\n'.join(rows))
    rows = []
    population = slices.loc[slices.phase.eq('holdout') & slices.period.eq('pooled') & slices.model.eq(reference)]
    for kind, value, label in [('demand', 'high', 'High demand'), ('temperature', 'cold', 'Cold'), ('temperature', 'hot', 'Hot'), ('day_type', 'weekday', 'Weekday'), ('day_type', 'weekend', 'Weekend')]:
        part = population.loc[population.slice_type.eq(kind) & population.slice_value.eq(value)]
        if len(part):
            r = part.iloc[0]
            rows.append(f'{label} & {int(r.n):,} & {r.mae:,.1f} & {r.mean_signed_error:,.1f} \\\\')
    macro('ConditionTable', '\n'.join(rows))
    path = benchmark.root / 'reports/monthly/2026-10_progress_report.tex'
    if path.exists():
        source = path.read_text()
        begin, end = '% BEGIN GENERATED TABLES', '% END GENERATED TABLES'
        if source.count(begin) != 1 or source.count(end) != 1:
            raise ValueError('October report must have exactly one generated-table block')
        prefix, rest = source.split(begin)
        _, suffix = rest.split(end)
        path.write_text(prefix + begin + '\n' + '\n'.join(lines) + '\n' + end + suffix)


def analyze_benchmark(benchmark):
    spec = benchmark.load_spec()
    parts = [pd.read_parquet(benchmark.output / f'predictions_{phase}.parquet') for phase in ['validation', 'holdout']]
    for part in parts:
        validate_matched_predictions(part)
    predictions = pd.concat(parts, ignore_index=True)
    context = attach_context(predictions, benchmark.frame)
    comparisons = pd.read_csv(benchmark.output / 'feature_comparison.csv')
    slices = slice_metrics(context)
    residuals = residual_diagnostics(context)
    slices.to_csv(benchmark.output / 'slice_metrics.csv', index=False)
    residuals.to_csv(benchmark.output / 'residual_diagnostics.csv', index=False)
    extend_cohort_summary(benchmark, predictions)
    plot_figures(benchmark, context, slices, residuals, comparisons, spec)
    write_report_tables(benchmark, context, comparisons, slices, spec)
    benchmark.write_manifest()
