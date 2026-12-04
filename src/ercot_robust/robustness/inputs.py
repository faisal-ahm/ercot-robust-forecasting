"""Target-free features and conservative access to original fitted pipelines."""
from __future__ import annotations
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from ercot_robust.features.dataset import assert_hourly_frame, feature_sets
from ercot_robust.features.demand import demand_features
from ercot_robust.features.weather import weather_features, TEMPERATURE_FEATURES
from ercot_robust.features.calendar import calendar_features, CALENDAR_FEATURES
from ercot_robust.modeling.baselines import BASELINE_LAGS


def build_inputs(observations,settings,policy='raw'):
    assert_hourly_frame(observations)
    d=demand_features(observations.demand_mwh,settings['demand_lags'],settings['rolling_windows'])
    w=weather_features(observations,bucket_lag=2,hinge_c=settings['temperature_hinge_c'])
    if policy=='W-AVG':
        mean=w[TEMPERATURE_FEATURES].mean(axis=1,skipna=True)
        # Original complete rows stay on the original arithmetic path.
        missing=w[TEMPERATURE_FEATURES].isna().any(axis=1)
        w.loc[missing,'mean_temperature_c']=mean[missing]
        w['heating_degree_c']=(settings['temperature_hinge_c']-w.mean_temperature_c).clip(lower=0)
        w['cooling_degree_c']=(w.mean_temperature_c-settings['temperature_hinge_c']).clip(lower=0)
    return pd.concat([pd.DataFrame({'target_time':observations.datetime_utc,'origin_time':observations.datetime_utc-pd.Timedelta(hours=1)}),d,calendar_features(observations.datetime_utc),w],axis=1)


def rows_differ(a,b):
    a=np.asarray(a,dtype=float);b=np.asarray(b,dtype=float)
    return ~((a==b)|(np.isnan(a)&np.isnan(b))).all(axis=1)


def predict(model,pipeline,frame,columns,settings,clean_x=None,clean_prediction=None):
    allowed={c for cols in feature_sets(settings).values() for c in cols}
    if len(set(columns))!=len(columns) or not set(columns)<=allowed: raise ValueError('Invalid predictor allowlist')
    x=frame[columns]
    if np.isinf(x.to_numpy()).any(): raise ValueError('Infinite model input')
    for c in CALENDAR_FEATURES:
        if c in x:
            allowed_values=range(24) if c=='target_hour' else range(7) if c=='target_weekday' else range(1,13)
            if not x[c].isin(allowed_values).all(): raise ValueError('Invalid calendar value')
    if pipeline is not None and list(pipeline.feature_names_in_)!=columns: raise ValueError('Fitted feature order mismatch')
    changed=np.ones(len(x),bool) if clean_x is None else rows_differ(x,clean_x)
    output=np.full(len(x),np.nan) if clean_prediction is None else np.asarray(clean_prediction).copy()
    if model in BASELINE_LAGS:
        output[changed]=x.loc[changed,f'demand_lag_{BASELINE_LAGS[model]}'].to_numpy()
    else:
        valid=np.isfinite(x.to_numpy()).all(axis=1) if model=='ridge' else np.ones(len(x),bool)
        output[changed&~valid]=np.nan
        selected=changed&valid
        if selected.any():
            with threadpool_limits(limits=1,user_api='blas'),threadpool_limits(limits=4,user_api='openmp'):
                values=pipeline.predict(x.loc[selected])
            if not np.isfinite(values).all(): raise ValueError('Unexpected nonfinite estimator prediction')
            output[selected]=values
    return output,changed
