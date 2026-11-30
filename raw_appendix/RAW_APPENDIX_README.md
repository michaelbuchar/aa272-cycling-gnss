# AA272 Raw GNSS measurement appendix

This package extends the original report's pseudorange discussion with direct,
non-geolocating diagnostics of the Android `Raw` records from the Pixel 2 and
Pixel 3 XL in the November 29, 2026 cycling crossover. No raw location tracks
or latitude/longitude coordinates are included in this archive.

## Run

Install requirements with `python -m pip install pandas numpy matplotlib`.
Then run:

```
python raw_gnss_analysis.py --archive gps_bike_full.zip --out raw_results
```

The script reads only the Pixel 2 and Pixel 3 XL `.txt` logs in the supplied
ZIP. It generates `raw_quality_by_lap.csv` and `raw_measurement_quality.png`.
The CSV and figure bundled here are the reference output.

## Definitions

- Each lap is the Wahoo FIT moving time window stated in the report with the
  empirical -43-second alignment applied. This is not a calibrated reference.
- Raw GPS L1: constellation type 1, carrier within 3 MHz of 1575.42 MHz.
- Raw coverage: 1-second bins with at least one qualifying raw observation.
- `C/N0`: the Android `Raw` Cn0DbHz field, median of raw rows in a lap.
- `pseudorange-rate uncertainty`: the Android-reported
  `PseudorangeRateUncertaintyMetersPerSecond` median, a *reported* uncertainty,
  not an empirical error or a true pseudorange residual.
- Android GPS callback availability: GPS-only `Fix` events in the phone location stream. This is **not equivalent** to the availability of independently logged NMEA position solutions.
- Recorded paths displayed in the appendix use GPS-only **processed** fixes,
  not an independently solved trajectory from raw pseudorange observations.

## Limitations

No broadcast ephemeris/navigation data are present in these archives, and
both Pixel GNSS log files contain zero `Nav` messages. The RINEX `.26o` files
contain observations, not broadcast navigation ephemerides. A raw-derived
standalone trajectory would require obtaining an appropriate nav file, clock
and signal corrections, screening, and a validated positioning solver.

The full study has one ride and a sequential crossover; observations are
correlated within satellite and time, and differences cannot be attributed
solely to placement. The Wahoo is not surveyed ground truth.

## Additional NMEA validation

Run `python3 nmea_validation.py --archive gps_bike_full.zip --out outputs/nmea_summary.csv` from the repository root. For Pixel 3 XL in the jersey pocket on Lap 4, 83 Android `Fix,GPS` callbacks were found, while 394 valid NMEA RMC records and 394 valid GGA records were recorded (paired messages, not separate fixes). This disproves interpreting the 21% callback rate as 21% position-solution availability. The result depends on an empirically aligned window, so callback delivery times need not coincide exactly with solution epochs.
