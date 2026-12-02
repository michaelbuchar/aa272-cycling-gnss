#!/usr/bin/env python3
"""Plot processed Android GNSS and Wahoo tracks for the four cycling laps.

First run `python3 reproduce.py` to generate outputs/*_gps.csv and
outputs/wahoo_track.csv from the unpublished raw archives. The Wahoo `t`
column in that CSV has ALREADY been shifted -43 seconds by reproduce.py;
do not apply that correction a second time. The original Wahoo timer/lap
windows must be shifted once, however, to select the aligned records.

These are processed Android GPS-provider positions and Wahoo GNSS positions,
NOT independent raw pseudorange solutions or surveyed truth.

Usage: python3 plot_lap_maps.py --data-dir outputs --out-dir outputs/lap_maps
Produces four per-lap PNGs and four_laps_comparison.png.
Be aware: published map figures can reveal your cycling route.
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd

R_EARTH_M = 6_371_000.0
WAHOO_ALIGNMENT_MS = -43_000
TZ = 'America/Los_Angeles'
LAPS = [
    ('L1', '2026-11-29 14:23:26', '2026-11-29 14:30:31'),
    ('L2', '2026-11-29 14:32:21', '2026-11-29 14:38:50'),
    ('L3', '2026-11-29 14:42:25', '2026-11-29 14:48:32'),
    ('L4', '2026-11-29 14:50:12', '2026-11-29 14:56:44'),
]
PLACEMENTS = {
    'L1': {'samsung': 'bars', 'huawei': 'jersey', 'pixel_3': 'thigh', 'pixel_2': 'bag'},
    'L2': {'pixel_2': 'bars', 'samsung': 'jersey', 'huawei': 'thigh', 'pixel_3': 'bag'},
    'L3': {'pixel_3': 'bars', 'pixel_2': 'jersey', 'samsung': 'thigh', 'huawei': 'bag'},
    'L4': {'huawei': 'bars (off)', 'pixel_3': 'jersey', 'pixel_2': 'thigh', 'samsung': 'bag'},
}
PHONE_META = {
    'samsung': ('Samsung S9', '#e8793e'),
    'pixel_2': ('Pixel 2', '#2777bf'),
    'pixel_3': ('Pixel 3 XL', '#16a085'),
    'huawei': ('Huawei', '#8b5db3'),
}
WAHOO_COLOR = '#243245'


def aligned_bounds(start, end):
    """Shift original Wahoo lap times to the Android/Wahoo-CSV time frame."""
    a = pd.Timestamp(start, tz=TZ).timestamp() * 1000 + WAHOO_ALIGNMENT_MS
    b = pd.Timestamp(end, tz=TZ).timestamp() * 1000 + WAHOO_ALIGNMENT_MS
    return a, b


def select(df, start, end):
    return df[(df.t >= start) & (df.t < end)].sort_values('t')


def local_meters(df, lat0, lon0):
    x = np.deg2rad(df.lon.to_numpy() - lon0) * R_EARTH_M * np.cos(np.deg2rad(lat0))
    y = np.deg2rad(df.lat.to_numpy() - lat0) * R_EARTH_M
    return x, y


def plot_panel(ax, code, segments, center, xlim, ylim, compact=False):
    lat0, lon0 = center
    for key, frame in segments.items():
        if len(frame) == 0:
            continue
        xx, yy = local_meters(frame, lat0, lon0)
        if key != 'wahoo':
            # Never connect sparsely logged phone fixes across >2.5-second gaps.
            breaks = np.flatnonzero(np.diff(frame.t.to_numpy()) > 2500) + 1
            if len(breaks):
                xx, yy = np.insert(xx, breaks, np.nan), np.insert(yy, breaks, np.nan)
        if key == 'wahoo':
            ax.plot(xx, yy, color=WAHOO_COLOR, lw=1.8 if compact else 2.0,
                    alpha=.9, zorder=2)
        else:
            ax.plot(xx, yy, color=PHONE_META[key][1], lw=1.05 if compact else 1.3,
                    alpha=.83, zorder=3)
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_aspect('equal', adjustable='box')
    ax.set_title(f"Lap {code[-1]}  |  " + ', '.join(
        f"{PHONE_META[p][0]} {PLACEMENTS[code][p]}"
        for p in ('samsung','pixel_2','pixel_3','huawei') if p in segments
    ), loc='left', fontsize=7.8 if compact else 9, color=WAHOO_COLOR, pad=7)
    ax.set_xlabel('East offset (m)', fontsize=8)
    ax.set_ylabel('North offset (m)', fontsize=8)
    ax.grid(color='#dce3e8', alpha=.8, lw=.55)
    ax.tick_params(labelsize=7)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_edgecolor('#c5cdd5')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path('outputs'))
    parser.add_argument('--out-dir', type=Path, default=Path('outputs/lap_maps'))
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    wahoo = pd.read_csv(args.data_dir / 'wahoo_track.csv')
    phones = {key: pd.read_csv(args.data_dir / f'{key}_gps.csv') for key in PHONE_META}

    # Fixed origin and axis limits permit comparison across laps.
    all_pos = pd.concat([wahoo[['lat', 'lon']]] + [f[['lat', 'lon']] for f in phones.values()])
    center = (float(all_pos.lat.median()), float(all_pos.lon.median()))
    x, y = local_meters(all_pos, *center)
    xlo, xhi = np.percentile(x, [0,100])
    ylo, yhi = np.percentile(y, [0,100])
    padx = max(15, (xhi - xlo)*.04)
    pady = max(15, (yhi - ylo)*.04)
    xlim, ylim = (xlo-padx, xhi+padx), (ylo-pady, yhi+pady)
    series = []
    for code, start, end in LAPS:
        a, b = aligned_bounds(start, end)
        frames = {'wahoo': select(wahoo, a, b)}
        frames.update({key: select(df, a, b) for key, df in phones.items()
                       if not (code == 'L4' and key == 'huawei')})
        series.append((code, frames))
        print(f'{code}: Wahoo={len(frames["wahoo"])}; ' +
              ', '.join(f'{k}={len(v)}' for k, v in frames.items() if k!='wahoo'))

    legend = [Line2D([0], [0], color=WAHOO_COLOR, lw=2.3, label='Wahoo BOLT')]
    legend += [Line2D([0], [0], color=color, lw=1.8, label=name)
               for name, color in PHONE_META.values()]

    for code, frames in series:
        fig, ax = plt.subplots(figsize=(7.8, 6.5))
        plot_panel(ax, code, frames, center, xlim, ylim)
        fig.legend(handles=legend, ncol=5, loc='lower center', frameon=False, fontsize=8.3)
        fig.subplots_adjust(left=.09, right=.98, top=.91, bottom=.13)
        p = args.out_dir / f'lap_{code[-1]}.png'
        fig.savefig(p, dpi=190, facecolor='white')
        plt.close(fig)

    fig, axs = plt.subplots(2, 2, figsize=(10.8, 11.7), sharex=True, sharey=True)
    for ax, (code, frames) in zip(axs.flat, series):
        plot_panel(ax, code, frames, center, xlim, ylim, compact=True)
    fig.suptitle('Four-lap cycling GNSS trajectory comparison', fontsize=16,
                 fontweight='bold', color=WAHOO_COLOR, y=.987)
    fig.legend(handles=legend, loc='lower center', ncol=5, frameon=False, fontsize=9,
               bbox_to_anchor=(.5, .035))
    fig.text(.5, .025, 'Processed Android GPS locations; Wahoo is not surveyed ground truth. '
             'Huawei unavailable in Lap 4.', ha='center', fontsize=8.4, color='#495769')
    fig.subplots_adjust(left=.085, right=.985, top=.945, bottom=.085, hspace=.23, wspace=.17)
    p = args.out_dir / 'four_laps_comparison.png'
    fig.savefig(p, dpi=220, facecolor='white')
    plt.close(fig)
    print('Wrote figure set to', args.out_dir)


if __name__ == '__main__':
    main()
