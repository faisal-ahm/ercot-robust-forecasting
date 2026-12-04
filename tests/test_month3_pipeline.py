from types import SimpleNamespace
import json
import numpy as np
import pandas as pd
import pytest
from ercot_robust.robustness.experiments import load_checkpoint,commit_checkpoint
from ercot_robust.robustness.scenarios import Scenario,onset_candidates,inject,model_policies,TEMPS
from ercot_robust.robustness.inputs import build_inputs,predict
from ercot_robust.robustness.recovery import calibrate,recover
from ercot_robust.features.dataset import feature_sets
from ercot_robust.modeling.models import make_model
from test_failure_injection import config


def test_resume_rejects_incomplete_incompatible_tampered_and_wrong_id(tmp_path):
    d=tmp_path/'case';ctx=SimpleNamespace(fp='abc',contract={'dataset_sha256':'d','models':{'ridge':'m'}},phase='pilot',shared_hashes={'clean':'x'})
    assert load_checkpoint(d,ctx,True) is None
    d.mkdir()
    with pytest.raises(ValueError,match='Incomplete'):load_checkpoint(d,ctx,True)
    (d/'result').write_text('ok');cp=commit_checkpoint(d,ctx,[dict(model='ridge',policy='raw')],dict(seed=101),'now',1.)
    assert load_checkpoint(d,ctx,True)==cp
    with pytest.raises(ValueError,match='use --resume'):load_checkpoint(d,ctx,False)
    ctx.fp='changed'
    with pytest.raises(ValueError,match='Incompatible'):load_checkpoint(d,ctx,True)
    ctx.fp='abc';(d/'result').write_text('bad')
    with pytest.raises(ValueError,match='integrity'):load_checkpoint(d,ctx,True)
    (d/'result').write_text('ok');cp['scenario_id']='other';(d/'checkpoint.json').write_text(json.dumps(cp))
    with pytest.raises(ValueError,match='identity'):load_checkpoint(d,ctx,True)


def test_small_integration_no_target_filter_and_weather_negative_controls(sample_frame,feature_settings):
    f=sample_frame;cfg=config();x=build_inputs(f,feature_settings);cols=feature_sets(feature_settings)
    train=np.arange(170,400);test=np.arange(400,700);y=f.demand_mwh.to_numpy()
    models={}
    for name,fs,params in [('ridge','F',{'alpha':1.}),('hist_gradient_boosting','B',{'max_iter':3,'early_stopping':False,'categorical_features':None}),('hgb_C','C',{'max_iter':3,'early_stopping':False,'categorical_features':None})]:
        model=make_model('hist_gradient_boosting' if name=='hgb_C' else name,cols[fs],params,seed=42,workers=1);model.fit(x.iloc[train][cols[fs]],y[train]);models[name]=(model,cols[fs])
    s=Scenario('weather_multi',1.,24,tuple(c.removesuffix('_temp_c') for c in TEMPS));lo=f.datetime_utc.iloc[400];hi=f.datetime_utc.iloc[743]
    observed,mask,events=inject(f,s,lo,hi,onset_candidates(f,lo,hi),cfg);raw=build_inputs(observed,feature_settings)
    pd.testing.assert_frame_equal(x[cols['B']],raw[cols['B']])
    p=calibrate(f,f.datetime_utc.iloc[399],cfg);repaired,_=recover(observed,'W-SP',p,lo,cfg);rx=build_inputs(repaired,feature_settings)
    predictions={}
    for name,(model,features) in models.items():
        predictions[name]=predict(name,model,raw.iloc[test],features,feature_settings)[0]
    assert len(predictions['ridge'])==len(test) and np.isnan(predictions['ridge']).sum()==24
    assert np.isfinite(predictions['hgb_C']).all() and np.isfinite(predictions['hist_gradient_boosting']).all()
    assert np.isfinite(predict('ridge',models['ridge'][0],rx.iloc[test],models['ridge'][1],feature_settings)[0]).all()
    np.testing.assert_array_equal(f.demand_mwh,y)
