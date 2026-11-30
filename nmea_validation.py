#!/usr/bin/env python3
"""Check Pixel 3 XL Lap 4: valid NMEA positions vs Android GNSS Logger callbacks.

Reads source ZIP in memory; outputs only non-geolocating aggregate counts.
Time window uses report's empirical Wahoo-to-Android -43 s alignment.
NMEA statement UTC clocks and callback arrival timestamps are distinct.
"""
from __future__ import annotations
import argparse
import csv
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import zipfile

LAP4_START = '2026-11-29 14:50:12'
LAP4_END = '2026-11-29 14:56:44'
WAHOO_TO_PHONE_MS = -43000

def ms_local(s: str) -> int:
    return int(datetime.fromisoformat(s).replace(tzinfo=ZoneInfo('America/Los_Angeles')).timestamp()*1000) + WAHOO_TO_PHONE_MS

def validate(archive: Path) -> dict[str,int]:
    lo, hi = ms_local(LAP4_START), ms_local(LAP4_END)
    with zipfile.ZipFile(archive) as z:
        nmea_files = [n for n in z.namelist() if n.startswith('gps_bike_full/pixel_3/') and n.endswith('.nmea')]
        txt_files = [n for n in z.namelist() if n.startswith('gps_bike_full/pixel_3/') and n.endswith('.txt') and '_rnx_data' not in n]
        if len(nmea_files)!=1 or len(txt_files)!=1: raise ValueError('Missing or ambiguous Pixel 3 XL log files')
        counts = Counter()
        nmea_utc = set()
        with z.open(nmea_files[0]) as f:
            for line in f:
                parts = line.decode('utf-8', 'replace').strip().split(',')
                if len(parts)<9 or parts[0]!='NMEA': continue
                try: when=int(parts[-1])
                except ValueError: continue
                if not lo <= when < hi: continue
                if parts[1] in ('$GNRMC', '$GPRMC') and len(parts)>4 and parts[3]=='A':
                    counts['nmea_rmc_valid'] += 1
                    nmea_utc.add(parts[2])
                if parts[1] in ('$GNGGA', '$GPGGA') and len(parts)>8 and parts[7] not in ('0', ''):
                    counts['nmea_gga_quality_positive'] += 1
        with z.open(txt_files[0]) as f:
            seconds = set()
            for line in f:
                v = line.decode('utf-8', 'replace').strip().split(',')
                if not v or v[0].startswith('#'): continue
                try: when=int(v[1]) if v[0]=='Raw' else int(v[8]) if v[0]=='Fix' else None
                except (ValueError,IndexError): continue
                if when is None or not lo <= when < hi: continue
                if v[0]=='Fix' and v[1]=='GPS': counts['android_fix_gps_callbacks']+=1
                if v[0]=='Raw':
                    try:
                        const=int(v[28]); freq=float(v[22])
                    except (ValueError,IndexError): continue
                    if const==1 and abs(freq - 1575420000) < 3e6:seconds.add(when//1000)
            counts['raw_gps_l1_seconds']=len(seconds)
        counts['nmea_distinct_utc_epochs']=len(nmea_utc)
        counts['riding_window_seconds']=round((hi-lo)/1000)
        return dict(counts)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--archive',type=Path,default=Path('gps_bike_full.zip'))
    ap.add_argument('--out',type=Path,default=Path('nmea_summary.csv'))
    args=ap.parse_args()
    result=validate(args.archive)
    print(result)
    with args.out.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['metric','count']);w.writerows(result.items())
