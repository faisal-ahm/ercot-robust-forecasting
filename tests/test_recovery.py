import inspect
import json
import numpy as np
import pandas as pd
import pytest
from ercot_robust.robustness.recovery import calibrate,recover,detector
from ercot_robust.robustness.inputs import build_inputs
from ercot_robust.robustness.scenarios import TEMPS
from test_failure_injection import config


def params(frame):
    return calibrate(frame,frame.datetime_utc.iloc[500],config())


def test_no_oracle_interface():
    assert set(inspect.signature(recover).parameters)=={'frame','policy','parameters','start','cfg','provenance'}


@pytest.mark.parametrize('policy,age,col',[('D-FF3',3,'demand_mwh'),('W-FF6',6,'dfw_temp_c')])
def test_fill_age_nonrecursive_and_no_preperiod_repair(sample_frame,policy,age,col):
    f=sample_frame.copy();f.loc[400:420,col]=np.nan;f.loc[200,col]=np.nan
    out,d=recover(f,policy,params(sample_frame),f.datetime_utc.iloc[350],config())
    assert out.loc[400:399+age,col].eq(f.loc[399,col]).all()
    assert out.loc[400+age:420,col].isna().all() and np.isnan(out.loc[200,col])
    for row in d['provenance'].itertuples():
        for i,c in json.loads(row.donors):assert i==399 and row.source_index-i<=age and np.isfinite(f.loc[i,c])


@pytest.mark.parametrize('policy,expected',[('D-D24',376),('D-W168',232)])
def test_exact_elapsed_seasonal_donor(sample_frame,policy,expected):
    f=sample_frame.copy();f.loc[400,'demand_mwh']=np.nan
    out,_=recover(f,policy,params(sample_frame),f.datetime_utc.iloc[350],config())
    assert out.loc[400,'demand_mwh']==f.loc[expected,'demand_mwh']


def test_mixture_and_flagged_donors(sample_frame):
    f=sample_frame.copy();f.loc[400,'demand_mwh']=np.nan
    out,_=recover(f,'D-MIX',params(sample_frame),f.datetime_utc.iloc[350],config())
    assert out.loc[400,'demand_mwh']==np.mean([f.loc[376,'demand_mwh'],f.loc[232,'demand_mwh']])
    f.loc[376,'demand_mwh']=np.nan
    out,_=recover(f,'D-MIX',params(sample_frame),f.datetime_utc.iloc[350],config())
    assert out.loc[400,'demand_mwh']==f.loc[232,'demand_mwh']
    p=params(sample_frame);p['demand_thresholds']=[1e9,1e9]
    f.loc[376,'demand_mwh']=-1
    out,d=recover(f,'detect-demand',p,f.datetime_utc.iloc[350],config())
    assert out.loc[400,'demand_mwh']==f.loc[232,'demand_mwh']
    assert d['flags'][376,0] and not any(i==376 for row in d['provenance'].itertuples() for i,c in json.loads(row.donors))


def test_spatial_simultaneous_and_all_station_fallback(sample_frame):
    f=sample_frame.copy();p=params(f);f.loc[600,TEMPS[0]]=np.nan;f.loc[600,TEMPS[1]]=np.nan
    out,d=recover(f,'W-SP',p,f.datetime_utc.iloc[550],config())
    np.testing.assert_allclose(out.loc[600,list(TEMPS)].to_numpy(dtype=float),sample_frame.loc[600,list(TEMPS)].to_numpy(dtype=float))
    for row in d['provenance'].itertuples():
        if row.source_index==600: assert all(c in TEMPS[2:] for i,c in json.loads(row.donors))
    f.loc[600,list(TEMPS)]=np.nan
    out,d=recover(f,'W-SP',p,f.datetime_utc.iloc[550],config())
    np.testing.assert_array_equal(out.loc[600,list(TEMPS)],f.loc[576,list(TEMPS)])


@pytest.mark.parametrize('policy',['D-MIX','W-SP','detect-demand','detect-weather','W-AVG'])
def test_prefix_and_future_perturbation_causality(sample_frame,feature_settings,policy):
    f=sample_frame.copy();p=params(f);f.loc[580:590,'demand_mwh']=np.nan;f.loc[585:589,list(TEMPS)]=np.nan
    start=f.datetime_utc.iloc[550]
    full,_=recover(f,policy,p,start,config());prefix,_=recover(f.iloc[:601],policy,p,start,config())
    pd.testing.assert_frame_equal(full.iloc[:601],prefix)
    altered=f.copy();altered.loc[600:,'demand_mwh']=1e8;altered.loc[599:,list(TEMPS)]=500.
    future,_=recover(altered,policy,p,start,config())
    pd.testing.assert_series_equal(build_inputs(full,feature_settings,policy).iloc[600],build_inputs(future,feature_settings,policy).iloc[600])


def test_calibration_is_development_only(sample_frame):
    p=params(sample_frame);changed=sample_frame.copy();changed.loc[501:,'demand_mwh']=1e9;changed.loc[501:,list(TEMPS)]=-1000.
    assert params(changed)==p
    assert p['calibration_rows']==501
    assert len(p['offsets'])==12 and np.isfinite(p['temperature_thresholds']).all()


def test_dst_and_year_boundary_use_elapsed_hours(sample_frame):
    f=sample_frame.copy();f['datetime_utc']=pd.date_range('2020-10-15',periods=len(f),freq='h',tz='UTC');f['datetime_local']=f.datetime_utc.dt.tz_convert('America/Chicago')
    i=int(np.flatnonzero(f.datetime_utc.eq(pd.Timestamp('2020-11-01T08:00Z')))[0]);p=params(f);f.loc[i,'demand_mwh']=np.nan
    out,_=recover(f,'D-D24',p,f.datetime_utc.iloc[0],config());assert out.loc[i,'demand_mwh']==f.loc[i-24,'demand_mwh']
    f['datetime_utc']=pd.date_range('2020-12-15',periods=len(f),freq='h',tz='UTC');f['datetime_local']=f.datetime_utc.dt.tz_convert('America/Chicago')
    i=24*17;f.loc[i,'demand_mwh']=np.nan
    out,_=recover(f,'D-D24',p,f.datetime_utc.iloc[i],config());assert out.loc[i,'demand_mwh']==f.loc[i-24,'demand_mwh']
