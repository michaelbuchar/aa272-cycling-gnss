#!/usr/bin/env python3
"""AA272 supplementary checks for report Appendices D and E.

Prerequisite: run python3 reproduce.py with the private archives beside it.
Then run: python3 supplementary_reanalysis.py --archive gps_bike_full.zip --data-dir outputs

Outputs contain only aggregate signal statistics, alignment errors and counts;
no latitude/longitude locations, tracks, or original NMEA sentences are written.
Wahoo timestamps in outputs/wahoo_track.csv have ALREADY been shifted -43 s.
This script undoes that shift only for an independent offset sweep.
No surveyed reference or independent raw-pseudorange position solution is used.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import zipfile

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

LAPS = [
    ('L1', '2026-11-29 14:23:26', '2026-11-29 14:30:31'),
    ('L2', '2026-11-29 14:32:21', '2026-11-29 14:38:50'),
    ('L3', '2026-11-29 14:42:25', '2026-11-29 14:48:32'),
    ('L4', '2026-11-29 14:50:12', '2026-11-29 14:56:44'),
]
PLACEMENTS = {
    'L1': {'samsung': 'Handlebars', 'pixel_2': 'Saddlebag', 'pixel_3': 'Thigh', 'huawei': 'Jersey'},
    'L2': {'samsung': 'Jersey', 'pixel_2': 'Handlebars', 'pixel_3': 'Saddlebag', 'huawei': 'Thigh'},
    'L3': {'samsung': 'Thigh', 'pixel_2': 'Jersey', 'pixel_3': 'Handlebars', 'huawei': 'Saddlebag'},
    'L4': {'samsung': 'Saddlebag', 'pixel_2': 'Thigh', 'pixel_3': 'Jersey', 'huawei': 'Handlebars'},
}
PHONES = ('samsung', 'pixel_2', 'pixel_3', 'huawei')
COMPLETE = PHONES[:3]
HUAWEI_SHIFT_MS = 619_318_800_000
FIX_SHIFT_MS = -43_000
R_EARTH_M = 6_371_000.0


def lap_bounds():
    return [(lap, int(pd.Timestamp(a, tz='America/Los_Angeles').timestamp()*1000),
             int(pd.Timestamp(b, tz='America/Los_Angeles').timestamp()*1000))
            for lap, a, b in LAPS]


def get_number(a, index, default=np.nan):
    try:
        return float(a[index]) if a[index] else default
    except (IndexError, ValueError, TypeError):
        return default


def parse_statuses(archive):
    """Respect Status satellite-index resets; preserve per-epoch membership."""
    rows, epochs = [], []
    with zipfile.ZipFile(archive) as z:
        for phone in PHONES:
            names = [n for n in z.namelist() if f'/{phone}/' in n and n.endswith('.txt')
                     and 'rnx_data' not in n and not n.startswith('__MACOSX/')]
            if len(names) != 1:
                raise ValueError(f'Expected one {phone} GNSS Logger TXT in {archive}: {names}')
            latest_ms, epoch_id = None, -1
            with z.open(names[0]) as f:
                for binary_line in f:
                    if not binary_line or binary_line[0] in (35, 0):
                        continue
                    fields = binary_line.decode('utf-8', 'replace').rstrip('\r\n').split(',')
                    kind = fields[0]
                    if kind == 'Status':
                        try:
                            satindex = int(fields[3]); const = int(fields[4]); svid = int(fields[5])
                            cn0 = float(fields[7])
                        except (IndexError, ValueError):
                            continue
                        ts = get_number(fields, 1)
                        if np.isfinite(ts) and phone == 'huawei' and ts < 1.5e12:
                            ts += HUAWEI_SHIFT_MS
                        if not np.isfinite(ts) or ts < 1.7e12:
                            ts = latest_ms
                        if satindex == 0:
                            epoch_id += 1
                            epochs.append((phone, epoch_id, ts))
                        if epoch_id < 0 or ts is None or not np.isfinite(ts):
                            continue
                        freq = get_number(fields, 6)
                        if const == 1 and cn0 > 0 and (not np.isfinite(freq) or abs(freq-1575420000)<2e6):
                            elev = get_number(fields, 9)
                            rows.append((phone, epoch_id, ts, svid, cn0, elev))
                    else:
                        # Match reproduce.py's latest plausible preceding logger timestamp.
                        if kind == 'Fix':
                            ts = get_number(fields, 8)
                            if phone == 'huawei' and fields[1] == 'GPS' and ts < 1.5e12:
                                ts += HUAWEI_SHIFT_MS
                        else:
                            ts = get_number(fields, 1)
                        if np.isfinite(ts) and 1.7e12 < ts < 1.9e12:
                            latest_ms = ts
    result = pd.DataFrame(rows, columns=['phone','epoch','t','svid','cn0','elev'])
    result['lap'] = ''
    for lap, start, end in lap_bounds():
        mask = (result.t >= start+FIX_SHIFT_MS) & (result.t < end+FIX_SHIFT_MS)
        result.loc[mask, 'lap'] = lap
    result = result[result.lap != ''].copy()
    result['placement'] = [PLACEMENTS[lap][phone] for phone, lap in zip(result.phone, result.lap)]
    return result


def summarize_status(status, out):
    # Pooled satellite-row medians and equal-weight epoch median of sat medians.
    grouped = status.groupby(['phone','lap','placement'], sort=True)
    pooled = grouped.cn0.agg(pooled='median', observations='size').reset_index()
    epochs = status.groupby(['phone','lap','placement','epoch'], sort=True).cn0.median().reset_index(name='epoch_cn0')
    epoch_summary = epochs.groupby(['phone','lap','placement'], sort=True).epoch_cn0.agg(
        per_epoch='median', epochs='size').reset_index()
    table = pooled.merge(epoch_summary, on=['phone','lap','placement'])
    table['difference_dbhz'] = table.per_epoch-table.pooled
    table.to_csv(out/'epoch_vs_pooled.csv', index=False, float_format='%.5f')

    # Compare the same satellite ID in each phone's different laps; descriptive, not simultaneous.
    sat = status[status.phone.isin(COMPLETE)].groupby(['phone','placement','svid'], sort=True).cn0.median().reset_index()
    hb = sat[sat.placement=='Handlebars'][['phone','svid','cn0']].rename(columns={'cn0':'cn0_handlebars'})
    other = sat[sat.placement!='Handlebars'].merge(hb, on=['phone','svid'])
    other['contrast_dbhz'] = other.cn0 - other.cn0_handlebars
    other.to_csv(out/'satellite_id_pairs.csv',index=False,float_format='%.5f')
    sat_summary = other.groupby('placement').contrast_dbhz.agg(median='median',n_pairs='size').reset_index()
    sat_summary.to_csv(out/'satellite_id_summary.csv', index=False, float_format='%.5f')

    # Cell-level additive least squares: intercept + 3 phone + 3 lap + 3 position coefficients.
    data = table.sort_values(['phone','lap']).copy()
    columns = ['intercept']+[f'phone_{p}' for p in PHONES[1:]]+[f'lap_{x}' for x,_,_ in LAPS[1:]]+[f'placement_{p}' for p in ('Jersey','Thigh','Saddlebag')]
    X = np.column_stack([np.ones(len(data))] +
        [(data.phone==p).astype(int).to_numpy() for p in PHONES[1:]] +
        [(data.lap==x).astype(int).to_numpy() for x,_,_ in LAPS[1:]] +
        [(data.placement==p).astype(int).to_numpy() for p in ('Jersey','Thigh','Saddlebag')])
    b, *_ = np.linalg.lstsq(X, data.per_epoch.to_numpy(), rcond=None)
    rank = int(np.linalg.matrix_rank(X))
    pd.DataFrame({'coefficient':columns,'value_dbhz':b}).to_csv(out/'cell_level_model.csv',index=False,float_format='%.6f')
    (out/'model_notes.txt').write_text(
        f'{len(data)} phone-lap cells; {X.shape[1]} coefficients; rank {rank}; '
        f'{len(data)-rank} residual degrees of freedom.\n'
        'Baseline phone=samsung, lap=L1, placement=Handlebars.\n'
        'Response: per-epoch GPS L1 C/N0 median in each phone-position lap.\n'
        'Model is descriptive; DO NOT interpret coefficients as causal or calculate naive p-values.\n')

    # Elevation distribution (the Status field is receiver-reported satellite elevation).
    sub = status[status.phone.isin(COMPLETE)].copy()
    sub = sub[(sub.elev >= 0) & (sub.elev <= 90)].copy()
    sub['elevation_bin'] = pd.cut(sub.elev,bins=[0,20,40,60,90],include_lowest=True,
                                  labels=['0-20','20-40','40-60','60-90'])
    eb = sub.groupby(['placement','elevation_bin'], observed=True).cn0.agg(median_cn0='median', n='size').reset_index()
    eb.to_csv(out/'elevation_bins.csv',index=False,float_format='%.4f')
    fig,ax=plt.subplots(figsize=(7.2,3.8))
    for placement, g in eb.groupby('placement'):
        g = g.set_index('elevation_bin').reindex(['0-20','20-40','40-60','60-90'])
        ax.plot(['0-20','20-40','40-60','60-90'],g.median_cn0,marker='o',label=placement)
    ax.set(xlabel='Reported satellite elevation (degrees)',ylabel='Median GPS L1 C/N0 (dB-Hz)',
           title='Satellite elevation sensitivity (three complete phones)')
    ax.grid(alpha=.25);ax.legend(frameon=False,ncol=4,fontsize=8)
    fig.tight_layout();fig.savefig(out/'elevation_bins.png',dpi=150);plt.close(fig)
    return table,sat_summary,b,columns


def separations(wahoo, phone, offset_sec):
    """Interpolate phone only through <=2.5 s intervals; Wahoo unshifted in input."""
    wt = wahoo.t.to_numpy(dtype=float) + offset_sec*1000
    ft = phone.t.to_numpy(dtype=float)
    if len(wt)==0 or len(ft)<2:
        return np.array([])
    j = np.searchsorted(ft,wt,side='left').clip(1,len(ft)-1)
    span = ft[j]-ft[j-1]
    valid = (wt>=ft[0]) & (wt<=ft[-1]) & (span < 2500) & (span>0)
    if not valid.any():return np.array([])
    t = wt[valid]
    plat = np.interp(t,ft,phone.lat.to_numpy())
    plon = np.interp(t,ft,phone.lon.to_numpy())
    wa = wahoo.iloc[np.flatnonzero(valid)]
    lat1=np.deg2rad(wa.lat.to_numpy()); lat2=np.deg2rad(plat)
    aa=np.sin((lat2-lat1)/2)**2 + np.cos(lat1)*np.cos(lat2)*np.sin(np.deg2rad(plon-wa.lon.to_numpy())/2)**2
    return 2*R_EARTH_M*np.arcsin(np.sqrt(np.clip(aa,0,1)))


def analyze_offsets(data_dir,out):
    aligned = pd.read_csv(data_dir/'wahoo_track.csv')
    wahoo=aligned.copy();wahoo['t']=wahoo.t-FIX_SHIFT_MS  # restore original Wahoo FIT clock once
    phones={ph:pd.read_csv(data_dir/f'{ph}_gps.csv').drop_duplicates('t').sort_values('t') for ph in PHONES}
    results, curves = [], []
    for lap, start, end in lap_bounds():
        w = wahoo[(wahoo.t>=start)&(wahoo.t<end)].copy().sort_values('t')
        for ph in PHONES:
            if lap=='L4' and ph=='huawei': continue
            p = phones[ph]
            # Keep a generous time buffer around each lap, enough for all candidate shifts.
            p = p[(p.t>=start-80_000)&(p.t<end+80_000)].copy()
            v = []
            for shift in range(-55,-30):
                d=separations(w,p,shift)
                v.append((shift, float(np.median(d)) if len(d) else np.nan, len(d)))
                curves.append((ph,lap,shift,v[-1][1],v[-1][2]))
            optimum=min((r for r in v if np.isfinite(r[1])),key=lambda r:r[1])
            at43=next(r for r in v if r[0]==-43)
            results.append((ph,lap,PLACEMENTS[lap][ph],optimum[0],optimum[1],at43[1],at43[2]))
    curve=pd.DataFrame(curves,columns=['phone','lap','shift_s','median_m','matched'])
    summary=pd.DataFrame(results,columns=['phone','lap','placement','best_shift_s','best_median_m','median_at_minus43_m','matched_at_minus43'])
    curve.to_csv(out/'offset_sweep.csv',index=False,float_format='%.5f')
    summary.to_csv(out/'offset_per_lap.csv',index=False,float_format='%.5f')
    fig,ax=plt.subplots(figsize=(7.1,4.2))
    for ph in COMPLETE:
        c=curve[curve.phone==ph].groupby('shift_s').median_m.median()
        ax.plot(c.index,c.values,label=ph,marker='.',lw=1.5)
    ax.axvline(-43,c='black',ls='--',lw=1,label='selected -43 s')
    ax.set(xlabel='Wahoo timestamp correction (seconds)',ylabel='Median of lap-median disagreement (m)',
           title='Track-based alignment sensitivity')
    ax.grid(alpha=.25);ax.legend(frameon=False,fontsize=8)
    fig.tight_layout();fig.savefig(out/'offset_sweep.png',dpi=150);plt.close(fig)
    return summary,wahoo,phones


def nmea_deg(value, hemisphere):
    # NMEA ddmm.mmmm or dddmm.mmmm, delimiter/hemisphere determines degrees.
    n = 2 if hemisphere in ('N','S') else 3
    degrees=float(value[:n]); minutes=float(value[n:]); result=degrees+minutes/60
    return -result if hemisphere in ('S','W') else result


def analyze_nmea(archive,wahoo,phones,out):
    lap,start,end=lap_bounds()[3]
    a,b=start+FIX_SHIFT_MS,end+FIX_SHIFT_MS
    with zipfile.ZipFile(archive) as z:
        n=next(n for n in z.namelist() if '/pixel_3/' in n and n.endswith('.nmea') and not n.startswith('__MACOSX/'))
        obs=[];arrival_count=0
        with z.open(n) as f:
            for line in f:
                p=line.decode('utf-8','replace').strip().split(',')
                if len(p)<11 or p[0]!='NMEA' or p[1] not in ('$GNRMC','$GPRMC') or p[3]!='A':continue
                try:
                    arrival=int(p[-1]); stamp=p[2]; date=p[10]
                    if a<=arrival<b:arrival_count+=1
                    utc=datetime.strptime(date+stamp[:6],'%d%m%y%H%M%S').replace(tzinfo=timezone.utc)
                    t=utc.timestamp()*1000
                    lat=nmea_deg(p[4],p[5]);lon=nmea_deg(p[6],p[7])
                except (ValueError, IndexError):continue
                if a<=t<=b:obs.append((t,lat,lon))
    nmea=pd.DataFrame(obs,columns=['t','lat','lon']).drop_duplicates('t').sort_values('t')
    w=wahoo[(wahoo.t>=start)&(wahoo.t<end)].copy()
    nmea_dist=separations(w,nmea,-43)
    gps=phones['pixel_3']
    # Use the full fix history, including boundary-adjacent fixes, for the
    # same 2.5-second interpolation gap criterion as the offset sweep.
    gps_dist=separations(w,gps,-43)
    pd.DataFrame([
        {'stream':'Android Fix,GPS','records':len(gps[(gps.t>=a)&(gps.t<b)]),
         'matched_wahoo':len(gps_dist),'median_separation_m':np.median(gps_dist)},
        {'stream':'NMEA valid RMC UTC','records':len(nmea),'matched_wahoo':len(nmea_dist),
         'median_separation_m':np.median(nmea_dist)}
    ]).to_csv(out/'pixel3_nmea_track_coverage.csv',index=False,float_format='%.6f')
    return arrival_count,len(nmea),len(nmea_dist),float(np.median(nmea_dist)),len(gps_dist)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=Path,default=Path('gps_bike_full.zip'))
    ap.add_argument('--data-dir',type=Path,default=Path('outputs'))
    ap.add_argument('--out-dir',type=Path,default=Path('outputs/supplementary'))
    args=ap.parse_args();args.out_dir.mkdir(parents=True,exist_ok=True)
    rows=parse_statuses(args.archive)
    table,sats,beta,coefnames=summarize_status(rows,args.out_dir)
    summary,wahoo,phones=analyze_offsets(args.data_dir,args.out_dir)
    nmea=analyze_nmea(args.archive,wahoo,phones,args.out_dir)
    print('Epoch summary:\n',table[['phone','lap','placement','epochs','pooled','per_epoch']].to_string(index=False))
    print('\nMatched satellite comparison:\n',sats.to_string(index=False))
    print('\nModel placement coefficients:',{k:round(float(b),3) for k,b in zip(coefnames,beta) if 'placement_' in k})
    print('\nBest clock offsets:\n',summary[['phone','lap','best_shift_s','median_at_minus43_m','matched_at_minus43']].to_string(index=False))
    print('\nNMEA (arrival-window RMC, valid UTC epochs, Wahoo matches, median m, Android Fix matches):',nmea)
    print('\nWrote aggregate results:',args.out_dir)


if __name__=='__main__':main()
