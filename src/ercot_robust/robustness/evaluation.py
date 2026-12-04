"""Fixed denominators, matched comparisons, and exact changed-value storage."""
from __future__ import annotations
import hashlib
import numpy as np
import pandas as pd
from ercot_robust.modeling.metrics import regression_metrics


def index_hash(indices):
    return hashlib.sha256(np.asarray(indices,dtype='<i8').tobytes()).hexdigest()


def score(y,p,mask):
    good=np.asarray(mask,bool)&np.isfinite(p)&np.isfinite(y)
    return regression_metrics(np.asarray(y)[good],np.asarray(p)[good])


def scopes(cohort,affected,policy_affected,changed,during,threshold):
    n=len(cohort);all_=np.ones(n,bool);high=cohort.y_true.to_numpy()>=threshold
    out=[('pooled','all',all_),('pooled','affected',affected),('pooled','high_demand',high),
         ('pooled','affected_high_demand',affected&high),('pooled','during',affected&during),
         ('pooled','after',affected&~during),('pooled','policy_affected',policy_affected),
         ('pooled','outside_affected_changed',~affected&changed)]
    for year in sorted(cohort.target_time.dt.year.unique()):
        year_mask=(cohort.target_time.dt.year==year).to_numpy()
        out += [(str(year),'all',year_mask),(str(year),'affected',year_mask&affected)]
    return out


def metric_rows(cohort,pred,affected,model_affected,policy_affected,changed,during,threshold,identity):
    y=cohort.y_true.to_numpy();valid=np.isfinite(pred)
    rows=[]
    for period,label,mask in scopes(cohort,affected,policy_affected,changed,during,threshold):
        n=int(mask.sum()); a=int((mask&affected).sum()); av=int((mask&affected&valid).sum())
        row=dict(identity,period=period,cohort=label,cohort_sha256=index_hash(np.flatnonzero(mask)),intended_n=n,
                 affected_n=a,model_affected_n=int((mask&model_affected).sum()),affected_valid_n=av,
                 unavailable_n=int((mask&~valid).sum()),coverage_pct=100*int((mask&valid).sum())/n if n else np.nan,
                 affected_coverage_pct=100*av/a if a else np.nan,unavailable_reason='missing_required_input' if (mask&~valid).any() else '')
        row.update(score(y,pred,mask));rows.append(row)
    return rows


def comparison_rows(cohort,clean,raw,recovered,policy_clean,affected,policy_affected,changed,during,threshold,identity,epsilon=1e-6):
    y=cohort.y_true.to_numpy(); rows=[]
    for period,label,mask in scopes(cohort,affected,policy_affected,changed,during,threshold):
        if label not in ('all','affected','high_demand','outside_affected_changed'): continue
        c=np.isfinite(clean);r=np.isfinite(raw);v=np.isfinite(recovered);pc=np.isfinite(policy_clean)
        cr=mask&c&r;cv=mask&c&v;tri=mask&c&r&v;pp=mask&pc&v;cp=mask&c&pc
        restored=mask&~r&v&c;lost=mask&r&~v
        a=score(y,clean,cr);b=score(y,raw,cr);rc=score(y,recovered,cv);cc=score(y,clean,cv)
        tc=score(y,clean,tri);tr=score(y,raw,tri);tv=score(y,recovered,tri)
        clean_policy=score(y,policy_clean,pp); damaged_policy=score(y,recovered,pp)
        det_base=score(y,policy_clean,cp); orig_base=score(y,clean,cp)
        restored_rec=score(y,recovered,restored);restored_clean=score(y,clean,restored)
        denom=tr['mae']-tc['mae']
        reason='empty_three_way_cohort' if not tri.any() else 'no_positive_loss' if not denom>epsilon else ''
        row=dict(identity,period=period,cohort=label,intended_n=int(mask.sum()),pair_raw_n=int(cr.sum()),pair_recovered_n=int(cv.sum()),
                 pair_raw_sha256=index_hash(np.flatnonzero(cr)),pair_recovered_sha256=index_hash(np.flatnonzero(cv)),
                 clean_mae_on_raw=a['mae'],raw_mae=b['mae'],raw_degradation_pct=100*(b['mae']-a['mae'])/a['mae'] if a['mae']>epsilon else np.nan,
                 clean_mae_on_recovered=cc['mae'],recovered_mae=rc['mae'],recovered_excess_mae=rc['mae']-cc['mae'],
                 triple_n=int(tri.sum()),triple_sha256=index_hash(np.flatnonzero(tri)),triple_clean_mae=tc['mae'],triple_raw_mae=tr['mae'],triple_recovered_mae=tv['mae'],
                 recovery_pct=100*(tr['mae']-tv['mae'])/denom if not reason else np.nan,recovery_undefined_reason=reason,
                 restored_n=int(restored.sum()),lost_n=int(lost.sum()),raw_unavailable_n=int((mask&~r).sum()),
                 restoration_pct=100*restored.sum()/(mask&~r).sum() if (mask&~r).any() else np.nan,
                 coverage_change_pp=100*((mask&v).sum()-(mask&r).sum())/mask.sum() if mask.any() else np.nan,
                 restored_sha256=index_hash(np.flatnonzero(restored)),restored_recovered_mae=restored_rec['mae'],restored_recovered_rmse=restored_rec['rmse'],
                 restored_clean_mae=restored_clean['mae'],restored_clean_rmse=restored_clean['rmse'],restored_excess_mae=restored_rec['mae']-restored_clean['mae'],
                 restored_excess_rmse=restored_rec['rmse']-restored_clean['rmse'],policy_pair_n=int(pp.sum()),policy_pair_sha256=index_hash(np.flatnonzero(pp)),
                 policy_clean_mae=clean_policy['mae'],policy_corrupt_mae=damaged_policy['mae'],incremental_policy_mae=damaged_policy['mae']-clean_policy['mae'],
                 clean_detector_pair_n=int(cp.sum()),clean_detector_mae=det_base['mae'],original_clean_mae=orig_base['mae'],clean_detector_excess_mae=det_base['mae']-orig_base['mae'])
        rows.append(row)
    return rows


def store_prediction(path,pred,clean):
    """Store actual float64 values, never subtraction/addition deltas."""
    pred=np.asarray(pred,dtype=np.float64);clean=np.asarray(clean,dtype=np.float64)
    changed=pred.view(np.uint64)!=clean.view(np.uint64)
    indices=np.flatnonzero(changed).astype(np.int32)
    pd.DataFrame(dict(target_index=indices,y_pred=pred[indices],valid=np.isfinite(pred[indices]))).to_parquet(path,index=False,compression='zstd')
    restored=load_prediction(path,clean)
    if not np.array_equal(restored.view(np.uint64),pred.view(np.uint64)): raise AssertionError('Prediction storage is not lossless')
    return len(indices)


def load_prediction(path,clean):
    table=pd.read_parquet(path);out=np.asarray(clean,dtype=np.float64).copy(); ix=table.target_index.to_numpy(dtype=int)
    if len(np.unique(ix))!=len(ix) or (ix<0).any() or (ix>=len(out)).any(): raise ValueError('Invalid prediction target indices')
    values=table.y_pred.to_numpy(dtype=np.float64)
    if not np.array_equal(np.isfinite(values),table.valid.to_numpy(dtype=bool)): raise ValueError('Prediction status/value mismatch')
    out[ix]=values
    return out


def detection_rows(frame,mask,details,start,end,identity):
    active=((frame.datetime_utc>=pd.Timestamp(start))&(frame.datetime_utc<=pd.Timestamp(end))).to_numpy();rows=[]
    for j,col in enumerate(details['columns']):
        observed=np.isfinite(frame[col].to_numpy())&active
        labels=np.zeros(len(frame),bool)
        if len(mask): labels[mask.loc[mask.column.eq(col),'source_index'].to_numpy(dtype=int)]=True
        flags=details['flags'][:,j]
        tp=int((observed&labels&flags).sum());fp=int((observed&~labels&flags).sum());fn=int((observed&labels&~flags).sum());tn=int((observed&~labels&~flags).sum())
        rows.append(dict(identity,column=col,observed_n=int(observed.sum()),tp=tp,fp=fp,fn=fn,tn=tn,
                         precision=tp/(tp+fp) if tp+fp else np.nan,recall=tp/(tp+fn) if tp+fn else np.nan,
                         false_positive_rate=fp/(fp+tn) if fp+tn else np.nan,alert_rate=float(flags[observed].mean()) if observed.any() else np.nan,
                         undetectable_n=int((observed&~details['detectable'][:,j]).sum())))
    return rows
