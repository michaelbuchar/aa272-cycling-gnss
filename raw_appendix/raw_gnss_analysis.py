"""AA272: reproducible Pixel raw GNSS quality analysis (no public trajectory data).

Usage:
 python raw_gnss_analysis.py --archive gps_bike_full.zip --out raw_results

Dependencies: pandas numpy matplotlib. Outputs aggregate table/figure; no user location.
Important: time windows are original Wahoo timer windows shifted -43 s to align
with Android based on empirical track matching, not an external clock standard.
"""
import argparse, zipfile
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

LAPS=[('L1','2026-11-29 14:23:26','2026-11-29 14:30:31'),
      ('L2','2026-11-29 14:32:21','2026-11-29 14:38:50'),
      ('L3','2026-11-29 14:42:25','2026-11-29 14:48:32'),
      ('L4','2026-11-29 14:50:12','2026-11-29 14:56:44')]
PLACEMENTS={'pixel_2':['Saddlebag','Handlebars','Jersey','Thigh'],
            'pixel_3':['Thigh','Saddlebag','Handlebars','Jersey']}


def parse_raw(z, phone):
    names=[n for n in z.namelist() if '/'+phone+'/' in n and n.endswith('.txt') and 'rnx_data' not in n and not n.startswith('__MACOSX')]
    if len(names)!=1: raise ValueError(f'Expected exactly one {phone} .txt log; found {names}')
    records=[];nav=0
    with z.open(names[0]) as f:
        for line in f:
            if line.startswith(b'Nav,'):nav+=1
            if not line.startswith(b'Raw,'):continue
            a=line.decode('utf-8','replace').strip().split(',')
            try:
                t=float(a[1]); svid=int(a[11]); state=int(a[13]); c=float(a[16])
                rate_u=float(a[18]); cons=int(a[28]);freq=float(a[22]) if a[22] else np.nan
                adr_state=int(a[19]) if a[19] else 0
            except (ValueError, IndexError):continue
            records.append((t,svid,state,c,rate_u,cons,freq,adr_state))
    cols=['t','svid','state','cn0','rate_unc','const','freq','adr_state']
    return pd.DataFrame.from_records(records,columns=cols),nav


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--archive',required=True,type=Path,help='Full-ride ZIP archive')
    parser.add_argument('--out',default='raw_results',type=Path)
    args=parser.parse_args(); args.out.mkdir(parents=True,exist_ok=True)
    windows=[(name,pd.Timestamp(a,tz='America/Los_Angeles').timestamp()*1000-43000,
            pd.Timestamp(b,tz='America/Los_Angeles').timestamp()*1000-43000)
             for name,a,b in LAPS]
    rows=[]
    with zipfile.ZipFile(args.archive) as z:
        for ph in ['pixel_2','pixel_3']:
            a,nav=parse_raw(z,ph)
            print(f'{ph}: {len(a)} raw observations; {nav} navigation messages')
            a=a[(a['const']==1)&(a['freq'].between(1572420000,1578420000))]
            for i,(lap,start,end) in enumerate(windows):
                v=a[(a.t>=start)&(a.t<end)].copy()
                if v.empty:continue
                sec=np.floor(v.t/1000).astype('int64')
                duration=round((end-start)/1000)
                rows.append(dict(phone=ph,lap=lap,placement=PLACEMENTS[ph][i],
                    raw_gps_l1=len(v),seconds_with_raw=sec.nunique(),ride_seconds=duration,
                    raw_coverage_pct=sec.nunique()/duration*100,
                    median_cn0_dbhz=v.cn0.median(),
                    median_pr_rate_unc_mps=v.rate_unc.median(),
                    median_satellites_per_second=v.groupby(sec).svid.nunique().median(),
                    tow_decoded_pct=100*np.mean((v.state.astype('int64')&8)!=0),
                    adr_valid_pct=100*np.mean((v.adr_state.astype('int64')&1)!=0)))
    df=pd.DataFrame(rows)
    df.to_csv(args.out/'raw_quality_by_lap.csv',index=False)
    order=['Handlebars','Jersey','Thigh','Saddlebag'];xx=np.arange(4);width=.34
    fig,axes=plt.subplots(2,1,figsize=(8.8,6.5),layout='constrained')
    for j,(ph,title,color) in enumerate([('pixel_2','Pixel 2','#087f8c'),('pixel_3','Pixel 3 XL','#e1a038')]):
        sub=df[df.phone==ph].set_index('placement')
        for axis,metric,fmt in [(axes[0],'median_cn0_dbhz','%.1f'),(axes[1],'median_pr_rate_unc_mps','%.2f')]:
            y=[sub.loc[p,metric] for p in order]
            bars=axis.bar(xx+(j-.5)*width,y,width,label=title,color=color)
            axis.bar_label(bars,fmt=fmt,padding=2,fontsize=8)
    axes[0].set_ylabel('Raw GPS L1 C/N0 (dB-Hz)');axes[0].set_ylim(0,36)
    axes[1].set_ylabel('Reported pseudorange-rate uncertainty (m/s)');axes[1].set_ylim(0,1.25)
    for axis in axes:
        axis.set_xticks(xx,order);axis.grid(axis='y',alpha=.18);axis.set_axisbelow(True)
        axis.spines[['top','right']].set_visible(False)
    axes[0].legend(frameon=False,ncol=2)
    fig.suptitle('Raw GNSS measurements by carrying position',fontweight='bold')
    fig.savefig(args.out/'raw_measurement_quality.png',dpi=180,bbox_inches='tight')
    plt.close(fig)
    print(df.to_string(index=False))

if __name__=='__main__':main()
