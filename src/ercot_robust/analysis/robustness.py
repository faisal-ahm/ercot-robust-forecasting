"""Saved-artifact analysis. No model fitting, injection, or result selection by error."""
from pathlib import Path
import json
import shutil
import subprocess
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from ercot_robust.robustness.evaluation import load_prediction
from ercot_robust.robustness.experiments import OUTPUT,write_json,now
from ercot_robust.robustness.scenarios import STATION_KEYS
from ercot_robust.utils.manifest import sha256_file

NAMES={'ridge':'Ridge-F','hist_gradient_boosting':'HGB-B','random_forest':'RF-B','hgb_C':'HGB-C','persistence':'Persistence','seasonal_naive_daily':'Daily naive','seasonal_naive_weekly':'Weekly naive'}
COLORS={'raw':'#333b48','W-FF6':'#e39528','W-D24':'#8b5aa8','W-SP':'#16887a','W-AVG':'#c75b67','D-FF3':'#e39528','D-D24':'#8b5aa8','D-W168':'#ba565d','D-MIX':'#16887a','detect-demand':'#16887a','detect-weather':'#16887a'}
ALL_STATIONS=','.join(STATION_KEYS)


def seed_summary(table,values):
    keys=['base_id','family','severity','duration','sign','stations','model','policy','period','cohort']
    data=table.loc[~table.family.eq('zero_control')].copy()
    if data.groupby(keys,dropna=False).size().ne(5).any():raise ValueError('A summary group does not contain exactly five seeds')
    g=data.groupby(keys,dropna=False)[values]
    summary=g.agg(['mean','std','median','min','max','count'])
    summary.columns=[f'{a}__{b}' for a,b in summary.columns]
    for col in values:
        summary[f'{col}__undefined_n']=5-summary.pop(f'{col}__count')
    return summary.reset_index()


def style():
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.titlesize':11,'axes.labelsize':10,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.alpha':.18,'figure.facecolor':'white','savefig.facecolor':'white','pdf.fonttype':42})


def save(fig,out,name):
    fig.savefig(out/f'{name}.png',dpi=180,bbox_inches='tight')
    fig.savefig(out/f'{name}.pdf',bbox_inches='tight')
    plt.close(fig)


def line(ax,data,x,value,policies=None,xscale=1.):
    for policy in policies or list(data.policy.unique()):
        selected=data.loc[data.policy.eq(policy)]
        if selected.empty:continue
        g=selected.groupby(x)[value].agg(['mean','std']).sort_index()
        xx=g.index.to_numpy(dtype=float)*xscale;yy=g['mean'].to_numpy();sd=g['std'].fillna(0).to_numpy()
        ax.plot(xx,yy,'o-',lw=1.6,ms=4,label=policy,color=COLORS[policy])
        ax.fill_between(xx,yy-sd,yy+sd,alpha=.12,color=COLORS[policy])
    ax.set_ylabel('Conditional MAE (MWh)' if value=='mae' else 'Forecast coverage (%)' if value=='coverage_pct' else value)


def analyze(root):
    root=Path(root);out=root/OUTPUT;run=out/'runs/holdout';figs=out/'figures';figs.mkdir(exist_ok=True)
    metrics=pd.read_parquet(run/'metrics.parquet');comp=pd.read_parquet(run/'comparisons.parquet');detection=pd.read_parquet(run/'detection.parquet')
    source_summaries(root)
    seed_summary(metrics,['intended_n','n','coverage_pct','mae','rmse','mean_signed_error','p95_absolute_error']).to_csv(out/'metrics_seed_summary.csv',index=False)
    seed_summary(comp,['raw_mae','recovered_mae','recovered_excess_mae','recovery_pct','restored_n','restoration_pct','coverage_change_pp','restored_recovered_mae','restored_clean_mae','restored_excess_mae','incremental_policy_mae','clean_detector_excess_mae']).to_csv(out/'comparisons_seed_summary.csv',index=False)
    cohort=pd.read_parquet(run/'cohort.parquet');clean=pd.read_parquet(run/'clean_predictions.parquet')
    clean_rows=metrics.loc[metrics.family.eq('zero_control')&metrics.policy.eq('raw')&metrics.period.eq('pooled')&metrics.cohort.eq('all')]
    clean_rows[['model','n','mae','rmse','coverage_pct']].to_csv(out/'clean_reference_summary.csv',index=False)
    affected=metrics.loc[metrics.period.eq('pooled')&metrics.cohort.eq('affected')&~metrics.family.eq('zero_control')].copy()
    paired=comp.loc[comp.period.eq('pooled')&comp.cohort.eq('affected')&~comp.family.eq('zero_control')]
    style()
    fig,axes=plt.subplots(2,2,figsize=(10.5,6.5),layout='constrained')
    for j,model in enumerate(['ridge','hgb_C']):
        a=affected.loc[affected.family.eq('weather_random')&affected.model.eq(model)]
        for i,value in enumerate(['mae','coverage_pct']):
            line(axes[i,j],a,'severity',value,xscale=100)
            axes[i,j].set_xlabel('Deleted temperature cells (%)');axes[i,j].set_title(NAMES[model]+' - affected targets')
            if value=='coverage_pct':axes[i,j].set_ylim(-3,103)
        axes[0,j].legend(fontsize=8,ncols=2)
    fig.suptitle('Random temperature missingness: accuracy and availability',weight='bold')
    save(fig,figs,'weather_missingness')
    # All 15 station subsets at the common 24-hour duration; never rank subsets by error.
    subset=affected.loc[affected.family.isin(['weather_single','weather_multi'])&affected.duration.eq(24)]
    subset_order=sorted(subset.stations.unique(),key=lambda x:(len(x.split(',')),x))
    labels=['+'.join({'dfw':'D','houston':'H','austin':'A','san_antonio':'S'}[s] for s in x.split(',')) for x in subset_order]
    fig,axes=plt.subplots(2,2,figsize=(10.5,9),layout='constrained')
    for j,model in enumerate(['ridge','hgb_C']):
        policies=['raw','W-FF6','W-D24','W-SP']+(['W-AVG'] if model=='ridge' else [])
        for i,value in enumerate(['mae','coverage_pct']):
            table=subset.loc[subset.model.eq(model)].groupby(['stations','policy'])[value].mean().unstack().reindex(index=subset_order,columns=policies)
            cmap=plt.get_cmap('YlGnBu').copy();cmap.set_bad('#e9e9e9')
            im=axes[i,j].imshow(table.to_numpy(),aspect='auto',cmap=cmap,vmin=0,vmax=100 if value=='coverage_pct' else None)
            axes[i,j].grid(False);axes[i,j].set_xticks(range(len(policies)),policies,rotation=20);axes[i,j].set_yticks(range(len(labels)),labels)
            axes[i,j].set_title(NAMES[model]+(' - conditional MAE' if i==0 else ' - coverage (%)'))
            fig.colorbar(im,ax=axes[i,j],fraction=.035,pad=.025)
    fig.suptitle('24-hour station outages: five-seed means\nD = DFW, H = Houston, A = Austin, S = San Antonio; gray = no forecasts',weight='bold')
    save(fig,figs,'station_outages')
    # Duration effects are separate from station-subset comparisons.
    fig,axes=plt.subplots(2,2,figsize=(10.5,6.5),layout='constrained')
    for j,model in enumerate(['ridge','hgb_C']):
        data=affected.loc[affected.family.eq('weather_single')&affected.stations.eq('dfw')&affected.model.eq(model)]
        for i,value in enumerate(['mae','coverage_pct']):
            line(axes[i,j],data,'duration',value);axes[i,j].set_xlabel('DFW outage duration (hours)');axes[i,j].set_title(NAMES[model])
            if value=='coverage_pct':axes[i,j].set_ylim(-3,103)
        axes[0,j].legend(fontsize=8,ncols=2)
    fig.suptitle('Single-station duration effects (DFW)',weight='bold');save(fig,figs,'outage_duration')
    # Propagation uses the actual seed-101 January event and saved structural masks.
    chosen=affected.loc[affected.family.eq('demand_gap')&affected.duration.eq(24)&affected.seed.eq(101)].scenario_id.iloc[0]
    event=json.loads((run/chosen/'events.json').read_text())[0];s=event['source_index'];deps=pd.read_parquet(run/chosen/'feature_dependencies.parquet');cols=[c for c in deps if c.startswith('demand_')]
    window=np.arange(s,s+205);lookup=pd.Series(np.arange(len(cohort)),index=cohort.source_index).reindex(window)
    matrix=np.full((len(cols),len(window)),np.nan);valid=lookup.notna().to_numpy();matrix[:,valid]=deps.iloc[lookup.dropna().astype(int)][cols].to_numpy().T
    fig,axes=plt.subplots(2,2,figsize=(11.2,7.2),layout='constrained')
    cmap=plt.get_cmap('Blues').copy();cmap.set_bad('#dddddd')
    axes[0,0].imshow(matrix,aspect='auto',interpolation='nearest',cmap=cmap,vmin=0,vmax=1,extent=[0,205,len(cols),0]);axes[0,0].grid(False)
    axes[0,0].set_yticks(np.arange(len(cols))+.5,[x.replace('demand_','') for x in cols],fontsize=8);axes[0,0].set_xlabel('Target hours after source onset');axes[0,0].set_title('Saved input dependencies: 24-hour gap')
    for ax,model,value in [(axes[0,1],'hist_gradient_boosting','mae'),(axes[1,0],'ridge','coverage_pct')]:
        data=affected.loc[affected.family.eq('demand_gap')&affected.model.eq(model)]
        line(ax,data,'duration',value);ax.set_xlabel('Demand gap duration (hours)');ax.set_title(NAMES[model]+' - affected targets');ax.legend(fontsize=7,ncols=2)
    post=metrics.loc[metrics.period.eq('pooled')&metrics.cohort.eq('after')&metrics.family.eq('demand_gap')&metrics.model.eq('hist_gradient_boosting')]
    line(axes[1,1],post,'duration','mae');axes[1,1].set_xlabel('Demand gap duration (hours)');axes[1,1].set_title('HGB-B after telemetry resumes');axes[1,1].legend(fontsize=7,ncols=2)
    fig.suptitle('Demand gaps persist in lag and rolling inputs after observations resume',weight='bold');save(fig,figs,'demand_propagation')
    # Signed bias and balanced spike magnitudes; sign is retained, never averaged away.
    fig,axes=plt.subplots(2,3,figsize=(12,7),layout='constrained')
    selections=[('demand_spikes','hist_gradient_boosting',None),('demand_bias','hist_gradient_boosting',None),('temperature_bias','ridge','dfw'),('demand_spikes','ridge',None),('demand_bias','ridge',None),('temperature_bias','ridge',ALL_STATIONS)]
    for ax,(family,model,stations) in zip(axes.flat,selections):
        a=affected.loc[affected.family.eq(family)&affected.model.eq(model)].copy()
        if stations is not None:a=a.loc[a.stations.eq(stations)].copy()
        a['magnitude']=a.severity*(a.sign if family!='demand_spikes' else 1)*(1 if family=='temperature_bias' else 100)
        line(ax,a,'magnitude','mae');ax.legend(fontsize=8)
        ax.set_xlabel('Signed temperature bias (C)' if family=='temperature_bias' else 'Signed demand bias (%)' if family=='demand_bias' else 'Balanced spike magnitude (%)')
        ax.set_title(NAMES[model]+' / '+('all stations' if stations==ALL_STATIONS else stations if stations else family.replace('demand_','')))
    fig.suptitle('Numerical corruption: detector policies can help or hurt',weight='bold');save(fig,figs,'numerical_corruption')
    # Detection results and clean-reference costs.
    fig,axes=plt.subplots(2,2,figsize=(11,7),layout='constrained')
    zero=detection.loc[detection.family.eq('zero_control')]
    axes[0,0].bar(range(len(zero)),100*zero.alert_rate,color='#567c9d');axes[0,0].set_xticks(range(len(zero)),[x.replace('_temp_c','').replace('demand_mwh','demand') for x in zero.column],rotation=20)
    axes[0,0].set_ylabel('Clean observed-cell alert rate (%)');axes[0,0].set_title('Alerts are not verified real-world faults')
    base=comp.loc[comp.family.eq('zero_control')&comp.policy.str.startswith('detect-')&comp.period.eq('pooled')&comp.cohort.eq('all')]
    axes[0,1].barh(range(len(base)),base.clean_detector_excess_mae,color=['#b4555c' if x>0 else '#16887a' for x in base.clean_detector_excess_mae]);axes[0,1].set_yticks(range(len(base)),[NAMES[m]+(' / temp' if p=='detect-weather' else ' / demand') for m,p in zip(base.model,base.policy)],fontsize=8);axes[0,1].axvline(0,color='black',lw=.8);axes[0,1].set_xlabel('MAE change on clean inputs (MWh)');axes[0,1].set_title('Detector cost against original clean forecast')
    meta=affected[['scenario_id','severity','sign','stations','family']].drop_duplicates('scenario_id')
    dd=detection.loc[~detection.family.eq('zero_control')].merge(meta.drop(columns='family'),on='scenario_id',validate='many_to_one')
    for family in ['demand_spikes','demand_bias']:
        a=dd.loc[dd.family.eq(family)].groupby('severity').agg(tp=('tp','sum'),fn=('fn','sum'))
        axes[1,0].plot(a.index*100,100*a.tp/(a.tp+a.fn),'o-',label=family.replace('demand_',''))
    axes[1,0].set_xlabel('Demand corruption magnitude (%)');axes[1,0].set_ylabel('Injected-cell recall (%)');axes[1,0].set_title('Pooled descriptive detection counts');axes[1,0].legend()
    for scope in ['dfw',ALL_STATIONS]:
        a=dd.loc[dd.family.eq('temperature_bias')&dd.stations.eq(scope)].groupby('severity').agg(tp=('tp','sum'),fn=('fn','sum'))
        axes[1,1].plot(a.index,100*a.tp/(a.tp+a.fn),'o-',label='DFW only' if scope=='dfw' else 'All four stations')
    axes[1,1].set_xlabel('Absolute temperature bias (C)');axes[1,1].set_ylabel('Injected-cell recall (%)');axes[1,1].set_title('Common bias can evade spatial checks');axes[1,1].legend()
    fig.suptitle('Detection quality and the cost of false alerts',weight='bold');save(fig,figs,'detector_controls')
    dd.to_csv(out/'detection_scenario_details.csv',index=False)
    trace_inventory=[]
    for family,model,policy,width,name in [('weather_multi','ridge','W-SP',40,'traces_weather'),('demand_gap','hist_gradient_boosting','D-D24',215,'traces_demand')]:
        selection=affected.loc[affected.family.eq(family)&affected.duration.eq(24)&affected.seed.eq(101)]
        if family=='weather_multi':selection=selection.loc[selection.stations.eq(ALL_STATIONS)]
        scenario=selection.scenario_id.iloc[0];events=json.loads((run/scenario/'events.json').read_text())
        predictions={p:load_prediction(run/scenario/f'{model}__{p}.parquet',clean[model]) for p in ('raw',policy)}
        fig,axes=plt.subplots(2,2,figsize=(11,6.8),layout='constrained')
        for ax,month in zip(axes.flat,[1,4,7,10]):
            event=next(e for e in events if pd.Timestamp(e['start']).month==month);start=pd.Timestamp(event['start']);source=event['source_index']
            target_window=np.arange(source-6,source+width);idx=pd.Series(np.arange(len(cohort)),index=cohort.source_index).reindex(target_window);keep=idx.notna().to_numpy();indices=idx.dropna().astype(int).to_numpy();xx=target_window-source
            for label,values,color,ls in [('Truth',cohort.y_true.to_numpy(),'#9aa2a9','-'),('Clean',clean[model].to_numpy(),'#1f4e79','--'),('Raw',predictions['raw'],COLORS['raw'],'-'),(policy,predictions[policy],COLORS[policy],'-')]:
                yy=np.full(len(xx),np.nan);yy[keep]=values[indices];ax.plot(xx,yy,lw=1.3,color=color,ls=ls,label=label)
            offset=2 if family=='weather_multi' else 1;ax.axvspan(offset,24+offset,color='#e39528',alpha=.14);ax.set_title(start.strftime('%Y-%m-%d %H:%M UTC'));ax.set_xlabel('Target hours after source onset');ax.set_ylabel('Demand (MWh)');ax.legend(fontsize=8,ncols=2)
            trace_inventory.append(dict(figure=name,scenario_id=scenario,source_start=str(start),model=model,policy=policy,selection='seed 101; first January/April/July/October event; maximum severity'))
        fig.suptitle(NAMES[model]+': '+('24-hour all-station outage' if family=='weather_multi' else '24-hour demand gap')+'; gaps denote unavailable or excluded targets',weight='bold');save(fig,figs,name)
    write_json(out/'trace_inventory.json',trace_inventory)
    # Explicit supporting tables used in the report, all retaining seed rows.
    selections=[]
    def select(label,family,**conditions):
        a=affected.loc[affected.family.eq(family)]
        for k,v in conditions.items():a=a.loc[a[k].eq(v)]
        a=a.copy();a['case']=label;selections.append(a)
    select('Temperature deletion 40%','weather_random',severity=.4)
    select('All-station outage 24h','weather_multi',duration=24,stations=ALL_STATIONS)
    select('Demand gap 24h','demand_gap',duration=24)
    select('Demand spikes 20%','demand_spikes',severity=.2)
    select('Demand bias +20%','demand_bias',severity=.2,sign=1)
    select('All-station bias +5C','temperature_bias',severity=5.,sign=1,stations=ALL_STATIONS)
    examples=pd.concat(selections,ignore_index=True);examples.to_csv(out/'report_case_seed_values.csv',index=False)
    examples.groupby(['case','model','policy'],dropna=False)[['mae','rmse','coverage_pct','intended_n']].agg(['mean','std','min','max']).to_csv(out/'report_case_summary.csv')
    base.to_csv(out/'clean_detector_forecast_cost.csv',index=False)
    paired.loc[paired.restored_n.gt(0)].to_csv(out/'restored_forecast_accuracy.csv',index=False)
    sources={name:sha256_file(run/name) for name in ('metrics.parquet','comparisons.parquet','detection.parquet')}
    figures={p.name:sha256_file(p) for p in sorted(figs.glob('*'))}
    write_json(out/'analysis_manifest.json',dict(created_at=now(),source_sha256=sources,figures=figures,summary='Mean, sample SD (ddof=1), median, min/max and undefined counts across five paired seeds. Raw five-seed values remain in metrics/comparisons. Shading is one descriptive SD, not a confidence interval.',trace_rule='Seed 101; first January, April, July, October event; selected without forecast errors.'))
    audit_supporting_artifacts(root)
    print(f'Analysis complete: {len(figures)//2} figures, paired five-seed summaries and restored-forecast tables.',flush=True)


def build_report(root):
    root=Path(root);report=root/'reports/monthly/2026-11_progress_report.tex'
    if not report.exists():raise FileNotFoundError('The delivered November LaTeX source is required')
    engine=shutil.which('pdflatex')
    if not engine:raise RuntimeError('Install a LaTeX distribution (MiKTeX or TeX Live) with pdflatex, then rerun this stage')
    for _ in range(2):
        result=subprocess.run([engine,'-interaction=nonstopmode','-halt-on-error',report.name],cwd=report.parent,capture_output=True,text=True)
        if result.returncode:raise RuntimeError(result.stdout[-6000:]+result.stderr)
    for suffix in ('.aux','.log','.out','.toc'):
        report.with_suffix(suffix).unlink(missing_ok=True)
    print('Built reports/monthly/2026-11_progress_report.pdf',flush=True)


def source_summaries(root):
    """Expose station/year and pooled realized rates plus source-repair diagnostics."""
    out=Path(root)/OUTPUT;statistics=[];reconstruction=[]
    for path in sorted((out/'runs/holdout').glob('*/realized_statistics.json')):
        cp=json.loads((path.parent/'checkpoint.json').read_text());meta=cp['metadata']
        identity={k:meta[k] for k in ('scenario_id','base_id','family','seed','severity','duration','sign')}
        data=pd.DataFrame(json.loads(path.read_text()))
        statistics.extend(dict(identity,**row) for row in data.to_dict('records'))
        for col,part in data.groupby('column'):
            n=int(part.observed_population.sum());count=int(part.injected_cells.sum())
            statistics.append(dict(identity,column=col,year='pooled',observed_population=n,natural_missing=int(part.natural_missing.sum()),injected_cells=count,realized_rate=count/n if n else None,magnitude_min=part.magnitude_min.min(),magnitude_max=part.magnitude_max.max()))
        n=int(data.observed_population.sum());count=int(data.injected_cells.sum())
        statistics.append(dict(identity,column='all_injected_variables',year='pooled',observed_population=n,natural_missing=int(data.natural_missing.sum()),injected_cells=count,realized_rate=count/n if n else None,magnitude_min=data.magnitude_min.min(),magnitude_max=data.magnitude_max.max()))
        mask=pd.read_parquet(path.parent/'mask.parquet');repairable=int((mask.column.eq('demand_mwh')|mask.column.str.endswith('_temp_c')).sum())
        for row in json.loads((path.parent/'reconstruction.json').read_text()):
            reconstruction.append(dict(identity,**row,repairable_injected_cells=repairable,repair_coverage_pct=100*row['recovered_cells']/repairable if repairable else None,source_error_unit='degC' if meta['source']=='weather' else 'MWh',error_population='injected cells with a recorded finite repair; excludes missed numerical faults'))
    pd.DataFrame(statistics).to_csv(out/'realized_failure_statistics.csv',index=False)
    pd.DataFrame(reconstruction).to_csv(out/'source_reconstruction.csv',index=False)


def audit_supporting_artifacts(root):
    """Audit saved repair donors, numerical detection counts and aggregate exports."""
    from ercot_robust.robustness.experiments import configuration
    from ercot_robust.features.dataset import load_frozen
    from ercot_robust.robustness.recovery import detector
    root=Path(root);out=root/OUTPUT;c2,c3=configuration(root);truth=load_frozen(root,c2['dataset'])
    totals=dict(scenarios=0,repairs=0,donors=0,detection_rows=0,aggregate_tables=0)
    for phase in ('pilot','holdout','replay'):
        run=out/'runs'/phase;start=pd.Timestamp('2022-01-01T00:00Z' if phase=='pilot' else c3['holdout_start']);end=pd.Timestamp('2022-12-31T23:00Z' if phase=='pilot' else c3['holdout_end'])
        frame=truth.loc[truth.datetime_utc<=end].reset_index(drop=True);params=json.loads((out/'models'/f"recovery_parameters_{'pilot' if phase=='pilot' else 'holdout'}.json").read_text())
        months=frame.datetime_utc.dt.month.to_numpy();first=int(np.searchsorted(frame.datetime_utc,start))
        for cpfile in sorted(run.glob('*/checkpoint.json')):
            directory=cpfile.parent;observed=frame.copy();mask=pd.read_parquet(directory/'mask.parquet') if directory.name!='zero_control' else pd.DataFrame(columns=['source_index','column','original','injected'])
            for col,part in mask.groupby('column'):
                observed.loc[part.source_index.to_numpy(dtype=int),col]=part.injected.to_numpy()
            arrays={c:observed[c].to_numpy() for c in observed if c not in ('datetime_utc','datetime_local')}
            flags_by_policy={}
            for path in directory.glob('*_repairs.parquet'):
                policy=path.name.removesuffix('_repairs.parquet');prov=pd.read_parquet(path)
                if prov.duplicated(['source_index','column']).any():raise AssertionError('Duplicate repair record')
                flagged={(int(i),c) for i,c in prov.loc[prov.detector_flag,['source_index','column']].itertuples(index=False,name=None)}
                flags_by_policy[policy]=flagged
                for row in prov.itertuples():
                    donors=json.loads(row.donors);i=row.source_index
                    if i<first:raise AssertionError('Pre-period source was repaired')
                    estimates=[]
                    for j,col in donors:
                        if j>i or j<0 or (j,col) in flagged or not np.isfinite(arrays[col][j]):raise AssertionError('Noncausal, hidden or flagged repair donor')
                        if row.method=='spatial':
                            if j!=i or col==row.column:raise AssertionError('Invalid simultaneous spatial donor')
                            target=list(STATION_KEYS).index(row.column.removesuffix('_temp_c'));source=list(STATION_KEYS).index(col.removesuffix('_temp_c'))
                            estimate=arrays[col][j]+params['offsets'][months[i]-1][target][source]
                        else:
                            if col!=row.column:raise AssertionError('Wrong temporal donor variable')
                            if row.method=='day24' and i-j!=24:raise AssertionError('Wrong daily lag')
                            if row.method=='week168' and i-j!=168:raise AssertionError('Wrong weekly lag')
                            if row.method=='seasonal_mix' and i-j not in (24,168):raise AssertionError('Wrong mixture lag')
                            if row.method=='forward_fill' and not 0<i-j<= (6 if col.endswith('temp_c') else 3):raise AssertionError('Forward-fill age violation')
                            estimate=arrays[col][j]
                        estimates.append(estimate);totals['donors']+=1
                    if estimates:
                        if not np.isclose(np.mean(estimates),row.recovered,rtol=1e-12,atol=1e-9):raise AssertionError('Repaired value does not match received donors')
                    elif row.method!='unresolved' or np.isfinite(row.recovered):raise AssertionError('Repair lacks a valid provenance')
                    totals['repairs']+=1
            if (directory/'detection.parquet').exists():
                detected=pd.read_parquet(directory/'detection.parquet')
                active=((frame.datetime_utc>=start)&(frame.datetime_utc<=end)).to_numpy()
                for policy,parts in detected.groupby('policy'):
                    source='weather' if policy=='detect-weather' else 'demand';flags,detectable=detector(observed,source,params,start)
                    cols=[s+'_temp_c' for s in STATION_KEYS] if source=='weather' else ['demand_mwh']
                    saved=flags_by_policy.get(policy,set())
                    actual={(int(i),col) for j,col in enumerate(cols) for i in np.flatnonzero(flags[:,j])}
                    if saved!=actual:raise AssertionError('Saved flags do not match raw-stream detector')
                    for row in parts.itertuples():
                        j=cols.index(row.column);finite=active&np.isfinite(frame[row.column]);labels=np.zeros(len(frame),bool);labels[mask.loc[mask.column.eq(row.column),'source_index'].to_numpy(dtype=int)]=True
                        counts={'tp':int((finite&labels&flags[:,j]).sum()),'fp':int((finite&~labels&flags[:,j]).sum()),'fn':int((finite&labels&~flags[:,j]).sum()),'tn':int((finite&~labels&~flags[:,j]).sum()),'observed_n':int(finite.sum()),'undetectable_n':int((finite&~detectable[:,j]).sum())}
                        for k,v in counts.items():
                            if getattr(row,k)!=v:raise AssertionError('Detection confusion count mismatch')
                        ratios={'precision':counts['tp']/(counts['tp']+counts['fp']) if counts['tp']+counts['fp'] else np.nan,'recall':counts['tp']/(counts['tp']+counts['fn']) if counts['tp']+counts['fn'] else np.nan,'false_positive_rate':counts['fp']/(counts['fp']+counts['tn']) if counts['fp']+counts['tn'] else np.nan,'alert_rate':(counts['tp']+counts['fp'])/counts['observed_n'] if counts['observed_n'] else np.nan}
                        for k,v in ratios.items():
                            if not np.isclose(getattr(row,k),v,equal_nan=True):raise AssertionError('Detection ratio mismatch')
                        totals['detection_rows']+=1
            totals['scenarios']+=1
        for name in ('metrics','comparisons','detection','controls'):
            parts=sorted(run.glob(f'*/{name}.parquet'))
            if not parts:continue
            rebuilt=pd.concat([pd.read_parquet(p) for p in parts],ignore_index=True);saved=pd.read_parquet(run/f'{name}.parquet')
            pd.testing.assert_frame_equal(rebuilt,saved,check_exact=True)
            if phase=='holdout':
                csv=out/({'detection':'detection_metrics','controls':'control_checks'}.get(name,name)+'.csv')
                # CSV round trips represent empty text as NaN, so normalize string columns only.
                parsed=pd.read_csv(csv,keep_default_na=False,low_memory=False)
                if list(parsed.columns)!=list(saved.columns) or len(parsed)!=len(saved):raise AssertionError('CSV shape mismatch')
                for col in saved:
                    if pd.api.types.is_numeric_dtype(saved[col]) and not pd.api.types.is_bool_dtype(saved[col]):
                        np.testing.assert_allclose(pd.to_numeric(parsed[col],errors='coerce'),saved[col],rtol=1e-12,atol=1e-9,equal_nan=True)
                    else:
                        if parsed[col].fillna('').astype(str).tolist()!=saved[col].fillna('').astype(str).tolist():raise AssertionError('CSV value mismatch')
            totals['aggregate_tables']+=1
        print('Audited received-source repair donors and detection/aggregate metrics:',phase,flush=True)
    result=dict(status='passed',completed_at=now(),**totals)
    write_json(out/'supporting_validation.json',result);return result
