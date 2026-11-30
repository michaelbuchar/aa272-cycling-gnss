# AA272 Cycling GNSS — reproducibility bundle

This package accompanies the paper, *Cycling Phone Placement and Smartphone GNSS: A Four-Device Crossover Field Study* (Michael Buchar, Stanford University, November 2026).

## Input data

For privacy, the three raw ZIP archives are **not** redistributed in this code bundle. Put these originals beside the scripts, using these exact names:

- `gps_initial_test.zip`
- `gps_bike_stationary.zip`
- `gps_bike_full.zip`

The ride ZIP must contain the Wahoo `.fit` file and all four Android GNSS Logger `.txt` logs, plus the Pixel 3 XL `.nmea` file, in their original internal phone folders.

## Setup and reproduce the results

Requires Python 3.10+ (tested with Python 3); the code uses `pandas`, `numpy`, and `matplotlib`.

Place the original private ZIP archives next to `reproduce.py` (see **Input data**). Run all commands from the repository root:

```bash
python3 -m pip install -r requirements.txt

# Audit the three data archives (record types / device headers)
python3 audit_zip.py

# Process the outdoor pilot and full cycling crossover
python3 reproduce.py

# Analyze Pixel 2 and Pixel 3 XL raw GPS measurement quality
python3 raw_appendix/raw_gnss_analysis.py \
  --archive gps_bike_full.zip \
  --out outputs/raw

# Cross-check Android GPS callbacks against valid NMEA navigation epochs
python3 nmea_validation.py --archive gps_bike_full.zip --out outputs/nmea_summary.csv
```

The main script writes `outputs/lap_metrics.csv`, `outputs/wahoo_disagreement.csv`, `outputs/wahoo_track.csv`, and processed GPS position CSVs for each phone. The raw appendix writes `outputs/raw/raw_quality_by_lap.csv` and `outputs/raw/raw_measurement_quality.png`.

**Note:** The raw appendix is a measurement-quality analysis, *not* a raw-pseudorange solution. It does not reconstruct independent trajectories. The recorded trajectory plot uses Android GPS-only processed fixes. Full results require the unpublished private ZIP archives.

## Documented analysis choices

1. The four Wahoo-based ride intervals (Pacific time) are 14:23:26–14:30:31, 14:32:21–14:38:50, 14:42:25–14:48:32, and 14:50:12–14:56:44 on Nov 29, 2026. An **empirically determined -43 s** time correction maps Wahoo records and windows to Android time; it is not an external time calibration. The script keeps those windows in its `windows` constant.
2. Huawei GPS fix timestamps are shifted by 619,318,800,000 ms (the observed 1024-week rollover plus one hour). Its Status records often lack a timestamp, so their epochs are assigned the latest plausible preceding system timestamp. This is an approximation; check this if reusing the method on other devices.
3. Status filtering: `ConstellationType==1` (GPS), `Cn0DbHz>0`, and, where carrier frequency is reported, within 2 MHz of GPS L1 (1575.42 MHz). Some Huawei lines lack a frequency, so their band cannot be verified from the status record alone.
4. Per-phone/per-lap signal statistic: median over positive individual satellite observations, not median of per-epoch medians; therefore epochs with more satellites contribute more values.
5. GPS position availability: `Fix` rows from `GPS` provider only. `FLP`/`NLP` are not independent GNSS observations. Interpolation across gaps greater than 2.5 s is suppressed for Wahoo comparison.
6. Distances are haversine differences to the Wahoo GNSS trajectory, **not absolute positioning errors**. The track-to-track clock correction was estimated using a phone trajectory, so these are exploratory agreement metrics.
7. No pseudorange solution or residual estimation was performed; raw observation availability was audited instead. This avoids overstating precision where receiver clocks and ephemerides are not independently validated.
8. Missing Huawei lap 4 and gaps in the Pixel 3 XL Android `Fix,GPS` *callback stream* are preserved as missing callback observations, never imputed. These callback gaps must not be interpreted as missing receiver position solutions; see the separate NMEA validation.

## Responsible use and publication

The private raw files contain precise location history. Do not publish those without reviewing privacy. The original data should remain immutable. To meet a rubric requiring an *online* code link, upload **this source-only bundle** to a repository you control, then place that permanent URL in the final PDF's Code Availability section. The PDF additionally contains this ZIP as an embedded attachment.

## Pixel 3 XL NMEA cross-check (Lap 4, jersey pocket)

The Android `Fix,GPS` callback stream contains 83 records in the aligned Lap 4 window. A separate NMEA log contains 394 valid RMC messages and 394 valid GGA messages (paired navigation messages, not 788 independent fixes). The time window is 392 seconds using the report's empirical -43 s clock alignment; message delivery/arrival timestamps can differ from the underlying solution epochs. Thus **83 Android callbacks does not mean that GPS positions were available only 21% of the time**.

Reproduce the comparison with:

```bash
python3 nmea_validation.py --archive gps_bike_full.zip --out outputs/nmea_summary.csv
```

This script outputs only aggregate counts, without publishing coordinates. The main Wahoo comparison intentionally uses Android `Fix,GPS` callbacks for consistent cross-device processing, but this can undercount available Pixel 3 XL navigation epochs in the jersey lap. The older `raw_vs_fix_coverage.png` graphic was removed to avoid confusing callback availability with positioning availability.
