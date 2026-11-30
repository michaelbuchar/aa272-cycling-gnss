#!/usr/bin/env python3
"""Count data types and identify device headers in all three source ZIPs.
Does not make claims about accuracy.
"""
from pathlib import Path
from collections import Counter
import zipfile
HERE=Path(__file__).resolve().parent
for zname in ('gps_initial_test.zip','gps_bike_stationary.zip','gps_bike_full.zip'):
    with zipfile.ZipFile(HERE/zname) as z:
        for name in z.namelist():
            if '__MACOSX/' in name or not name.lower().endswith('.txt') or 'rnx_data' in name: continue
            cnt=Counter();meta=''
            with z.open(name) as f:
                for line in f:
                    if line.startswith(b'# Version:'):meta=line.decode('utf8','replace').strip()[:120]
                    elif line and line[0]!=35 and line[0]!=0:
                        cnt[line.split(b',',1)[0].decode('ascii','replace')]+=1
            print(zname, name,'\n ',meta,'\n ',dict(cnt))
