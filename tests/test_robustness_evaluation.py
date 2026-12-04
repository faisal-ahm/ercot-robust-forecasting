import numpy as np
import pandas as pd
import pytest
from ercot_robust.robustness.evaluation import comparison_rows,metric_rows,store_prediction,load_prediction
from ercot_robust.robustness.inputs import build_inputs,predict
from ercot_robust.robustness.scenarios import TEMPS
from ercot_robust.features.dataset import feature_sets


def cohort(y):return pd.DataFrame({'target_time':pd.date_range('2023-01-01',periods=len(y),freq='h',tz='UTC'),'y_true':y})


def comparison(y,clean,raw,recovered):
    c=cohort(y);n=len(c);yes=np.ones(n,bool);no=np.zeros(n,bool)
    return comparison_rows(c,np.array(clean,float),np.array(raw,float),np.array(recovered,float),np.array(clean,float),yes,yes,yes,no,999,{})[0]


def test_matched_restored_and_lost_hand_calculated():
    d=comparison([10.,20.,30.,40.],[11.,21.,31.,41.],[13.,np.nan,35.,44.],[12.,24.,np.nan,43.])
    assert d['pair_raw_n']==3 and d['pair_recovered_n']==3 and d['triple_n']==2
    assert d['restored_n']==1 and d['lost_n']==1 and d['restored_recovered_mae']==4 and d['restored_clean_mae']==1
    assert d['restored_excess_mae']==3 and d['restored_recovered_rmse']==4 and d['restored_excess_rmse']==3
    assert d['triple_raw_mae']==3.5 and d['triple_recovered_mae']==2.5
    assert d['recovery_pct']==40 and d['coverage_change_pp']==0 and d['restoration_pct']==100


@pytest.mark.parametrize('clean,raw,rec,expected,reason',[(1,3,0,150.,''),(1,3,5,-100.,''),(0,0,1,np.nan,'no_positive_loss'),(2,1,0,np.nan,'no_positive_loss'),(1,np.nan,2,np.nan,'empty_three_way_cohort')])
def test_undefined_and_unclamped_recovery(clean,raw,rec,expected,reason):
    d=comparison([0.],[clean],[raw],[rec]);assert d['recovery_undefined_reason']==reason
    assert np.isnan(d['recovery_pct']) if np.isnan(expected) else d['recovery_pct']==expected
    if clean==0:assert np.isnan(d['raw_degradation_pct'])


def test_coverage_does_not_filter_population():
    c=cohort([1.,2.,3.,4.]);yes=np.ones(4,bool);no=np.zeros(4,bool);p=np.array([1.,np.nan,5.,np.nan])
    d=metric_rows(c,p,yes,yes,yes,yes,no,3.,{})[0]
    assert d['intended_n']==4 and d['n']==2 and d['coverage_pct']==50 and d['unavailable_n']==2
    assert d['mae']==1 and d['mean_signed_error']==1


def test_prediction_values_exact_and_invalid_indices_rejected(tmp_path):
    clean=np.array([0.,1.,1e16,-0.,3.]);pred=np.array([-0.,np.nextafter(1.,2.),-1e16,0.,np.nan]);p=tmp_path/'p.parquet'
    assert store_prediction(p,pred,clean)==5
    assert np.array_equal(load_prediction(p,clean).view('uint64'),pred.view('uint64'))
    t=pd.read_parquet(p);t.loc[1,'target_index']=0;t.to_parquet(p,index=False)
    with pytest.raises(ValueError,match='indices'):load_prediction(p,clean)


def test_available_mean_and_target_free_inputs(sample_frame,feature_settings):
    f=sample_frame.copy();f.loc[300,TEMPS[0]]=np.nan
    x=build_inputs(f,feature_settings,'W-AVG')
    assert x.loc[302,'mean_temperature_c']==f.loc[300,list(TEMPS[1:])].mean()
    assert 'y_true' not in x and 'eligible_clean' not in x
    f.loc[300,list(TEMPS)]=np.nan
    assert np.isnan(build_inputs(f,feature_settings,'W-AVG').loc[302,'mean_temperature_c'])
    with pytest.raises(ValueError,match='allowlist'):predict('ridge',None,x,['y_true'],feature_settings)
    f.loc[300,'demand_mwh']=np.inf
    with pytest.raises(ValueError,match='Infinite'):predict('persistence',None,build_inputs(f,feature_settings),['demand_lag_1'],feature_settings)


def test_unused_weather_variables_do_not_change_research_inputs(sample_frame,feature_settings):
    f=sample_frame.copy();before=build_inputs(f,feature_settings)
    for col in f:
        if col.endswith(('dewpoint_c','relative_humidity_pct','wind_speed_ms')):f.loc[300:600,col]=np.nan
    after=build_inputs(f,feature_settings)
    for feature_set in ('B','C','F'):
        columns=feature_sets(feature_settings)[feature_set]
        pd.testing.assert_frame_equal(before[columns],after[columns])
