"""Resumable execution of the approved Month 3 experiment specification."""
from __future__ import annotations
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json,os,platform,time
from importlib.metadata import version
import joblib
import numpy as np
import pandas as pd
import yaml
from threadpoolctl import threadpool_limits
from ercot_robust.features.dataset import load_frozen,build_supervised,feature_sets
from ercot_robust.modeling.models import make_model
from ercot_robust.modeling.baselines import BASELINE_LAGS
from ercot_robust.modeling.benchmark import read_config,clean_json
from ercot_robust.utils.manifest import sha256_file
from ercot_robust.robustness.scenarios import (TEMPS,OBS_COLUMNS,Scenario,enumerate_scenarios,pilot_scenarios,controls,model_policies,policies,onset_candidates,sample_onsets,inject,affected_inputs,fingerprint)
from ercot_robust.robustness.recovery import calibrate,recover
from ercot_robust.robustness.inputs import build_inputs,predict,rows_differ
from ercot_robust.robustness.evaluation import (index_hash,metric_rows,comparison_rows,store_prediction,load_prediction,detection_rows)

OUTPUT='results/month3_robustness'


def now(): return datetime.now(timezone.utc).isoformat()


def write_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(clean_json(value),sort_keys=True,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    temporary.replace(path)


def versions():
    return dict(python=platform.python_version(),**{p:version(p) for p in ['numpy','pandas','pyarrow','scipy','scikit-learn','joblib','threadpoolctl','matplotlib','PyYAML','requests','pytest']})


def check_versions(root):
    actual=versions()
    for line in (root/'requirements/month3-constraints.txt').read_text().splitlines():
        if '==' in line and not line.startswith('#'):
            package,want=line.strip().split('==')
            if actual[package]!=want: raise ValueError(f'{package}: expected {want}, installed {actual[package]}')
    if platform.python_version_tuple()[:2]!=('3','12'): raise ValueError('Use CPython 3.12; verified patch release is 3.12.16')
    return actual


def preservation(root):
    manifest=json.loads((root/OUTPUT/'preservation_manifest.json').read_text())
    changed=[];missing=[]
    for rel,digest in manifest['original_files'].items():
        path=root/rel
        if not path.is_file(): missing.append(rel);continue
        if rel in manifest['allowed_extensions']:
            size=manifest.get('original_sizes',{}).get(rel)
            if size is not None and hashlib.sha256(path.read_bytes()[:size]).hexdigest()!=digest: changed.append(rel)
        elif sha256_file(path)!=digest: changed.append(rel)
    if changed or missing: raise ValueError(f'Historical preservation failure: changed={changed}, missing={missing}')
    return dict(status='passed',protected_files=len(manifest['original_files']),changed=[],missing=[],extensions=manifest['allowed_extensions'])


def configuration(root):
    return read_config(root,'configs/month2.yaml'),yaml.safe_load((root/'configs/month3.yaml').read_text())


def prepare_cohort(root,phase):
    c2,c3=configuration(root);f=load_frozen(root,c2['dataset'])
    start=pd.Timestamp('2022-01-01T00:00:00Z') if phase=='pilot' else pd.Timestamp(c3['holdout_start'])
    end=pd.Timestamp('2022-12-31T23:00:00Z') if phase=='pilot' else pd.Timestamp(c3['holdout_end'])
    f=f.loc[f.datetime_utc<=end].reset_index(drop=True)
    s=build_supervised(f,c2['features']);choose=s.eligible_clean&s.target_time.between(start,end)
    pos=np.flatnonzero(choose)
    cohort=s.loc[choose,['target_time','origin_time','y_true']].reset_index(drop=True)
    cohort['source_index']=pos
    threshold=float(s.loc[s.eligible_clean&(s.target_time<start),'y_true'].quantile(.95))
    expected=8207 if phase=='pilot' else 25065
    if len(cohort)!=expected: raise ValueError(f'{phase} cohort changed: {len(cohort)} != {expected}')
    return c2,c3,f,s,cohort,pos,start,end,threshold


def preflight(root):
    started=now();env=check_versions(root);protected=preservation(root)
    c2,c3,f,s,cohort,pos,start,end,threshold=prepare_cohort(root,'holdout')
    spec=json.loads((root/'results/month2_benchmark/benchmark_spec.json').read_text())
    saved=pd.read_parquet(root/'results/month2_benchmark/predictions_holdout.parquet')
    checks={}
    for name,settings in spec['models'].items():
        pipeline=joblib.load(root/f'results/month2_benchmark/models/{name}.joblib')
        x=s.iloc[pos];values,_=predict(name,pipeline,x,settings['columns'],c2['features'])
        expected=saved.loc[saved.model.eq(name)].sort_values('target_time')
        if not np.array_equal(expected.target_time.to_numpy(),cohort.target_time.to_numpy()): raise ValueError('October target mismatch')
        if not np.allclose(expected.y_pred,values,atol=c3['parity_atol'],rtol=c3['parity_rtol']): raise ValueError('October prediction parity failure')
        probes={}
        for kind in ['one','all']:
            xx=x.iloc[:32].copy();cols=[settings['columns'][0]] if kind=='one' else [c for c in settings['columns'] if not c.startswith('target_')]
            xx.loc[:,cols]=np.nan
            pp,_=predict(name,pipeline,xx,settings['columns'],c2['features']);probes[kind]=int(np.isfinite(pp).sum())
        checks[name]=dict(max_absolute_difference=float(np.abs(expected.y_pred.to_numpy()-values).max()),n=len(values),nan_probe_valid_n=probes)
    counts=[];sampled=[]
    for phase in ['pilot','holdout']:
        _,_,ff,_,cc,pp,lo,hi,_=prepare_cohort(root,phase)
        candidates=onset_candidates(ff,lo,hi,c3['block_duration'],c3['tail_guard'])
        for month,ix in candidates.items(): counts.append(dict(phase=phase,month=month,candidate_count=len(ix)))
        for seed in ([101] if phase=='pilot' else c3['seeds']):
            for onset in sample_onsets(candidates,seed,f'{lo.year}-{hi.year}'):
                for family,durations in [('weather',c3['single_durations']),('demand',c3['demand_durations'])]:
                    for duration in durations:
                        targets=np.arange(onset+2,onset+duration+2) if family=='weather' else np.arange(onset+1,onset+duration+168)
                        count=int(np.isin(targets,pp).sum())
                        sampled.append(dict(phase=phase,seed=seed,source_time=str(ff.datetime_utc.iloc[onset]),family=family,duration=duration,affected_eligible_targets=count))
                        if duration==24 and not count:raise ValueError('Sampled maximum event has no eligible affected targets; rules not relaxed')
    out=root/OUTPUT;pd.DataFrame(counts).to_csv(out/'onset_candidate_counts.csv',index=False)
    pd.DataFrame(sampled).to_csv(out/'sampled_event_preflight.csv',index=False)
    sample_table=pd.DataFrame(sampled)
    if (sample_table.groupby(['phase','seed','family','duration']).affected_eligible_targets.sum()==0).any():raise ValueError('Realization has no affected cohort')
    scenarios=enumerate_scenarios(c3)
    assert len(scenarios)==475 and len({s.base_id for s in scenarios})==95 and sum(len(model_policies(s)) for s in scenarios)==4335
    result=dict(started_at=started,completed_at=now(),versions=env,preservation=protected,model_parity=checks,cohorts={'pilot':8207,'holdout':25065},event_months=len(counts),zero_eligible_event_windows=int(sample_table.affected_eligible_targets.eq(0).sum()),placement_note='Every maximum-duration event and every complete realization has eligible affected targets. Short event windows excluded by the fixed clean cohort are retained, recorded, and never resampled.',status='passed')
    write_json(out/'preflight.json',result);print(json.dumps(result,indent=2),flush=True)
    return result


def fit_supplementary(root):
    c2,c3=configuration(root);out=root/OUTPUT/'models';out.mkdir(parents=True,exist_ok=True)
    path=out/'hgb_C_clean_development_2022.joblib';meta_path=out/'hgb_C_metadata.json'
    if path.exists():
        meta=json.loads(meta_path.read_text())
        if sha256_file(path)!=meta['sha256']: raise ValueError('Supplementary model checksum mismatch')
        print('Verified existing supplementary HGB-C; no refit.',flush=True);return meta
    f=load_frozen(root,c2['dataset']);s=build_supervised(f,c2['features']);train=s[s.eligible_clean&(s.target_time<=pd.Timestamp(c2['validation']['development_end']))]
    assert len(train)==61509
    original=json.loads((root/'results/month2_benchmark/benchmark_spec.json').read_text());cols=feature_sets(c2['features'])['C'];params=original['models']['hist_gradient_boosting']['parameters']
    model=make_model('hist_gradient_boosting',cols,params,seed=42,workers=4);t=time.perf_counter()
    with threadpool_limits(limits=1,user_api='blas'),threadpool_limits(limits=4,user_api='openmp'): model.fit(train[cols],train.y_true)
    elapsed=time.perf_counter()-t;joblib.dump(model,path,compress=3)
    restored=joblib.load(path)
    with threadpool_limits(limits=4):
        a=model.predict(train.iloc[:1000][cols]);b=restored.predict(train.iloc[:1000][cols])
    assert np.array_equal(a,b)
    meta=dict(created_at=now(),sha256=sha256_file(path),parameters=params,seed=42,columns=cols,train_n=len(train),train_cohort_sha256=fingerprint(train.target_time.astype(str).tolist()),fit_seconds=elapsed,save_load_exact=True,role='supplementary; original reference unchanged',versions=versions())
    write_json(meta_path,meta);print('Fitted supplementary HGB-C:',elapsed,'seconds',flush=True);return meta


class Context:
    def __init__(self,root,phase):
        self.root=Path(root);self.phase=phase;self.out=self.root/OUTPUT
        (self.c2,self.cfg,self.frame,self.supervised,self.cohort,self.positions,self.start,self.end,self.threshold)=prepare_cohort(self.root,'pilot' if phase=='pilot' else 'holdout')
        self.directory=self.out/'runs'/phase;self.directory.mkdir(parents=True,exist_ok=True)
        self.candidates=onset_candidates(self.frame,self.start,self.end,self.cfg['block_duration'],self.cfg['tail_guard'])
        self.original=json.loads((self.root/'results/month2_benchmark/benchmark_spec.json').read_text())
        self.models={m:joblib.load(self.root/f'results/month2_benchmark/models/{m}.joblib') for m in self.original['models']}
        self.models['hgb_C']=joblib.load(self.out/'models/hgb_C_clean_development_2022.joblib')
        self.columns={m:st['columns'] for m,st in self.original['models'].items()};self.columns['hgb_C']=feature_sets(self.c2['features'])['C']
        self.columns.update({m:[f'demand_lag_{k}'] for m,k in BASELINE_LAGS.items()})
        period='pilot' if phase=='pilot' else 'holdout';parampath=self.out/'models'/f'recovery_parameters_{period}.json'
        calibration_end=self.start-pd.Timedelta(hours=1)
        if parampath.exists(): self.params=json.loads(parampath.read_text())
        else:
            self.params=calibrate(self.frame,calibration_end,self.cfg);write_json(parampath,self.params)
        if self.params['calibration_end']!=str(calibration_end): raise ValueError('Recovery calibration boundary mismatch')
        science={p.relative_to(self.root).as_posix():sha256_file(p) for p in sorted((self.root/'src/ercot_robust/robustness').glob('*.py'))}
        mh={m:sha256_file(self.out/'models/hgb_C_clean_development_2022.joblib') if m=='hgb_C' else sha256_file(self.root/f'results/month2_benchmark/models/{m}.joblib') for m in self.models}
        self.contract=dict(config=self.cfg,science=science,models=mh,dataset_sha256=self.c2['dataset']['sha256'],october_spec_sha256=sha256_file(self.root/'results/month2_benchmark/benchmark_spec.json'),cohort_sha256=fingerprint(self.cohort.target_time.astype(str).tolist()),recovery_sha256=fingerprint(self.params),numerical_versions={k:v for k,v in versions().items() if k not in ('pytest','requests','matplotlib')})
        self.fp=fingerprint(self.contract)
        existing=list(self.directory.glob('*/checkpoint.json'))
        for path in existing:
            if json.loads(path.read_text())['specification_sha256']!=self.fp:raise ValueError('Existing checkpoints belong to a different specification')
        cohort_path=self.directory/'cohort.parquet'
        if cohort_path.exists():pd.testing.assert_frame_equal(pd.read_parquet(cohort_path),self.cohort)
        else:self.cohort.to_parquet(cohort_path,index=False,compression='zstd')
        self.clean_inputs=build_inputs(self.frame,self.c2['features']).iloc[self.positions].reset_index(drop=True)
        self.policy_inputs={'raw':self.clean_inputs};self.predictions={};self.policy_details={}
        self.clean={}
        for model in self.columns:
            values,_=predict(model,self.models.get(model),self.clean_inputs,self.columns[model],self.c2['features'])
            assert np.isfinite(values).all();self.clean[model]=values;self.predictions[(model,'raw')]=values
        # Preserve October's saved forecasts as the principal holdout reference.
        if phase!='pilot':
            saved=pd.read_parquet(self.root/'results/month2_benchmark/predictions_holdout.parquet')
            for model in saved.model.unique():
                old=saved.loc[saved.model.eq(model)].sort_values('target_time').y_pred.to_numpy()
                if not np.allclose(self.clean[model],old,rtol=1e-10,atol=1e-6):raise ValueError('Original prediction parity failed')
                self.clean[model]=old;self.predictions[(model,'raw')]=old
        clean_path=self.directory/'clean_predictions.parquet'
        if phase=='replay':
            reference=pd.read_parquet(self.out/'runs/holdout/clean_predictions.parquet')
            for model in self.clean:
                if not np.allclose(self.clean[model],reference[model],rtol=1e-10,atol=1e-6):raise ValueError('Replay clean reference mismatch')
                self.clean[model]=reference[model].to_numpy();self.predictions[(model,'raw')]=self.clean[model]
        if clean_path.exists():
            reference=pd.read_parquet(clean_path)
            for model in self.clean:
                if not np.allclose(self.clean[model],reference[model],rtol=1e-10,atol=1e-6):raise ValueError('Saved clean reference mismatch')
                self.clean[model]=reference[model].to_numpy();self.predictions[(model,'raw')]=self.clean[model]
        else:pd.DataFrame(self.clean).to_parquet(clean_path,index=False,compression='zstd')
        self.shared_hashes={p.name:sha256_file(p) for p in (cohort_path,clean_path)}
        self.truth_hash=hashlib.sha256(self.cohort.y_true.to_numpy(dtype='<f8').tobytes()).hexdigest()

    def clean_policy(self,policy):
        if policy not in self.policy_inputs:
            repaired,details=recover(self.frame,policy,self.params,self.start,self.cfg)
            self.policy_inputs[policy]=build_inputs(repaired,self.c2['features'],policy).iloc[self.positions].reset_index(drop=True)
            self.policy_details[policy]=details
        return self.policy_inputs[policy]

    def clean_policy_prediction(self,model,policy):
        key=(model,policy)
        if key not in self.predictions:
            x=self.clean_policy(policy);v,_=predict(model,self.models.get(model),x,self.columns[model],self.c2['features'],self.clean_inputs[self.columns[model]],self.clean[model]);self.predictions[key]=v
        return self.predictions[key]

    def check_truth(self):
        if hashlib.sha256(self.cohort.y_true.to_numpy(dtype='<f8').tobytes()).hexdigest()!=self.truth_hash: raise AssertionError('Immutable truth changed')


def load_checkpoint(directory,context,resume):
    path=directory/'checkpoint.json'
    if not directory.exists(): return None
    if not path.exists(): raise ValueError(f'Incomplete checkpoint at {directory}; preserve it and diagnose before retrying')
    cp=json.loads(path.read_text())
    if cp['specification_sha256']!=context.fp or cp['status']!='complete': raise ValueError(f'Incompatible checkpoint: {directory}')
    if cp['scenario_id']!=directory.name or cp['shared_artifacts']!=context.shared_hashes:raise ValueError('Checkpoint identity or shared artifact mismatch')
    actual={p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file() and p.name!='checkpoint.json'}
    if actual!=set(cp['outputs']):raise ValueError('Incomplete or unexpected checkpoint files')
    for relative,digest in cp['outputs'].items():
        p=directory/relative
        if not p.exists() or sha256_file(p)!=digest: raise ValueError(f'Checkpoint output integrity failure: {p}')
    if not resume: raise ValueError('Completed results exist; use --resume to validate and reuse them')
    return cp


def commit_checkpoint(directory,context,evaluations,metadata,started,elapsed):
    outputs={p.relative_to(directory).as_posix():sha256_file(p) for p in sorted(directory.rglob('*')) if p.is_file() and p.name!='checkpoint.json'}
    cp=dict(specification_sha256=context.fp,dataset_sha256=context.contract['dataset_sha256'],model_sha256=context.contract['models'],status='complete',phase=context.phase,scenario_id=directory.name,shared_artifacts=context.shared_hashes,
            started_at=started,completed_at=now(),elapsed_seconds=elapsed,evaluations=evaluations,metadata=metadata,outputs=outputs)
    write_json(directory/'checkpoint.json',cp);return cp


def identity(ctx,s,model,policy):
    return dict(phase=ctx.phase,scenario_id=s.id if s else 'zero_control',base_id=s.base_id if s else 'zero_control',seed=s.seed if s else 0,family=s.family if s else 'zero_control',severity=s.severity if s else 0.,duration=s.duration if s else 0,sign=s.sign if s else 0,stations=','.join(s.stations) if s else '',model=model,policy=policy)


def model_affected(ctx,s,demand,weather,model):
    if model in BASELINE_LAGS:
        k=BASELINE_LAGS[model];a=np.zeros(len(demand),bool);a[k:]=demand[:-k];return a[ctx.positions]
    affected,_,_=affected_inputs(pd.DataFrame({'source_index':np.flatnonzero(demand),'column':'demand_mwh'}),len(demand))
    if model in ('ridge','hgb_C'): affected[2:] |= weather[:-2]
    return affected[ctx.positions]


def run_controls(ctx,resume=False):
    directory=ctx.directory/'zero_control';previous=load_checkpoint(directory,ctx,resume)
    if previous:return previous
    started=now();t=time.perf_counter();directory.mkdir(parents=True)
    rows=[];comparisons=[];detect=[];evaluations=[];n=len(ctx.cohort);zero=np.zeros(n,bool)
    for model,policy in controls():
        x=ctx.clean_policy(policy);pred=ctx.clean_policy_prediction(model,policy);changed=rows_differ(x[ctx.columns[model]],ctx.clean_inputs[ctx.columns[model]])
        if not policy.startswith('detect-') and not np.array_equal(pred,ctx.clean[model]): raise AssertionError(f'Zero-severity identity failure: {model}/{policy}')
        ident=identity(ctx,None,model,policy)
        rows+=metric_rows(ctx.cohort,pred,zero,zero,zero,changed,zero,ctx.threshold,ident)
        comparisons+=comparison_rows(ctx.cohort,ctx.clean[model],ctx.clean[model],pred,pred,zero,zero,changed,zero,ctx.threshold,ident)
        path=directory/f'{model}__{policy}.parquet';store_prediction(path,pred,ctx.clean[model])
        pd.DataFrame(dict(target_index=np.flatnonzero(changed))).to_parquet(directory/f'{model}__{policy}_changed.parquet',index=False)
        evaluations.append(dict(model=model,policy=policy,prediction_file=path.name,status='complete'))
    for policy in ('detect-demand','detect-weather'):
        details=ctx.policy_details[policy]
        detect+=detection_rows(ctx.frame,pd.DataFrame(),details,ctx.start,ctx.end,dict(phase=ctx.phase,scenario_id='zero_control',family='zero_control',seed=0,policy=policy))
        details['provenance'].to_parquet(directory/f'{policy}_repairs.parquet',index=False,compression='zstd')
    pd.DataFrame(rows).to_parquet(directory/'metrics.parquet',index=False,compression='zstd');pd.DataFrame(comparisons).to_parquet(directory/'comparisons.parquet',index=False,compression='zstd');pd.DataFrame(detect).to_parquet(directory/'detection.parquet',index=False)
    ctx.check_truth()
    return commit_checkpoint(directory,ctx,evaluations,dict(family='zero_control',seed=0,count=46),started,time.perf_counter()-t)


def run_scenario(ctx,s,resume=False):
    directory=ctx.directory/s.id;previous=load_checkpoint(directory,ctx,resume)
    if previous:return previous
    started=now();t=time.perf_counter()
    observed,mask,events=inject(ctx.frame,s,ctx.start,ctx.end,ctx.candidates,ctx.cfg)
    affected,demand,weather=affected_inputs(mask,len(observed));a=affected[ctx.positions]
    if not a.any():raise ValueError(f'No affected cohort for {s.id}')
    during=np.zeros(len(observed),bool)
    for event in events:
        i=event['source_index'];k=2 if s.weather else 1;during[i+k:i+event['duration']+k]=True
    if not events:during=affected.copy()
    during=during[ctx.positions]
    directory.mkdir(parents=True);mask.to_parquet(directory/'mask.parquet',index=False,compression='zstd');write_json(directory/'events.json',events)
    # Structural per-feature propagation, including cancellation in numerical features.
    dependencies={}
    def shifted(v,k):
        z=np.zeros(len(v),bool);z[k:]=v[:-k];return z
    for k in ctx.c2['features']['demand_lags']:dependencies[f'demand_lag_{k}']=shifted(demand,k)
    for k in ctx.c2['features']['rolling_windows']:
        z=np.convolve(demand.astype(int),np.r_[0,np.ones(k,dtype=int)],mode='full')[:len(demand)]>0
        for stat in ('mean','std'):dependencies[f'demand_{stat}_{k}']=z
    dependencies['demand_change_1h']=shifted(demand,1)|shifted(demand,2)
    for col in OBS_COLUMNS[1:]:
        z=np.zeros(len(observed),bool);z[mask.loc[mask.column.eq(col),'source_index'].to_numpy(dtype=int)]=True
        dependencies[col+'_available']=shifted(z,2)
    for col in ('mean_temperature_c','heating_degree_c','cooling_degree_c'):dependencies[col]=shifted(weather,2)
    pd.DataFrame({k:v[ctx.positions] for k,v in dependencies.items()}).to_parquet(directory/'feature_dependencies.parquet',index=False,compression='zstd')
    write_json(directory/'feature_dependency_counts.json',{k:dict(full_grid=int(v.sum()),fixed_cohort=int(v[ctx.positions].sum())) for k,v in dependencies.items()})
    rows=[];comparisons=[];detections=[];checks=[];evaluations=[];raw_predictions={}
    pd.DataFrame(dict(target_index=np.flatnonzero(a),during=during[a])).to_parquet(directory/'affected.parquet',index=False)
    for policy in policies(s):
        if policy=='raw':repaired=observed;details=None
        else:repaired,details=recover(observed,policy,ctx.params,ctx.start,ctx.cfg)
        x=build_inputs(repaired,ctx.c2['features'],policy).iloc[ctx.positions].reset_index(drop=True)
        if details is not None and len(details['provenance']):details['provenance'].to_parquet(directory/f'{policy}_repairs.parquet',index=False,compression='zstd')
        if policy.startswith('detect-'):detections+=detection_rows(ctx.frame,mask,details,ctx.start,ctx.end,dict(phase=ctx.phase,scenario_id=s.id,family=s.family,seed=s.seed,policy=policy))
        if s.weather:
            for m in ('hist_gradient_boosting','random_forest'):
                same=not rows_differ(x[ctx.columns[m]],ctx.clean_inputs[ctx.columns[m]]).any()
                if not same: raise AssertionError('Weather negative control input changed')
                if policy=='raw':checks.append(dict(phase=ctx.phase,scenario_id=s.id,seed=s.seed,model=m,check='weather_input_invariance',passed=True))
        for model,p in model_policies(s):
            if p!=policy:continue
            pred,changed=predict(model,ctx.models.get(model),x,ctx.columns[model],ctx.c2['features'],ctx.clean_inputs[ctx.columns[model]],ctx.clean[model])
            if policy=='raw':raw_predictions[model]=pred
            pc=ctx.clean_policy_prediction(model,policy)
            ap=rows_differ(x[ctx.columns[model]],ctx.clean_policy(policy)[ctx.columns[model]])
            ma=model_affected(ctx,s,demand,weather,model);ident=identity(ctx,s,model,policy)
            rows+=metric_rows(ctx.cohort,pred,a,ma,ap,changed,during,ctx.threshold,ident)
            comparisons+=comparison_rows(ctx.cohort,ctx.clean[model],raw_predictions[model],pred,pc,a,ap,changed,during,ctx.threshold,ident,ctx.cfg['epsilon_mwh'])
            path=directory/f'{model}__{policy}.parquet';stored=store_prediction(path,pred,ctx.clean[model])
            # Explicit masks make every aggregate independently reconstructible.
            pd.DataFrame(dict(affected=a,model_affected=ma,policy_affected=ap,changed=changed,during=during)).to_parquet(directory/f'{model}__{policy}_cohorts.parquet',index=False,compression='zstd')
            evaluations.append(dict(model=model,policy=policy,prediction_file=path.name,status='complete',stored_values=stored,valid_n=int(np.isfinite(pred).sum())))
    pd.DataFrame(rows).to_parquet(directory/'metrics.parquet',index=False,compression='zstd');pd.DataFrame(comparisons).to_parquet(directory/'comparisons.parquet',index=False,compression='zstd')
    if detections:pd.DataFrame(detections).to_parquet(directory/'detection.parquet',index=False)
    if checks:pd.DataFrame(checks).to_parquet(directory/'controls.parquet',index=False)
    # Evaluation-only reconstruction error, never supplied to recovery.
    reconstruction=[]
    for path in directory.glob('*_repairs.parquet'):
        prov=pd.read_parquet(path);matched=mask.merge(prov,on=['source_index','column'],how='left',validate='one_to_one')
        finite=matched.recovered.notna();error=(matched.loc[finite,'recovered']-matched.loc[finite,'original']).abs()
        reconstruction.append(dict(policy=path.name.removesuffix('_repairs.parquet'),injected_cells=len(mask),recovered_cells=int(finite.sum()),source_mae=float(error.mean()) if len(error) else None))
    write_json(directory/'reconstruction.json',reconstruction)
    ctx.check_truth()
    source_indices=np.sort(mask.source_index.unique());run_starts=source_indices[np.r_[True,np.diff(source_indices)>1]]
    run_ends=source_indices[np.r_[np.diff(source_indices)>1,True]]
    metadata=dict(s.record(),run_id=ctx.fp,replicate_id=f'seed_{s.seed}',period=f'{ctx.start.year}-{ctx.end.year}',source='weather' if s.weather else 'demand',severity_unit='degC' if s.family=='temperature_bias' else 'fraction',events=events,event_count=len(events),realized_source_run_lengths=(run_ends-run_starts+1).tolist(),injected_cells=len(mask),injected_source_hours=int(mask.source_index.nunique()),natural_missing_cells=int(ctx.frame[list(OBS_COLUMNS)].isna().sum().sum()),affected_targets=int(a.sum()),mask_sha256=sha256_file(directory/'mask.parquet'),truth_sha256=ctx.truth_hash)
    statistics=[]
    stop=ctx.end-pd.Timedelta(hours=2 if s.weather else 168)
    for col in mask.column.unique():
        for year in range(ctx.start.year,ctx.end.year+1):
            eligible=(ctx.frame.datetime_utc>=ctx.start)&(ctx.frame.datetime_utc<=stop)&(ctx.frame.datetime_utc.dt.year==year)
            observed_n=int((eligible&ctx.frame[col].notna()).sum())
            part=mask.loc[mask.column.eq(col)&mask.source_index.isin(np.flatnonzero(eligible))]
            magnitudes=(part.injected-part.original).abs()/(part.original.abs() if col=='demand_mwh' else 1.)
            statistics.append(dict(column=col,year=year,observed_population=observed_n,natural_missing=int((eligible&ctx.frame[col].isna()).sum()),injected_cells=len(part),realized_rate=len(part)/observed_n if observed_n else None,magnitude_min=float(magnitudes.min()) if magnitudes.notna().any() else None,magnitude_max=float(magnitudes.max()) if magnitudes.notna().any() else None))
    write_json(directory/'realized_statistics.json',statistics)
    return commit_checkpoint(directory,ctx,evaluations,metadata,started,time.perf_counter()-t)


def run_phase(root,phase,resume=False):
    ctx=Context(root,phase)
    if phase!='pilot':
        spec=json.loads((ctx.out/'experiment_spec.json').read_text())
        if spec['fingerprint']!=ctx.fp:raise ValueError('Frozen experiment specification mismatch')
    run_controls(ctx,resume)
    scenarios=pilot_scenarios() if phase=='pilot' else enumerate_scenarios(ctx.cfg,[101] if phase=='replay' else None)
    started=now();t=time.perf_counter();counts=46
    for i,s in enumerate(scenarios,1):
        cp=run_scenario(ctx,s,resume);counts+=len(cp['evaluations'])
        if i==1 or i%10==0 or i==len(scenarios):print(f'{phase}: {i}/{len(scenarios)} scenarios, {counts} evaluations, {time.perf_counter()-t:.1f}s',flush=True)
    expected={'pilot':140,'holdout':4381,'replay':913}[phase]
    if counts!=expected:raise AssertionError((phase,counts,expected))
    result=dict(phase=phase,status='complete',specification_sha256=ctx.fp,started_at=started,completed_at=now(),wall_seconds=time.perf_counter()-t,realizations=len(scenarios),evaluations=counts,cohort_n=len(ctx.cohort),cohort_sha256=ctx.contract['cohort_sha256'],high_demand_threshold=ctx.threshold,contract=ctx.contract)
    write_json(ctx.directory/'phase_manifest.json',result)
    return result


def freeze(root):
    out=root/OUTPUT
    pilot=json.loads((out/'runs/pilot/phase_manifest.json').read_text())
    if pilot['evaluations']!=140 or pilot['status']!='complete':raise ValueError('Complete pilot required before freeze')
    ctx=Context(root,'holdout');path=out/'experiment_spec.json'
    spec=dict(fingerprint=ctx.fp,frozen_at=now(),contract=ctx.contract,pilot_fingerprint=pilot['specification_sha256'],pilot_cohort_sha256=pilot['cohort_sha256'],counts=ctx.cfg['expected'],prediction_storage='direct changed float64 values and explicit statuses; no arithmetic deltas',source_semantics='persistent history damage, no backfill',detector_controls='clean original plus same-policy no-injection counterfactual')
    if path.exists():
        old=json.loads(path.read_text())
        if old['fingerprint']!=ctx.fp:raise ValueError('Cannot overwrite a different frozen experiment')
        return old
    write_json(path,spec);print('Final experiment specification frozen:',ctx.fp,flush=True);return spec


def collect(root):
    out=root/OUTPUT;all_meta=[];phases={}
    for phase in ('pilot','holdout','replay'):
        directory=out/'runs'/phase
        if not (directory/'phase_manifest.json').exists():continue
        phases[phase]=json.loads((directory/'phase_manifest.json').read_text())
        for name in ('metrics','comparisons','detection','controls'):
            paths=sorted(directory.glob(f'*/{name}.parquet'))
            if paths:
                table=pd.concat([pd.read_parquet(p) for p in paths],ignore_index=True)
                table.to_parquet(directory/f'{name}.parquet',index=False,compression='zstd')
                if phase=='holdout':table.to_csv(out/({'detection':'detection_metrics','controls':'control_checks'}.get(name,name)+'.csv'),index=False)
        for p in sorted(directory.glob('*/checkpoint.json')):
            cp=json.loads(p.read_text())
            if phase=='holdout' and cp['metadata'].get('family')!='zero_control':all_meta.append(cp['metadata'])
    if all_meta:
        pd.DataFrame([{k:v for k,v in m.items() if k!='events'} for m in all_meta]).to_csv(out/'scenarios.csv',index=False)
        write_json(out/'scenario_manifest.json',dict(scenarios=all_meta,rng='PCG64 with SHA-256 canonical JSON / little-endian SeedSequence words'))
    manifest=dict(created_at=now(),versions=versions(),phases={p:{k:v for k,v in d.items() if k!='contract'} for p,d in phases.items()},preservation=preservation(root),workers=4,blas_threads=1,logical_evaluations=sum(d['evaluations'] for d in phases.values()),output_bytes=sum(p.stat().st_size for p in out.rglob('*') if p.is_file()),platform=platform.platform(),logical_cpu_count=os.cpu_count())
    write_json(out/'run_manifest.json',manifest);return manifest


def verify_replay(root,resume=False):
    result=run_phase(root,'replay',resume);out=root/OUTPUT
    a=out/'runs/holdout';b=out/'runs/replay';clean=pd.read_parquet(a/'clean_predictions.parquet');checks=[]
    for cpfile in sorted(b.glob('*/checkpoint.json')):
        cp=json.loads(cpfile.read_text());name=cpfile.parent.name
        if name!='zero_control':
            pd.testing.assert_frame_equal(pd.read_parquet(a/name/'mask.parquet'),pd.read_parquet(b/name/'mask.parquet'),check_exact=True)
        for e in cp['evaluations']:
            x=load_prediction(a/name/e['prediction_file'],clean[e['model']]);y=load_prediction(b/name/e['prediction_file'],clean[e['model']])
            if not np.array_equal(np.isfinite(x),np.isfinite(y)) or not np.allclose(x,y,rtol=1e-10,atol=1e-6,equal_nan=True):raise AssertionError('Reproducibility failure')
            suffix='_changed.parquet' if name=='zero_control' else '_cohorts.parquet'
            file=f"{e['model']}__{e['policy']}{suffix}"
            pd.testing.assert_frame_equal(pd.read_parquet(a/name/file),pd.read_parquet(b/name/file),check_exact=True)
            good=np.isfinite(x);checks.append(dict(scenario_id=name,model=e['model'],policy=e['policy'],n=len(x),max_abs_difference=float(np.max(np.abs(x[good]-y[good]))) if good.any() else 0.,statuses_equal=True))
    pd.DataFrame(checks).to_csv(out/'replay_checks.csv',index=False)
    write_json(out/'reproducibility_verification.json',dict(completed_at=now(),status='passed',evaluations=len(checks),max_abs_difference=max(r['max_abs_difference'] for r in checks),atol=1e-6,rtol=1e-10))
    assert len(checks)==913
    return result


def validate_artifacts(root,quick=False):
    """Reconstruct delivered forecasts without injection, recovery or model inference."""
    out=root/OUTPUT;protected=preservation(root);c2,c3=configuration(root);truth=load_frozen(root,c2['dataset'])
    source_truth=truth.set_index('datetime_utc').demand_mwh
    expected={'pilot':(pilot_scenarios(),140),'holdout':(enumerate_scenarios(c3),4381),'replay':(enumerate_scenarios(c3,[101]),913)}
    result={};total=0;negative=0;started=time.perf_counter()
    spec=json.loads((out/'experiment_spec.json').read_text())
    science={p.relative_to(root).as_posix():sha256_file(p) for p in sorted((root/'src/ercot_robust/robustness').glob('*.py'))}
    if science!=spec['contract']['science']:raise ValueError('Scientific code differs from frozen specification')
    if c3!=spec['contract']['config']:raise ValueError('Experiment configuration differs from frozen specification')
    for name,h in spec['contract']['models'].items():
        p=out/'models/hgb_C_clean_development_2022.joblib' if name=='hgb_C' else root/f'results/month2_benchmark/models/{name}.joblib'
        if sha256_file(p)!=h:raise ValueError('Fitted model checksum mismatch')
    if fingerprint(json.loads((out/'models/recovery_parameters_holdout.json').read_text()))!=spec['contract']['recovery_sha256']:raise ValueError('Recovery parameter checksum mismatch')
    for phase,(scenarios,want) in expected.items():
        directory=out/'runs'/phase;manifest=json.loads((directory/'phase_manifest.json').read_text());cohort=pd.read_parquet(directory/'cohort.parquet');clean=pd.read_parquet(directory/'clean_predictions.parquet')
        shared_hashes={name:sha256_file(directory/name) for name in ('cohort.parquet','clean_predictions.parquet')}
        if phase!='pilot' and manifest['specification_sha256']!=spec['fingerprint']:raise ValueError('Phase specification mismatch')
        if not np.array_equal(cohort.y_true,source_truth.reindex(pd.DatetimeIndex(cohort.target_time)).to_numpy()):raise AssertionError('Stored truth mismatch')
        if fingerprint(cohort.target_time.astype(str).tolist())!=manifest['cohort_sha256']:raise AssertionError('Cohort fingerprint mismatch')
        scenario_map={s.id:s for s in scenarios};wanted=set(scenario_map)|{'zero_control'}
        got={p.parent.name for p in directory.glob('*/checkpoint.json')}
        if got!=wanted:raise AssertionError(f'{phase} checkpoint inventory mismatch')
        count=0;metric_count=0;comparison_count=0
        zero_dir=directory/'zero_control';zero_predictions={(m,p):load_prediction(zero_dir/f'{m}__{p}.parquet',clean[m]) for m,p in controls()}
        for name in sorted(wanted):
            d=directory/name;cp=json.loads((d/'checkpoint.json').read_text())
            if cp['status']!='complete' or cp['specification_sha256']!=manifest['specification_sha256']:raise ValueError('Invalid completion checkpoint')
            if cp['scenario_id']!=name or cp['shared_artifacts']!=shared_hashes:raise ValueError('Checkpoint identity/shared artifacts mismatch')
            if name!='zero_control':
                scenario=scenario_map[name]
                if any(cp['metadata'][k]!=v for k,v in scenario.record().items() if k!='stations') or tuple(cp['metadata']['stations'])!=scenario.stations:raise ValueError('Checkpoint scenario/seed mismatch')
            for rel,h in cp['outputs'].items():
                if sha256_file(d/rel)!=h:raise ValueError(f'Artifact checksum mismatch: {d/rel}')
            pairs=controls() if name=='zero_control' else model_policies(scenario_map[name])
            if [(e['model'],e['policy']) for e in cp['evaluations']]!=pairs:raise AssertionError('Evaluation inventory mismatch')
            if phase=='holdout' and name!='zero_control' and scenario_map[name].weather:
                checks=pd.read_parquet(d/'controls.parquet');assert len(checks)==2 and checks.passed.all();negative+=len(checks)
            count+=len(pairs)
            if quick:continue
            if name!='zero_control':
                source_mask=pd.read_parquet(d/'mask.parquet')
                for col,part in source_mask.groupby('column'):
                    if not np.array_equal(part.original,truth[col].to_numpy()[part.source_index.to_numpy(dtype=int)]):raise AssertionError('Injection original values differ from immutable truth')
            stored_metrics=pd.read_parquet(d/'metrics.parquet');stored_comparisons=pd.read_parquet(d/'comparisons.parquet')
            preds={(m,p):load_prediction(d/f'{m}__{p}.parquet',clean[m]) for m,p in pairs}
            for m,p in pairs:
                if name=='zero_control':
                    masks={k:np.zeros(len(cohort),bool) for k in ['affected','model_affected','policy_affected','changed','during']}
                    ix=pd.read_parquet(d/f'{m}__{p}_changed.parquet').target_index.to_numpy(dtype=int);masks['changed'][ix]=True
                    ident=dict(phase=phase,scenario_id='zero_control',base_id='zero_control',seed=0,family='zero_control',severity=0.,duration=0,sign=0,stations='',model=m,policy=p)
                    raw=clean[m].to_numpy()
                else:
                    s=scenario_map[name];masks={k:v.to_numpy() for k,v in pd.read_parquet(d/f'{m}__{p}_cohorts.parquet').items()}
                    ident=dict(phase=phase,scenario_id=s.id,base_id=s.base_id,seed=s.seed,family=s.family,severity=s.severity,duration=s.duration,sign=s.sign,stations=','.join(s.stations),model=m,policy=p);raw=preds[(m,'raw')]
                rebuilt=pd.DataFrame(metric_rows(cohort,preds[(m,p)],masks['affected'],masks['model_affected'],masks['policy_affected'],masks['changed'],masks['during'],manifest['high_demand_threshold'],ident))
                old=stored_metrics.loc[stored_metrics.model.eq(m)&stored_metrics.policy.eq(p)].reset_index(drop=True)
                pd.testing.assert_frame_equal(rebuilt,old,check_dtype=False,rtol=1e-12,atol=1e-9)
                rebuilt_comp=pd.DataFrame(comparison_rows(cohort,clean[m].to_numpy(),raw,preds[(m,p)],zero_predictions[(m,p)],masks['affected'],masks['policy_affected'],masks['changed'],masks['during'],manifest['high_demand_threshold'],ident))
                old_comp=stored_comparisons.loc[stored_comparisons.model.eq(m)&stored_comparisons.policy.eq(p)].reset_index(drop=True)
                pd.testing.assert_frame_equal(rebuilt_comp,old_comp,check_dtype=False,rtol=1e-12,atol=1e-9)
                metric_count+=len(rebuilt);comparison_count+=len(rebuilt_comp)
        if count!=want:raise AssertionError((phase,count,want))
        result[phase]=dict(evaluations=count,realizations=len(scenarios),metric_rows_rebuilt=metric_count,comparison_rows_rebuilt=comparison_count);total+=count
        print(f'Validated {phase}: {count} evaluations'+(' (hash/inventory checks)' if quick else ' (all metrics reconstructed)'),flush=True)
    if total!=5434 or negative!=770:raise AssertionError('Completion count mismatch')
    replay=json.loads((out/'reproducibility_verification.json').read_text())
    if replay['status']!='passed' or replay['evaluations']!=913:raise AssertionError('Reproducibility verification missing')
    final=dict(status='passed',completed_at=now(),quick=quick,phases=result,total_evaluations=total,weather_negative_controls=negative,preservation=protected,seconds=time.perf_counter()-started)
    write_json(out/('quick_validation.json' if quick else 'artifact_validation.json'),final)
    return final
