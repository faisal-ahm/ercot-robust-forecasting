"""Causal, nonrecursive source repair. No truth or injection-mask arguments."""
from __future__ import annotations
import warnings
import numpy as np
import pandas as pd
from ercot_robust.robustness.scenarios import TEMPS, STATION_KEYS


def lag(x,k):
    out=np.full_like(np.asarray(x,dtype=float),np.nan)
    if k<len(x): out[k:]=x[:-k]
    return out


def finite_mean(x):
    a=np.asarray(x,dtype=float); count=np.isfinite(a).sum(axis=1)
    return np.divide(np.nansum(a,axis=1),count,out=np.full(len(a),np.nan),where=count>0)


def demand_scores(values):
    previous=lag(values,1)
    seasonal=finite_mean(np.column_stack([lag(values,24),lag(values,168)]))
    return np.column_stack([np.abs(values-previous)/np.maximum(np.abs(previous),1.), np.abs(values-seasonal)/np.maximum(np.abs(seasonal),1.)])


def temperature_scores(values,months,offsets):
    result=np.full((len(values),4,2),np.nan)
    for j in range(4):
        donors=np.column_stack([values[:,k]+np.asarray(offsets)[months-1,j,k] for k in range(4) if k!=j])
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',RuntimeWarning)
            center=np.nanmedian(donors,axis=1)
        center[np.isfinite(donors).sum(axis=1)<2]=np.nan
        result[:,j,0]=np.abs(values[:,j]-center)
        result[:,j,1]=np.abs(values[:,j]-lag(values[:,j],24))
    return result


def calibrate(frame,end,cfg):
    x=frame.loc[frame.datetime_utc<=pd.Timestamp(end)].copy()
    w=x[list(TEMPS)].to_numpy(); months=x.datetime_utc.dt.month.to_numpy()
    offsets=np.full((12,4,4),np.nan); counts=np.zeros((12,4,4),int)
    for j in range(4):
        for k in range(4):
            diff=w[:,j]-w[:,k]; all_good=np.isfinite(diff)
            fallback=float(np.median(diff[all_good])) if all_good.sum()>=cfg['offset_min_pairs'] else np.nan
            for month in range(1,13):
                good=all_good&(months==month);counts[month-1,j,k]=good.sum()
                offsets[month-1,j,k]=np.median(diff[good]) if good.sum()>=cfg['offset_min_pairs'] else fallback
    def quantile(v,q):
        v=np.asarray(v);v=v[np.isfinite(v)]
        if not len(v): raise ValueError('Detector component has no valid development calibration scores')
        return float(np.quantile(v,q))
    q=cfg['detector_quantiles']; ds=demand_scores(x.demand_mwh.to_numpy());ws=temperature_scores(w,months,offsets)
    return dict(calibration_end=str(pd.Timestamp(end)), calibration_rows=len(x),offsets=offsets.tolist(),offset_pair_counts=counts.tolist(),
                demand_thresholds=[quantile(ds[:,0],q['demand_change']),quantile(ds[:,1],q['demand_seasonal'])],
                temperature_thresholds=[[quantile(ws[:,j,0],q['temperature_spatial']),quantile(ws[:,j,1],q['temperature_temporal'])] for j in range(4)],
                quantiles=q,recipe='raw-stream scores; simultaneous flags; no recursive repaired donors')


def detector(frame,source,parameters,start):
    active=(frame.datetime_utc>=pd.Timestamp(start)).to_numpy()
    if source=='demand':
        values=frame.demand_mwh.to_numpy(); scores=demand_scores(values)
        flags=(scores>np.asarray(parameters['demand_thresholds'])).any(axis=1)|(values<=0)|np.isinf(values)
        flags &= active & ~np.isnan(values)
        return flags[:,None],np.isfinite(scores).any(axis=1)[:,None]&active[:,None]
    values=frame[list(TEMPS)].to_numpy()
    scores=temperature_scores(values,frame.datetime_utc.dt.month.to_numpy(),parameters['offsets'])
    flags=(scores>np.asarray(parameters['temperature_thresholds'])).any(axis=2)|np.isinf(values)
    flags &= active[:,None]&~np.isnan(values)
    return flags,np.isfinite(scores).any(axis=2)&active[:,None]


def temporal_donors(v,max_age):
    idx=np.arange(len(v));good=np.isfinite(v)
    last=np.maximum.accumulate(np.where(good,idx,-1))
    valid=(last>=0)&(idx-last<=max_age)
    ff=np.where(valid,v[np.maximum(last,0)],np.nan)
    return ff,np.where(valid,last,-1)


def recover(frame,policy,parameters,start,cfg,*,provenance=True):
    out=frame.copy(deep=True); n=len(frame)
    active=(frame.datetime_utc>=pd.Timestamp(start)).to_numpy()
    weather=policy.startswith('W-') or policy=='detect-weather'
    cols=list(TEMPS) if weather else ['demand_mwh']
    flags=np.zeros((n,len(cols)),bool);detectable=np.zeros_like(flags)
    if policy.startswith('detect-'):
        flags,detectable=detector(frame,'weather' if weather else 'demand',parameters,start)
    raw=frame[cols].to_numpy(dtype=float,copy=True)
    raw[flags]=np.nan
    effective='W-SP' if policy=='detect-weather' else 'D-MIX' if policy=='detect-demand' else policy
    repaired=raw.copy(); method=np.full(raw.shape,'',dtype=object)
    donor_records={}; idx=np.arange(n); months=frame.datetime_utc.dt.month.to_numpy()
    if effective in ('raw','W-AVG'):
        return out,dict(flags=flags,detectable=detectable,columns=cols,provenance=pd.DataFrame())
    for j,col in enumerate(cols):
        v=raw[:,j]; need=active&~np.isfinite(v)
        ff,ffidx=temporal_donors(v,cfg['weather_ff_hours'] if weather else cfg['demand_ff_hours'])
        d=lag(v,24);w=lag(v,168)
        est=np.full(n,np.nan);chosen=np.full(n,'',dtype=object)
        if effective=='W-SP':
            donors=np.column_stack([raw[:,k]+np.asarray(parameters['offsets'])[months-1,j,k] for k in range(4) if k!=j])
            est=finite_mean(donors);chosen[np.isfinite(est)]='spatial'
        if effective in ('W-SP','W-D24','D-D24'):
            use=~np.isfinite(est)&np.isfinite(d);est[use]=d[use];chosen[use]='day24'
        elif effective=='D-W168':
            use=np.isfinite(w);est[use]=w[use];chosen[use]='week168'
        elif effective=='D-MIX':
            est=finite_mean(np.column_stack([d,w]));chosen[np.isfinite(est)]='seasonal_mix'
        use=~np.isfinite(est)&np.isfinite(ff);est[use]=ff[use];chosen[use]='forward_fill'
        repaired[need,j]=est[need];method[need,j]=chosen[need]
        if provenance:
            for i in np.flatnonzero(need):
                m=chosen[i] if np.isfinite(est[i]) else 'unresolved'
                if m=='spatial':
                    ks=[k for k in range(4) if k!=j and np.isfinite(raw[i,k]) and np.isfinite(parameters['offsets'][months[i]-1][j][k])]
                    donors=[(int(i),cols[k]) for k in ks]
                elif m=='day24': donors=[(int(i-24),col)]
                elif m=='week168': donors=[(int(i-168),col)]
                elif m=='seasonal_mix': donors=[(int(i-k),col) for k in (24,168) if i>=k and np.isfinite(v[i-k])]
                elif m=='forward_fill': donors=[(int(ffidx[i]),col)]
                else: donors=[]
                donor_records[(int(i),col)]=(float(repaired[i,j]),m,donors,bool(flags[i,j]))
    # No pre-period repair or retrospective alteration.
    repaired[~active]=frame.loc[~active,cols].to_numpy()
    out.loc[:,cols]=repaired
    import json
    prov=pd.DataFrame([(i,c,v,m,json.dumps(d,separators=(',',':')),f) for (i,c),(v,m,d,f) in donor_records.items()],columns=['source_index','column','recovered','method','donors','detector_flag'])
    return out,dict(flags=flags,detectable=detectable,columns=cols,provenance=prov)
