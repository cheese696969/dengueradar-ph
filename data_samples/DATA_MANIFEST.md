# Data Manifest

Track local dataset versions, sources, date ranges, and row counts here without committing large raw files to Git.
20-row schema fixtures (without raw WKT `geometry`) are committed in `data_samples/sample_<filename>`.

All local datasets cover 12 Philippine cities/municipalities (879 barangays across 10 regions: Dagupan City, Palayan City, Legazpi City, Iloilo City, Mandaue City, Tacloban City, Zamboanga City, Cagayan de Oro City, Davao City, City of Mandaluyong, City of Navotas, and City of Muntinlupa).

| Dataset | Filename | Source | Date Range | Row Count | Notes |
| --- | --- | --- | --- | --- | --- |
| Location Lookup | `location.csv` | Project CCHAIN | _N/A_ (static) | 879 | Administrative hierarchy (`adm1`–`adm4` names & pcodes) + `brgy_total_area` across 12 `adm3_pcode` / 879 `adm4_pcode`. |
| Barangay Geography | `brgy_geography.csv` | Project CCHAIN | 2003-01-01 (static `S`) | 879 | Barangay area, distance to coast, `brgy_is_coastal`, and `POLYGON` WKT `geometry` (omitted from `sample_brgy_geography.csv`). |
| Climate & Atmosphere | `climate_atmosphere.csv` | Project CCHAIN | 2003-01-01 to 2022-12-31 | 6,421,095 | Daily (`D`) weather variables (`tave`, `tmin`, `tmax`, `heat_index`, `pr`, `wind_speed`, `rh`, `solar_rad`, `uv_rad`) for all 879 barangays. |
| WorldPop Population | `worldpop_population.csv` | WorldPop / Project CCHAIN | 2000-01-01 to 2020-01-01 | 18,459 | Annual (`Y`) barangay population counts & density statistics (`pop_count_*`, `pop_density_*`) for 879 barangays. |
| Google Open Buildings | `google_open_buildings.csv` | Google Open Buildings / Project CCHAIN | 2023-01-01 (`Y`) | 879 | Building footprint counts, area totals/means, size buckets, density, and `%` built-up area for 879 barangays. |
| Disease Surveillance (PIDSR DOH) | `disease_pidsr_totals.csv` | DOH PIDSR | 2008-01-07 to 2022-12-26 | 74,880 | Weekly (`W`) city-level (`adm3_pcode`, 12 cities) totals for 9 diseases; 9,360 `DENGUE FEVER` (`A90-A91`) rows (`PIDSR-DOH`, `W`, no `adm4_pcode` column). |
| Disease Surveillance (FHSIS LGU) | `disease_fhsis_totals.csv` | LGU FHSIS | 2013-01-01 to 2023-11-20 | 2,112 | Monthly (`M`) city-level (`adm3_pcode`, 6 cities) cases & deaths for 12 diseases; 228 `DENGUE FEVER` (`A90-A91`) rows (`FHSIS-LGU`, `M`, no `adm4_pcode` column). |
| Disease Surveillance (LGU Disaggregated) | `disease_lgu_disaggregated_totals.csv` | LGU PIDSR / FHSIS | 2010-01-11 to 2023-08-01 | 48,735 | Disaggregated by sex & age group across 5 `adm3_pcode` / 320 `adm4_pcode` (`M`: 1,508; `W`: 47,227); 41,642 `DENGUE FEVER` (`A90-A91`) rows (mostly `PIDSR-LGU`, `W`, `adm4_pcode` populated: 41,390). |
