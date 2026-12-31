# German transmission grid and regional inputs

## Grid

* `de_buses.csv`: 750 German buses, with voltage, AC/DC flag, longitude, latitude and construction flag.
* `de_lines.csv`: 848 AC lines with both ends in Germany; length in km (converted from metres).
* `de_transformers.csv`: 192 transformers with both ends in Germany.

Original source: B. Xiong, D. Fioriti, F. Neumann, I. Riepin and T. Brown (2024),
*Prebuilt Electricity Network for PyPSA-Eur based on OpenStreetMap Data*, version 0.1, Zenodo,
https://doi.org/10.5281/zenodo.12799202 (https://zenodo.org/records/12799202).
© OpenStreetMap contributors. These grid extracts, and the derived clustering maps and corridor results,
are available under the **Open Database License (ODbL) 1.0**, https://opendatacommons.org/licenses/odbl/1-0/.

The extracts were taken from the Netzschleuder v0.1 CSV conversion of the same dataset
(https://networks.skewed.de/net/pypsa_eur_grid/files/v0.1.csv.zip, MD5 `810ba160604a98c5b3570b64c16e1a24`).
German bus identifiers and coordinates and the German transformers were checked against the original Zenodo
`buses.csv` and `transformers.csv`. No internal German DC links are present in this version of the dataset.

## Weather

`weather_sites.csv` and `weather_2019.csv.gz`: hourly 2019 (UTC) wind speed at 100 m [m/s] and shortwave radiation
[W/m2] at 12 sites, from the Open-Meteo historical weather API (https://open-meteo.com/en/docs/historical-weather-api),
requested with `models=era5`. ERA5 is the Copernicus Climate Change Service reanalysis.
Open-Meteo data: CC BY 4.0 (https://open-meteo.com/en/terms). Contains modified Copernicus Climate Change Service information.
The 12 sites are the buses closest to the centres of a deterministic 12-cluster k-means partition of the AC buses;
`grid_lat` and `grid_lon` are the weather grid cells returned by the API.
The weather covers 2019, whereas the grid snapshot is from 2024; the combination is a modelling approximation.

## Cities

`de_cities.csv`: 58 German populated places from Natural Earth 1:10m populated places
(https://www.naturalearthdata.com/downloads/10m-cultural-vectors/), public domain, taken from the
`ne_10m_populated_places_simple.geojson` file of https://github.com/nvkelso/natural-earth-vector.
Population is the `pop_max` field. Used only as an alternative **proxy** for the location of demand.
Made with Natural Earth.
