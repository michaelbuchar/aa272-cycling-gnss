# AA272 Cycling GNSS — reproducibility bundle

This package accompanies the paper, *Cycling Phone Placement and Smartphone GNSS: A Four-Device Crossover Field Study* (Michael Buchar, Stanford University, November 2026).

## Input data

For privacy, the three raw ZIP archives are not redistributed in this code bundle. Put these originals beside the scripts, using these exact names:

- `gps_initial_test.zip`
- `gps_bike_stationary.zip`
- `gps_bike_full.zip`

The ride ZIP must contain the Wahoo `.fit` file and all four Android GNSS Logger `.txt` logs, plus the Pixel 3 XL `.nmea` file, in their original internal phone folders.

## Setup and reproduce the results

Requires Python 3.10+ (tested with Python 3); the code uses `pandas`, `numpy`, and `matplotlib`.

Place the original private ZIP archives next to `reproduce.py` (see Input data). Run all commands from the repository root:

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

# Generate four separate lap figures and a combined appendix figure
python3 plot_lap_maps.py --data-dir outputs --out-dir outputs/lap_maps

# Reproduce Appendix D/E: epoch weighting, satellite matching, lap-adjusted model,
# elevation-bin checks, independent -55..-31 s clock sweeps, and NMEA UTC coverage
python3 supplementary_reanalysis.py --archive gps_bike_full.zip --data-dir outputs \
  --out-dir outputs/supplementary
```

The main script writes `outputs/lap_metrics.csv`, `outputs/wahoo_disagreement.csv`, `outputs/wahoo_track.csv` and processed GPS position CSVs for each phone. The raw appendix writes `outputs/raw/raw_quality_by_lap.csv` and `outputs/raw/raw_measurement_quality.png`.

Note: The raw appendix is a measurement-quality analysis, not a raw-pseudorange solution. It does not reconstruct independent trajectories. The recorded trajectory plot uses Android GPS-only processed fixes.

## Documented analysis choices

1. The four Wahoo-based ride intervals (Pacific time) are 14:23:26–14:30:31, 14:32:21–14:38:50, 14:42:25–14:48:32, and 14:50:12–14:56:44 on Nov 29, 2026. An empirically determined -43 s time correction maps Wahoo records and windows to Android time; it is not an external time calibration. The script keeps those windows in its `windows` constant.
2. Huawei GPS fix timestamps are shifted by 619,318,800,000 ms (the observed 1024-week rollover plus one hour). Its Status records often lack a timestamp, so their epochs are assigned the latest plausible preceding system timestamp.
3. Status filtering: `ConstellationType==1` (GPS), `Cn0DbHz>0`, and, where carrier frequency is reported, within 2 MHz of GPS L1 (1575.42 MHz). Some Huawei lines lack a frequency, so their band cannot be verified from the status record alone.
4. Per-phone/per-lap signal statistic: median over positive individual satellite observations, not median of per-epoch medians; therefore epochs with more satellites contribute more values.
5. GPS position availability: `Fix` rows from `GPS` provider only. `FLP`/`NLP` are not independent GNSS observations. Interpolation across gaps greater than 2.5 s is suppressed for Wahoo comparison.
6. Distances are haversine differences to the Wahoo GNSS trajectory, not absolute positioning errors. The track-to-track clock correction was estimated using a phone trajectory, so these are exploratory agreement metrics.
7. No pseudorange solution or residual estimation was performed, raw observation availability was audited instead. This avoids overstating precision where receiver clocks and ephemerides are not independently validated.
8. Missing Huawei lap 4 and gaps in the Pixel 3 XL Android `Fix,GPS` *callback stream* are preserved as missing callback observations, never imputed. These callback gaps must not be interpreted as missing receiver position solutions, see the separate NMEA validation.

## Full-lap GNSS track overlays

After running `reproduce.py`, run `python3 plot_lap_maps.py --data-dir outputs --out-dir outputs/lap_maps`. This creates `outputs/lap_maps/lap_1.png` through `lap_4.png` plus a 2-by-2 `four_laps_comparison.png` matching report Appendix C. Lines show processed Android GPS-provider `Fix,GPS` positions and the Wahoo BOLT GNSS track, rather than independent raw pseudorange solutions. Gaps over 2.5 seconds in phone fixes are not connected. The Huawei trace is absent on lap 4.


## Reproducing the additional robustness analyses (Appendices D and E)

Run `python3 reproduce.py` first. Next, run `python3 supplementary_reanalysis.py --archive gps_bike_full.zip --data-dir outputs --out-dir outputs/supplementary`. The script independently checks the pooled-row versus per-Status-epoch median C/N0 values, same-satellite-ID contrasts, satellite-elevation bins, and an **exploratory** phone/lap/placement additive least-squares model using the per-epoch cell medians. It also sweeps Wahoo timestamp shifts from -55 to -31 seconds, separately by phone and lap, and compares the Pixel 3 XL jersey lap's Android `Fix,GPS` positions with NMEA RMC UTC-derived positions. The output includes aggregate CSVs and diagnostic plots, but writes no geographic coordinates.

**Interpretation and privacy:** The clock adjustment is estimated from tracks, not independently calibrated. The Wahoo is not surveyed ground truth, and neither the lateral-offset example nor the full-lap overlays estimate absolute position error; the cyclist's exact path within the roadway was not recorded. Phone vibration, rotation, and movement within pockets were unmeasured. The scripts require local private GNSS archives and generate private coordinate CSVs in `outputs/`, which is ignored by Git. Review outputs before sharing, and avoid publishing generated route figures without checking location privacy.

## Pixel 3 XL jersey-lap count definitions (Appendix E)

The original analysis uses an empirically Wahoo-aligned Lap 4 window. **These counts are different statistics and should not be forced to equal one another:**

| Count | Definition |
| --- | --- |
| 83 | Android `Fix,GPS` callbacks received within the lap window |
| 394 | Valid NMEA RMC messages filtered by the Android *message-arrival timestamp* |
| 393 | Distinct valid NMEA RMC positions filtered by embedded *NMEA UTC solution timestamp* (including the endpoint used in the supplementary comparison) |
| 392 | NMEA UTC positions successfully paired with Wahoo for the trajectory comparison |
| 32 | Android `Fix,GPS` positions successfully paired with Wahoo using the **full fix history** and a strict **less-than-2.5-second** interpolation-gap rule |

The Android-to-Wahoo median separation for these 32 points is approximately **5.56 m**; the 392 NMEA-to-Wahoo matches give approximately **5.15 m**. Earlier exploratory calculations reported 33 Android matches because they trimmed the phone fixes to a narrow window before testing interpolation gaps, inadvertently accepting one boundary point across a seven-second gap. Both `reproduce.py` and `supplementary_reanalysis.py` now use the complete GPS fix timeline for that gap check. The change affects the match count but not the scientific conclusion; these are **relative receiver disagreements**, not surveyed position errors.
