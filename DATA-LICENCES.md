# Data, licences and attribution

The code is Apache 2.0. The tables in `data/` are derived from the open data below and are published under the same terms as their sources, which allow commercial use with attribution. None needs an account or a key.

| Data | Publisher | Licence, in its publisher's words | Used for |
|---|---|---|---|
| [Road safety data](https://www.data.gov.uk/dataset/cb7ae6f0-4be6-4935-9277-47e5ce24a11f/road-accidents-safety-data): collisions, last five years (2021 to 2025) | Department for Transport | "All content is available under the Open Government Licence v3.0, except where otherwise stated" (the same page) | the record of each stretch, the formula and the test |
| [OS Open Roads](https://www.ordnancesurvey.co.uk/products/os-open-roads), October 2026 | Ordnance Survey | "OS OpenData is licensed under the Open Government Licence" ([OS](https://www.ordnancesurvey.co.uk/business-government/tools-support/open-data-support)) | the roads, their class, number and name, and their shape |
| [Road traffic statistics](https://roadtraffic.dft.gov.uk/downloads): average vehicles a day (AADF) at every count point, 2021 to 2025 | Department for Transport | "All content is available under the Open Government Licence v3.0, except where otherwise stated" ([downloads page](https://roadtraffic.dft.gov.uk/downloads)) | traffic on main roads |
| [ONS Postcode Directory](https://www.arcgis.com/home/item.html?id=c30935856807445cb57da840abf54b29), November 2026 | Office for National Statistics | postcode products "are subject to the Open Government Licence" ([ONS](https://www.ons.gov.uk/methodology/geography/licences)). No Northern Ireland postcode is used | where a postcode is, and how built-up a place is |
| [Outlines of counties and unitary authorities (December 2024), of regions (December 2024) and of England (December 2025)](https://geoportal.statistics.gov.uk/) | Office for National Statistics | "supplied under the Open Government Licence" ([ONS](https://www.ons.gov.uk/methodology/geography/licences)) | which council looks after a road, and keeping answers to England |

The [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/) allows you to use the information "commercially and non-commercially".

Attribution to keep if you reuse the tables:

> Contains Department for Transport data licensed under the Open Government Licence v3.0. Source: Office for National Statistics licensed under the Open Government Licence v3.0.
> Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail copyright and database right 2026.

The page loads its background map from OpenStreetMap (© OpenStreetMap contributors, Open Database Licence) and the map program Leaflet (BSD 2-Clause) from unpkg.com. No OpenStreetMap data is in the tables.

The collision file holds no names. The tables here keep only counts for each stretch of road, not single collisions, dates or people.

## Where the build looks for the downloads

`scripts/fetch_data.py` writes `collisions.csv`, `aadf.zip`, `onspd.zip`, `openroads.gpkg`, `neighbours.geojson`, `regions.geojson` and `authorities.geojson` into the folder you give it. The other scripts keep their own files in `work/` in the same folder.

DfT replaces the collision file every year under the same address. Ordnance Survey replaces OS Open Roads twice a year. A later download gives slightly different numbers.
