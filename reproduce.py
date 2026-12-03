#!/usr/bin/env python3
"""AA272 reproducibility script:
Requires gps_bike_full.zip and gps_bike_stationary.zip
Does not publish the private location data
-43s timestamp correction was empirically selected by comparing spatial tracks, it is not externally calibrated.
The 619318800000 ms Huawei correction is applied to historical GPS fixes, not to the source files.
"""
import zipfile, os, csv, math, json, struct, collections, datetime
import pandas as pd,numpy as np
from pathlib import Path
BASE=Path(__file__).resolve().parent; OUT=BASE/'outputs'; OUT.mkdir(parents=True,exist_ok=True)
windows=[('L1','2026-11-29 14:23:26','2026-11-29 14:30:31'),('L2','2026-11-29 14:32:21','2026-11-29 14:38:50'),('L3','2026-11-29 14:42:25','2026-11-29 14:48:32'),('L4','2026-11-29 14:50:12','2026-11-29 14:56:44')]
win=[(a,pd.Timestamp(b,tz='America/Los_Angeles').timestamp()*1000-43000,pd.Timestamp(c,tz='America/Los_Angeles').timestamp()*1000-43000) for a,b,c in windows]
placement={
'L1':{'samsung':'Handlebars','huawei':'Jersey','pixel_3':'Thigh','pixel_2':'Saddlebag'},
'L2':{'pixel_2':'Handlebars','samsung':'Jersey','huawei':'Thigh','pixel_3':'Saddlebag'},
'L3':{'pixel_3':'Handlebars','pixel_2':'Jersey','samsung':'Thigh','huawei':'Saddlebag'},
'L4':{'huawei':'Handlebars','pixel_3':'Jersey','pixel_2':'Thigh','samsung':'Saddlebag'},
}
EPOCH_SHIFT=619318800000 # observed 1024 weeks plus 1h -- verify against timestamps

def parser_zip(zfn):
 z=zipfile.ZipFile(BASE/zfn)
 out={}
 for name in z.namelist():
  if not name.endswith('.txt') or '__MACOSX' in name or '_rnx_data' in name: continue
  phone=next((ph for ph in ('samsung','pixel_2','pixel_3','huawei') if f'/{ph}/' in name),None)
  if phone is None:continue
  print('PARSING',zfn,phone,name,flush=True)
  fix=[]; stats=[]; raws=[]; kindcount=collections.Counter(); stat_epoch_cn0=[];timed_last=None
  # Time estimated from logs preceding each status epoch; ensure reasonable observed UTC for non-Huawei
  with z.open(name) as f:
   status_epoch=[]; status_time=None
   for line in f:
    if not line or line[0] in (35,0): continue
    vals=line.decode('utf-8','ignore').rstrip('\r\n').split(',')
    kind=vals[0]; kindcount[kind]+=1
    if kind=='Fix':
     prov=vals[1];
     try: t=float(vals[8])
     except: t=np.nan
     try: er=float(vals[11]);
     except: er=np.nan
     try: lat=float(vals[2]);lon=float(vals[3])
     except: continue
     try: acc=float(vals[6])
     except: acc=np.nan
     if phone=='huawei' and prov=='GPS' and t<1.5e12: t+=EPOCH_SHIFT
     if np.isfinite(t) and t>1.7e12 and t<1.9e12:timed_last=t
     fix.append((t,prov,lat,lon,acc,er))
    elif kind=='Raw':
     try: t=float(vals[1]);cn0=float(vals[16]);con=int(vals[28]) if len(vals)>28 and vals[28] else -1
     except: continue
     raws.append((t,cn0,con))
     if t>1.7e12 and t<1.9e12:timed_last=t
    elif kind=='Status':
     try:
      if len(vals)>7:
       t=float(vals[1]) if vals[1] else float('nan')
       if phone=='huawei' and np.isfinite(t) and t<1.5e12:t+=EPOCH_SHIFT
       if not np.isfinite(t) or t<1.7e12: t=timed_last
       sigidx=int(vals[3]);const=int(vals[4]);svid=int(vals[5]);
       freq=float(vals[6]) if vals[6] else np.nan
       cn=float(vals[7]);used=int(vals[10]) if vals[10] else 0
      else: continue
     except Exception as e: continue
     # Group by sample index 0 (can also use approx time), take epoch timestamp from given or timed last
     if sigidx==0 and status_epoch:
      stats.extend(status_epoch);status_epoch=[]
     status_epoch.append((t,const,svid,cn,freq,used))
    elif kind in ('Accel','UncalAccel','UncalGyro','UncalMag','Pressure','Gyro','Mag','OrientationDeg','GameRotationVector','FOP','Agc','Nav'):
     try:
      t=float(vals[1]);
      if t>1.7e12 and t<1.9e12:timed_last=t
     except:pass
   if status_epoch:stats.extend(status_epoch)
  df=pd.DataFrame(fix,columns=['t','provider','lat','lon','acc','er'])
  sf=pd.DataFrame(stats,columns=['t','const','svid','cn0','freq','used'])
  rf=pd.DataFrame(raws,columns=['t','cn0','const'])
  out[phone]=(df,sf,rf,kindcount)
  print('  counts',kindcount.most_common(12),'fix',len(df),'stat',len(sf),'raw',len(rf),'ts',df[df.provider=='GPS'].t.dropna().agg(['min','max']).tolist(),flush=True)
 return out

full=parser_zip('gps_bike_full.zip')
stat=parser_zip('gps_bike_stationary.zip')

# FIT parser
FIT_START=datetime.datetime(1989,12,31,tzinfo=datetime.timezone.utc).timestamp()
FIT_TYPES={0:('B',1),1:('b',1),2:('B',1),10:('B',1),3:('h',2),4:('H',2),11:('H',2),5:('i',4),6:('I',4),12:('I',4),7:('s',1),8:('f',4),9:('d',8),13:('s',1),14:('q',8),15:('Q',8),16:('Q',8),17:('Q',8), 0x83:('h',2),0x84:('H',2),0x85:('i',4),0x86:('I',4)}
def fit_parse(buf):
 headlen=buf[0]; datasize=struct.unpack_from('<I',buf,4)[0]; pos=headlen;end=headlen+datasize; defs={}; out=collections.defaultdict(list); prev_t=None
 while pos<end:
  h=buf[pos];pos+=1
  if h & 0x80:
   local=(h>>5)&3;off=h&0x1f
   if prev_t is not None:t=(prev_t&~31)+off; t=t+32 if t<prev_t else t;prev_t=t
   else:t=None
   isdef=False
  else:
   local=h&0x0f;isdef=bool(h&0x40)
   if isdef:
    _=buf[pos]; arch=buf[pos+1]; g=int.from_bytes(buf[pos+2:pos+4],'little' if arch==0 else 'big');num=buf[pos+4];pos+=5
    fields=[]
    for j in range(num):
     numf=buf[pos];sz=buf[pos+1];typ=buf[pos+2];pos+=3;fields.append((numf,sz,typ))
    devsizes=[]
    if h&0x20:
     dn=buf[pos];pos+=1
     for k in range(dn):
      devsizes.append(buf[pos+1]);pos+=3
    defs[local]=(g,arch,fields,devsizes)
    continue
   t=None
  if local not in defs:raise ValueError(f'no definition {local} offset {pos}')
  g,arch,fields,devsizes=defs[local];r={}
  for nf,sz,typ in fields:
   raw=buf[pos:pos+sz];pos+=sz
   base=typ&0x1f;fmt,nbytes=FIT_TYPES.get(base,('B',1));endian='<' if arch==0 else '>'
   if base in [7,13]:v=raw.rstrip(b'\0').decode('utf8','replace') if base==7 else raw.hex()
   elif sz==nbytes:
    try:v=struct.unpack(endian+fmt,raw)[0]
    except:v=None
   else:
    if sz % nbytes==0 and sz//nbytes<=32:
     try:v=list(struct.unpack(endian+fmt*(sz//nbytes),raw))
     except:v=raw.hex()
    else:v=raw.hex()
   r[nf]=v
  pos+=sum(devsizes)
  if t is not None and 253 not in r:r[253]=t
  if 253 in r and isinstance(r[253],int):prev_t=r[253]
  out[g].append(r)
 return out
with zipfile.ZipFile(BASE/'gps_bike_full.zip') as z:
 fp=next(n for n in z.namelist() if n.endswith('.fit'))
 parsed=fit_parse(z.read(fp))
print('FIT message counts:',{k:len(v) for k,v in parsed.items()},flush=True)
for mt in (20,19,21):
 print('FIT',mt,'first',parsed[mt][:4],flush=True)
records=[]
for r in parsed[20]:
 if not (0 in r and 1 in r and 253 in r):continue
 lat=r[0]*180/2**31;lon=r[1]*180/2**31
 if abs(lat)>90 or abs(lon)>180:continue
 records.append((1000*(FIT_START+r[253]),lat,lon,r.get(6,np.nan)/1000 if isinstance(r.get(6),int) else np.nan))
wahoo=pd.DataFrame(records,columns=['t','lat','lon','speed'])
wahoo['t']=wahoo['t']-43000
print('Wahoo records',len(wahoo),wahoo[['t','lat','lon']].head(5),flush=True)

# Per-lap status, GPS, Wahoo data
summ=[]; gpsdfs={}; statdfs={}; rawdfs={}
for phone,(fx,st,ra,co) in full.items():
 gps=fx[(fx.provider=='GPS')&(fx.t>1.7e12)&(fx.t<1.9e12)].copy().sort_values('t')
 gpsdfs[phone]=gps
 sf=st[(st.t>1.7e12)&(st.t<1.9e12)&(st.cn0>0)&(st.const==1)&(st.freq.isna() | (abs(st.freq-1575420000)<2e6))].copy()
 statdfs[phone]=sf
 rawdfs[phone]=ra
 for lap,a,b in win:
  ss=sf[(sf.t>=a)&(sf.t<b)]
  gg=gps[(gps.t>=a)&(gps.t<b)]
  rr=ra[(ra.t>=a)&(ra.t<b)] if len(ra) else ra
  used=st[(st.t>=a)&(st.t<b)&(st.used==1)].copy()
  nsec=len(set(np.floor(ss.t/1000)))
  summ.append(dict(lap=lap,phone=phone,placement=placement[lap][phone],n_gps_fix=len(gg),n_status_gps_l1=len(ss),med_cn0=ss.cn0.median(),p25_cn0=ss.cn0.quantile(.25),p75_cn0=ss.cn0.quantile(.75), gps_satellite_uniq=ss.svid.nunique(),status_secs=nsec,raw=len(rr),acc_med=gg.acc.median(),gps_start=gg.t.min(),gps_end=gg.t.max(),used_all_count=len(used)))
S=pd.DataFrame(summ); S.to_csv(OUT/'lap_metrics.csv',index=False)
print('\nALL LAP STATS',S.to_string(index=False),flush=True)
print('\nPIVOT CN0',S.pivot(index='phone',columns='placement',values='med_cn0').round(1),flush=True)
print('\nPIVOT FIX',S.pivot(index='phone',columns='placement',values='n_gps_fix'),flush=True)

# Calculate Wahoo differences interpolating on local time, per second Wahoo to GPS at nearest 0.6sec; bias median distances
R=6371000
rows=[]
for phone,gps in gpsdfs.items():
 for lap,a,b in win:
  w=wahoo[(wahoo.t>=a)&(wahoo.t<b)].drop_duplicates('t')
  # Preserve the full fix history for the 2.5-second interpolation gap check.
  # Narrow lap trimming can falsely accept a boundary fix after a long outage.
  g=gps.drop_duplicates('t')
  if len(w)<5 or len(g)<5:continue
  # interpolation of phone lat lon at Wahoo timestamps, require no gaps >2.5s
  jt=w.t.values
  tind=g.t.values
  ok=(jt>=tind[0])&(jt<=tind[-1])
  idx=np.searchsorted(tind,jt,side='left').clip(1,len(tind)-1)
  span=tind[idx]-tind[idx-1]
  ok&=span<2500
  if not ok.any():continue
  wg=w.loc[ok]
  plat=np.interp(jt[ok],tind,g.lat.values);plon=np.interp(jt[ok],tind,g.lon.values)
  lat1=np.radians(wg.lat.values);lat2=np.radians(plat)
  dlat=lat2-lat1;dlon=np.radians(plon-wg.lon.values)
  aa=np.sin(dlat/2)**2+np.cos(lat1)*np.cos(lat2)*np.sin(dlon/2)**2
  dist=2*R*np.arcsin(np.sqrt(aa))
  rows.append(dict(lap=lap,phone=phone,placement=placement[lap][phone],n_match=len(dist),med_wahoo_diff_m=np.median(dist),p95_wahoo_diff_m=np.quantile(dist,.95),mean_wahoo_diff_m=np.mean(dist)))
D=pd.DataFrame(rows)
D.to_csv(OUT/'wahoo_disagreement.csv',index=False)
print('\nWAHOO DIFFERENCES\n',D.to_string(index=False),flush=True)

# Save wahoo & phone track for plotting
wahoo.to_csv(OUT/'wahoo_track.csv',index=False)
for phone,g in gpsdfs.items():g[['t','lat','lon','acc']].to_csv(OUT/(phone+'_gps.csv'),index=False)
print('done',flush=True)
