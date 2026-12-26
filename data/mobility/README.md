# data/mobility/bast_pkw_week_hourly.csv

Week-hourly passenger-car traffic counts for Germany, used by `pypsalab.ev` (v0.9.0) as the mobility profile
for electric-vehicle driving, plug-in availability and unmanaged charging.

Source: *Week-Hourly vehicle activity profiles for Germany based on BASt measurements*, Zenodo record 16964996,
version 2025-08-13 (https://zenodo.org/records/16964996), file `pkw.csv` (passenger cars). The profiles aggregate
permanent automatic counting stations of the Bundesanstalt fuer Strassenwesen (BASt) by weekday and hour and are used
by PyPSA-Eur. Licence: Creative Commons Attribution 4.0 (CC BY 4.0).

The file is copied unchanged. The first two lines are metadata (`File generated for type: Pkw_`,
`Time of generation:2016-08-28 00:44:15`); the table starts on line 3.

| column | meaning |
|---|---|
| day | weekday, 0 = Monday ... 6 = Sunday (local time) |
| hour | hour of day, 0-23 (local time) |
| count | aggregated passenger-car count |
| n_counts | number of station counts behind the value |

168 rows (7 days x 24 hours). `pypsalab.ev.hourly_profiles` repeats the week over 2019 and maps Europe/Berlin local
time to UTC.
