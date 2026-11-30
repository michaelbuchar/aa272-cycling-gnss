# AA272 Cycling GNSS — reproducibility bundle

This package accompanies the paper, *Cycling Phone Placement and Smartphone GNSS: A Four-Device Crossover Field Study* (Michael Buchar, Stanford University, November 2026).

## Input data

For privacy, the three raw ZIP archives are **not** redistributed in this code bundle. Put these originals beside the scripts, using these exact names:

- `gps_initial_test.zip`
- `gps_bike_stationary.zip`
- `gps_bike_full.zip`

The ride ZIP must contain the Wahoo `.fit` file and all four Android GNSS Logger `.txt` logs, in their original internal phone folders.

## Run

```
python -m pip install -r requirements.txt
python audit_zip.py
python reproduce.py
```

Outputs include `outputs/lap_metrics.csv`, `outputs/wahoo_disagreement.csv`, `outputs/wahoo_track.csv`, and per-phone GPS tracks.

## Documented analysis choices

1. The four Wahoo-based ride intervals (Pacific time) are 14:23:26–14:30:31, 14:32:21–14:38:50, 14:42:25–14:48:32, and 14:50:12–14:56:44 on Nov 29, 2026. An **empirically determined -43 s** time correction maps Wahoo records and windows to Android time; it is not an external time calibration. The script keeps those windows in its `windows` constant.
2. Huawei GPS fix timestamps are shifted by 619,318,800,000 ms (the observed 1024-week rollover plus one hour). Its Status records often lack a timestamp, so their epochs are assigned the latest plausible preceding system timestamp. This is an approximation; check this if reusing the method on other devices.
3. Status filtering: `ConstellationType==1` (GPS), `Cn0DbHz>0`, and, where carrier frequency is reported, within 2 MHz of GPS L1 (1575.42 MHz). Some Huawei lines lack a frequency, so their band cannot be verified from the status record alone.
4. Per-phone/per-lap signal statistic: median over positive individual satellite observations, not median of per-epoch medians; therefore epochs with more satellites contribute more values.
5. GPS position availability: `Fix` rows from `GPS` provider only. `FLP`/`NLP` are not independent GNSS observations. Interpolation across gaps greater than 2.5 s is suppressed for Wahoo comparison.
6. Distances are haversine differences to the Wahoo GNSS trajectory, **not absolute positioning errors**. The track-to-track clock correction was estimated using a phone trajectory, so these are exploratory agreement metrics.
7. No pseudorange solution or residual estimation was performed; raw observation availability was audited instead. This avoids overstating precision where receiver clocks and ephemerides are not independently validated.
8. Missing Huawei lap 4 and Pixel 3 XL GPS gaps are preserved as missing observations, never imputed.

## Responsible use and publication

The private raw files contain precise location history. Do not publish those without reviewing privacy. The original data should remain immutable. To meet a rubric requiring an *online* code link, upload **this source-only bundle** to a repository you control, then place that permanent URL in the final PDF's Code Availability section. The PDF additionally contains this ZIP as an embedded attachment.
