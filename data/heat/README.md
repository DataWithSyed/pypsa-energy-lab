# data/heat/de_heat_2019.csv

German building heat demand and air-source heat-pump COP for 2019, hourly (UTC), 8,760 rows.

| column | unit | meaning |
|---|---|---|
| utc_timestamp | UTC | start of the hour |
| space_mw | MW_th | space-heating demand, SFH + MFH + COM |
| water_mw | MW_th | hot-water demand, SFH + MFH + COM |
| cop_ashp_radiator | - | COP of air-source heat pumps, space heating with radiators (used for space heat) |
| cop_ashp_floor | - | COP of air-source heat pumps, floor heating (not used by the model) |
| cop_ashp_water | - | COP of air-source heat pumps, water heating (used for water heat) |
| cop_gshp_radiator | - | COP of ground-source heat pumps, radiators (not used by the model) |

Source: Open Power System Data, *When2Heat* heating profiles, version 2023-07-27
(https://data.open-power-system-data.org/when2heat/2023-07-27, DOI 10.25832/when2heat/2023-07-27),
licence Creative Commons Attribution 4.0 (CC BY 4.0). Method: Ruhnau, O., Hirth, L., Praktiknjo, A. (2019),
"Time series of heat demand and heat pump efficiency for energy system modeling", *Scientific Data* 6, 189;
Ruhnau, O. and Muessel, J. (2023), update and extension of the When2Heat dataset.

Processing (checked against the source file on 2026-12-25, max. difference 5e-5 MW from rounding):

* When2Heat publishes absolute demand only up to 2015. For 2019 it publishes normalised profiles
  (`DE_heat_profile_<use>_<building>`, summing to about 1,000,000 per year). Each 2019 profile was multiplied by the
  2015 annual German demand of the same series (space: SFH 219.78, MFH 94.19, COM 168.90 TWh; water: SFH 43.58,
  MFH 18.68, COM 27.68 TWh) and summed over building types. The 2019 level is therefore a **proxy**: totals are
  482.95 TWh space and 89.92 TWh water (572.87 TWh).
* One UTC hour is missing in When2Heat at the 2019 autumn DST switch (2019-10-27 01:00 UTC). Demand and COP in that
  hour are linearly interpolated between the neighbouring hours.
* COP values are taken unchanged from When2Heat, which derives them from reanalysis weather (air temperature, with a
  wind-speed correction for air-source units).
