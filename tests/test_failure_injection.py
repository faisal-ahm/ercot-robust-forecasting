from pathlib import Path
import numpy as np
import pandas as pd
import pytest
import yaml
from ercot_robust.robustness.scenarios import (Scenario,TEMPS,STATION_KEYS,enumerate_scenarios,controls,model_policies,pilot_scenarios,onset_candidates,sample_onsets,inject,affected_inputs)


def config():
    return yaml.safe_load((Path(__file__).resolve().parents[1]/'configs/month3.yaml').read_text())


def test_exact_design_counts():
    cfg=config();cases=enumerate_scenarios(cfg)
    assert len(cases)==475 and len({s.base_id for s in cases})==95
    assert {s.seed for s in cases}=={101,202,303,404,505}
    assert sum(len(model_policies(s)) for s in cases)==4335
    assert sum(s.weather for s in cases)*2==770
    assert len(controls())==46
    assert sum(len(model_policies(s)) for s in pilot_scenarios())+46==140
    assert sum(len(model_policies(s)) for s in enumerate_scenarios(cfg,[101]))+46==913


def test_random_exact_nested_reproducible_natural_and_boundary(sample_frame):
    f=sample_frame.copy();f.loc[300,TEMPS[0]]=np.nan
    lo=f.datetime_utc.iloc[200];hi=f.datetime_utc.iloc[800];cfg=config()
    low=Scenario('weather_random',.1,0,STATION_KEYS);high=Scenario('weather_random',.4,0,STATION_KEYS)
    a,ma,_=inject(f,low,lo,hi,{},cfg);b,mb,_=inject(f,high,lo,hi,{},cfg)
    assert set(map(tuple,ma[['source_index','column']].to_numpy()))<=set(map(tuple,mb[['source_index','column']].to_numpy()))
    for col in TEMPS:
        n=np.isfinite(f.loc[200:798,col]).sum()
        assert ma.column.eq(col).sum()==int(np.floor(.1*n))
    assert ma.source_index.min()>=200 and ma.source_index.max()<=798
    assert not ((ma.source_index==300)&ma.column.eq(TEMPS[0])).any()
    pd.testing.assert_frame_equal(a.iloc[:200],f.iloc[:200])
    pd.testing.assert_frame_equal(ma,inject(f,low,lo,hi,{},cfg)[1])
    assert not ma.equals(inject(f,Scenario('weather_random',.1,0,STATION_KEYS,seed=202),lo,hi,{},cfg)[1])
    assert f.loc[301,TEMPS[0]]==sample_frame.loc[301,TEMPS[0]]


def test_block_placement_shared_and_no_relaxation(sample_frame):
    f=sample_frame;lo=pd.Timestamp('2020-01-01Z'.replace('01Z','01T00:00Z'));hi=pd.Timestamp('2020-01-31T23:00Z')
    candidates=onset_candidates(f,lo,hi);onsets=sample_onsets(candidates,101,'2020-2020')
    assert len(onsets)==1 and onsets[0]+23+168<=743
    cfg=config();s=Scenario('weather_multi',1.,24,STATION_KEYS)
    out,m,ev=inject(f,s,lo,hi,candidates,cfg)
    assert len(m)==24*16 and m.injected.isna().all()
    _,_,other=inject(f,Scenario('demand_gap',1.,1),lo,hi,candidates,cfg)
    assert ev[0]['source_index']==other[0]['source_index']
    with pytest.raises(ValueError,match='No eligible'):
        onset_candidates(f,lo,lo+pd.Timedelta(hours=100))
    zero,mask,events=inject(f,Scenario('weather_single',0.,24,('dfw',)),lo,hi,candidates,cfg)
    pd.testing.assert_frame_equal(zero,f);assert mask.empty and not events


def test_spikes_positions_signs_and_frequency(sample_frame):
    f=sample_frame;lo=f.datetime_utc.iloc[0];hi=f.datetime_utc.iloc[-1];cfg=config()
    _,a,_=inject(f,Scenario('demand_spikes',.01,1),lo,hi,{},cfg)
    _,b,_=inject(f,Scenario('demand_spikes',.2,1),lo,hi,{},cfg)
    assert len(a)==int(np.floor(.01*(len(f)-168)))
    assert a.source_index.tolist()==b.source_index.tolist()
    assert np.array_equal(np.sign(a.injected-a.original),np.sign(b.injected-b.original))
    assert abs((a.injected>a.original).sum()-(a.injected<a.original).sum())<=1
    np.testing.assert_allclose(np.abs(b.injected/b.original-1),.2)
    assert a.source_index.max()<=len(f)-169


@pytest.mark.parametrize('length',[1,2,3,6,12,24])
def test_raw_demand_propagation_length(length):
    m=pd.DataFrame({'source_index':np.arange(100,100+length),'column':'demand_mwh'})
    a,_,_=affected_inputs(m,600)
    assert a.sum()==length+167 and np.flatnonzero(a)[[0,-1]].tolist()==[101,100+length+167]
    w=pd.DataFrame({'source_index':[100],'column':[TEMPS[0]]})
    assert np.flatnonzero(affected_inputs(w,600)[0]).tolist()==[102]


@pytest.mark.parametrize('sign',[-1,1])
def test_bias_only_selected_source_values(sample_frame,sign):
    f=sample_frame;lo=f.datetime_utc.iloc[0];hi=f.datetime_utc.iloc[743];c=onset_candidates(f,lo,hi)
    for s in [Scenario('demand_bias',.2,24,sign=sign),Scenario('temperature_bias',5.,24,('dfw',),sign)]:
        out,m,e=inject(f,s,lo,hi,c,config());assert len(m)==24
        np.testing.assert_allclose(m.injected-m.original,sign*(.2*m.original if not s.weather else 5.))
        cols=set(m.column);assert cols==({'dfw_temp_c'} if s.weather else {'demand_mwh'})
