"""Fixed experimental design; random streams never depend on model or policy."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from itertools import combinations
import hashlib
import json
import numpy as np
import pandas as pd
from ercot_robust.acquisition.noaa import STATIONS
from ercot_robust.features.weather import WEATHER_SUFFIXES

STATION_KEYS = tuple(STATIONS)
TEMPS = tuple(f'{s}_temp_c' for s in STATION_KEYS)
OBS_COLUMNS = ('demand_mwh',) + tuple(f'{s}_{v}' for s in STATION_KEYS for v in WEATHER_SUFFIXES)
WEATHER_MODELS = ('ridge', 'hgb_C')
DEMAND_MODELS = ('hist_gradient_boosting', 'random_forest', 'ridge', 'persistence', 'seasonal_naive_daily', 'seasonal_naive_weekly')


def fingerprint(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def rng_for(*keys):
    digest = hashlib.sha256(json.dumps(keys, separators=(',', ':'), ensure_ascii=True).encode()).digest()
    words = np.frombuffer(digest, dtype='<u4').tolist()
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(words)))


@dataclass(frozen=True)
class Scenario:
    family: str
    severity: float
    duration: int
    stations: tuple[str, ...] = ()
    sign: int = 0
    seed: int = 101

    @property
    def base_id(self):
        return self.family + '_' + fingerprint({k:v for k,v in asdict(self).items() if k != 'seed'})[:12]

    @property
    def id(self):
        return f'{self.base_id}_s{self.seed}'

    def record(self):
        return dict(asdict(self), scenario_id=self.id, base_id=self.base_id)

    @property
    def weather(self):
        return self.family in ('weather_random', 'weather_single', 'weather_multi', 'temperature_bias')

    @property
    def numerical(self):
        return self.family in ('demand_spikes', 'demand_bias', 'temperature_bias')


def enumerate_scenarios(cfg, seeds=None):
    out = []
    for seed in cfg['seeds'] if seeds is None else seeds:
        for p in cfg['missing_rates']: out.append(Scenario('weather_random', p, 0, STATION_KEYS, seed=seed))
        for s in STATION_KEYS:
            for d in cfg['single_durations']: out.append(Scenario('weather_single', 1., d, (s,), seed=seed))
        for size in (2,3,4):
            for subset in combinations(STATION_KEYS, size):
                for d in cfg['multi_durations']: out.append(Scenario('weather_multi', 1., d, subset, seed=seed))
        for d in cfg['demand_durations']: out.append(Scenario('demand_gap', 1., d, seed=seed))
        for a in cfg['demand_magnitudes']:
            out.append(Scenario('demand_spikes', a, 1, seed=seed))
            for sign in (-1,1): out.append(Scenario('demand_bias', a, cfg['block_duration'], sign=sign, seed=seed))
        for stations in [(s,) for s in STATION_KEYS] + [STATION_KEYS]:
            for a in cfg['temperature_magnitudes']:
                for sign in (-1,1): out.append(Scenario('temperature_bias', a, cfg['block_duration'], stations, sign, seed))
    return out


def pilot_scenarios():
    return [Scenario('weather_random',.2,0,STATION_KEYS), Scenario('weather_single',1.,24,('austin',)),
            Scenario('weather_multi',1.,6,('dfw','houston')), Scenario('weather_multi',1.,24,STATION_KEYS),
            Scenario('demand_gap',1.,24), Scenario('demand_spikes',.2,1),
            Scenario('demand_bias',.2,24,sign=1), Scenario('temperature_bias',5.,24,STATION_KEYS,1)]


def policies(scenario):
    if scenario.family == 'demand_gap': return ('raw','D-FF3','D-D24','D-W168','D-MIX')
    if scenario.numerical: return ('raw', 'detect-weather' if scenario.weather else 'detect-demand')
    return ('raw','W-FF6','W-D24','W-SP','W-AVG')


def model_policies(scenario):
    models = WEATHER_MODELS if scenario.weather else DEMAND_MODELS
    return [(m,p) for p in policies(scenario) for m in models if p != 'W-AVG' or m=='ridge']


def controls():
    items = [(m,'raw') for m in (*DEMAND_MODELS,'hgb_C')]
    items += [(m,p) for p in ('W-FF6','W-D24','W-SP') for m in WEATHER_MODELS] + [('ridge','W-AVG')]
    items += [(m,p) for p in ('D-FF3','D-D24','D-W168','D-MIX') for m in DEMAND_MODELS]
    items += [(m,'detect-demand') for m in DEMAND_MODELS] + [(m,'detect-weather') for m in WEATHER_MODELS]
    assert len(items)==46 and len(set(items))==46
    return items


def onset_candidates(frame, start, end, duration=24, tail=168):
    ts = pd.DatetimeIndex(frame.datetime_utc)
    good = np.isfinite(frame[['demand_mwh',*TEMPS]].to_numpy()).all(axis=1)
    # Consecutive source hours; the source grid is checked by the caller.
    full = np.convolve(good.astype(int), np.ones(duration,dtype=int), mode='valid') == duration
    valid = np.r_[full, np.zeros(duration-1,dtype=bool)]
    out = {}
    first = pd.Timestamp(start).tz_convert('UTC')
    last = pd.Timestamp(end).tz_convert('UTC')
    month = first.normalize().replace(day=1)
    while month <= last:
        nxt = month + pd.offsets.MonthBegin(1)
        lo=max(first,month); hi=min(last,nxt-pd.Timedelta(hours=1))-pd.Timedelta(hours=duration-1+tail)
        pos=np.flatnonzero(valid & (ts>=lo) & (ts<=hi))
        if not len(pos): raise ValueError(f'No eligible block onset in {month:%Y-%m}; placement rules were not relaxed')
        out[month.strftime('%Y-%m')]=pos
        month=nxt
    return out


def sample_onsets(candidates, seed, period):
    return [int(rng_for('block-onsets', period, seed, month).choice(pos)) for month,pos in sorted(candidates.items())]


def inject(frame, scenario, start, end, candidates, cfg):
    """Return an independent source copy and sparse, auditable injection records."""
    out=frame.copy(deep=True)
    ts=pd.DatetimeIndex(frame.datetime_utc)
    period=f'{pd.Timestamp(start).year}-{pd.Timestamp(end).year}'
    records=[]; events=[]
    def change(pos,col,kind,sign=0):
        pos=np.asarray(pos,dtype=int)
        pos=pos[np.isfinite(frame[col].to_numpy()[pos])]
        if not len(pos): return
        old=frame[col].to_numpy()[pos]
        value=np.full(len(pos),np.nan) if kind=='missing' else old*(1+sign*scenario.severity) if col=='demand_mwh' else old+sign*scenario.severity
        out.loc[out.index[pos],col]=value
        for i,a,b in zip(pos,old,value): records.append((int(i),col,float(a),float(b)))
    if scenario.severity==0:
        return out,pd.DataFrame(columns=['source_index','column','original','injected']),events
    if scenario.family=='weather_random':
        for col in TEMPS:
            for year in range(pd.Timestamp(start).year,pd.Timestamp(end).year+1):
                pos=np.flatnonzero((ts>=pd.Timestamp(start))&(ts<=pd.Timestamp(end)-pd.Timedelta(hours=2))&(ts.year==year)&np.isfinite(frame[col]))
                order=rng_for('weather-cells',period,scenario.seed,col,year).permutation(pos)
                change(order[:int(np.floor(scenario.severity*len(pos)))],col,'missing')
    elif scenario.family=='demand_spikes':
        for year in range(pd.Timestamp(start).year,pd.Timestamp(end).year+1):
            pos=np.flatnonzero((ts>=pd.Timestamp(start))&(ts<=pd.Timestamp(end)-pd.Timedelta(hours=168))&(ts.year==year)&np.isfinite(frame.demand_mwh))
            selected=rng_for('demand-spike-cells',period,scenario.seed,year).permutation(pos)[:int(np.floor(cfg['spike_rate']*len(pos)))]
            signs=np.array([-1,1]*(len(selected)//2)+([int(rng_for('odd-sign',period,scenario.seed,year).choice([-1,1]))] if len(selected)%2 else []))
            rng_for('spike-signs',period,scenario.seed,year).shuffle(signs)
            for sign in (-1,1): change(selected[signs==sign],'demand_mwh','numeric',sign)
    else:
        for onset in sample_onsets(candidates,scenario.seed,period):
            pos=np.arange(onset,onset+scenario.duration)
            events.append(dict(start=str(ts[onset]),end=str(ts[pos[-1]]),source_index=onset,duration=scenario.duration))
            if scenario.weather:
                for station in scenario.stations:
                    cols=[f'{station}_temp_c'] if scenario.numerical else [f'{station}_{v}' for v in WEATHER_SUFFIXES]
                    for col in cols: change(pos,col,'numeric' if scenario.numerical else 'missing',scenario.sign)
            else: change(pos,'demand_mwh','numeric' if scenario.numerical else 'missing',scenario.sign)
    mask=pd.DataFrame(records,columns=['source_index','column','original','injected']).sort_values(['source_index','column']).reset_index(drop=True)
    assert not mask.duplicated(['source_index','column']).any()
    return out,mask,events


def affected_inputs(mask,n):
    """Structural footprints, not outcomes or model residuals."""
    demand=np.zeros(n,dtype=bool); weather=np.zeros(n,dtype=bool)
    if len(mask):
        demand[mask.loc[mask.column.eq('demand_mwh'),'source_index'].unique().astype(int)]=True
        weather[mask.loc[mask.column.isin(TEMPS),'source_index'].unique().astype(int)]=True
    affected=np.zeros(n,dtype=bool)
    if demand.any():
        affected |= np.convolve(demand.astype(int), np.r_[0,np.ones(168,dtype=int)],mode='full')[:n]>0
    affected[2:] |= weather[:-2]
    return affected,demand,weather
