# Punjab Agro-Hydrology & Atmospheric Systems Monitor (2010–2025)


[![Launch Live Earth Engine Map](https://img.shields.io/badge/Launch%20Live%20Map-Google%20Earth%20Engine-4285F4?style=for-the-badge&logo=googleearthengine&logoColor=white)](https://indo-gangetic-2026.projects.earthengine.app/view/punjab-agro-hydrology)

[![Launch Policy Simulator](https://img.shields.io/badge/Launch%20Policy%20Simulator-GitHub%20Pages-0EA5E9?style=for-the-badge&logo=github&logoColor=white)](https://karanveersinghb.github.io/punjab-agro-hydrology-monitor/)

[![Punjab Agro-Hydrology Monitor Preview](figures/app_preview.png)](https://indo-gangetic-2026.projects.earthengine.app/view/punjab-agro-hydrology)

## Overview
An interactive, multi-sensor Google Earth Engine application and batch data pipeline evaluating 16 years (2010–2025) of coupled hydrological, agronomic, and atmospheric dynamics across Punjab, India. Combining orbital remote sensing with institutional procurement and groundwater records, this tool isolates anthropogenic extraction and crop-residue burning from background climate variability.

## Key Findings
* **Post-2017 Groundwater Acceleration:** NASA GRACE and GRACE-FO mascon records show terrestrial water mass anomalies declining from roughly `0 to -30 cm` (2010–2017) to a trough near `-68 cm` by 2022, remaining depressed between `-50 and -60 cm` through 2025[cite: 2, 14].
* **Extraction vs. Rainfall Supply:** CHIRPS precipitation series remain stationary across the 16-year window, demonstrating that aquifer depletion is driven by subsidized tubewell extraction and paddy evapotranspiration rather than meteorological drought[cite: 5, 14].
* **Seasonal Atmospheric Shock:** FIRMS thermal detections and MODIS Aerosol Optical Depth (AOD) isolate recurring October–December particulate spikes driven by narrow paddy-to-wheat turnaround windows and high capital costs for in-situ residue management machinery.

## Satellite & Spatial Pipeline
| Layer / Variable | Dataset | Spatial Resolution | Role in Analysis |
| :--- | :--- | :--- | :--- |
| **Groundwater Anomaly** | `NASA/GRACE/MASS_GRIDS_V04/MASCON_CRI` | ~55.7 km (`0.5°` grid) | Tracks liquid water equivalent thickness (`lwe_thickness`) across mission epochs |
| **Crop Water Demand** | `MODIS/061/MOD16A2` | 500 m (8-day) | Measures surface evapotranspiration (`ET`) driven by flooded paddy cultivation |
| **Vegetation Density** | `MODIS/061/MOD13Q1` | 250 m (16-day) | Captures seasonal rice–wheat monoculture intensity (`NDVI`) |
| **Precipitation Supply** | `UCSB-CHG/CHIRPS/PENTAD` | ~5.6 km (5-day) | Establishes baseline monsoon rainfall supply independent of pumping |
| **Crop Residue Fires** | `FIRMS` (`T21`) | 1 km (daily) | Maps cumulative active fire density across districts |
| **Winter Aerosol Load** | `MODIS/061/MCD19A2_GRANULES` | 1 km (daily) | Quantifies Oct–Dec optical depth (`Optical_Depth_047`) via CSV batch export |
| **District Boundaries** | `FAO/GAUL/2015/level2` | Vector | Enables sub-state spatial targeting across Punjab's districts |

Methodological Limitations

Spatial Granularity: GRACE Mascon solutions resolve broad regional mass changes (~300 km effective footprint) and require cross-validation with Central Ground Water Board (CGWB) observation wells for block-level aquifer management.

Orbital Transition Gap: The linear segment between mid-2017 and mid-2018 reflects the hardware gap between the decommissioning of the original GRACE satellites and the commissioning of GRACE-FO.

Cloud & Overpass Constraints: Optical aerosol retrievals (MODIS AOD) and thermal fire counts (FIRMS) under-sample episodes obscured by dense winter fog or occurring outside satellite overpass windows.

Data Acknowledgments & Citations
GRACE / GRACE-FO: GRACE land data are available at https://grace.jpl.nasa.gov, supported by the NASA MEaSUREs Program (Wiese et al., 2023, JPL RL06.1Mv03 / V04 Mascon).

MODIS & FIRMS: NASA LP DAAC (MOD16A2, MOD13Q1, MCD19A2) and NASA LANCE FIRMS.

Precipitation: Funk et al., The Climate Hazards Infrared Precipitation with Stations—a new environmental record for monitoring extremes, Scientific Data (UCSB CHIRPS).


## Quantitative Highlights (2010–2025 Data + 2026–2030 Projections)

| Module | Headline Result | Key Detail |
| :--- | :--- | :--- |
| **Segmented GRACE Regression** | `-2.51` to `-2.33 cm/yr` | Break `p = 0.7990`, Adj. `R² = 0.933` (chronic structural drain) |
| **5-Year Forecast (Dec 2030)** | `-75.5 cm` `[-95.11, -55.88]` | 2022–2025 validation RMSE: `9.30 cm` (`SARIMAX`) vs `7.51 cm` (linear) |
| **22-District Index** | `ρ = 0.998` / `0.971` | Equal vs. PCA / Entropy rank stability |
| **Optimal Scenario (20.5 BCM + EU/US Trade)** | `5.77 BCM/yr` saved | `75.2%` of deficit closed; MC 90% CI `[4.4, 7.1]` BCM/yr |
| **Fiscal, Carbon & Depth Penalty** | `₹676.1 Cr` power + `₹818.0 Cr` CO₂e | `+5m` water table drop adds `+₹549.7 Cr/yr` pumping cost |
| **Macro Agri-GVA & BPL Labor** | `+₹8,234.0 Cr` GSDP lift | `+₹2,394.1 Cr` wage bill (~`997,537` BPL HH equiv.) |

### Generated Figures
- `figures/fig1_systems_synthesis.png` — HAC-robust structural trend & subsidy reallocation
- `figures/fig2_forecast_counterfactual.png` — 1/3/5-yr forecast, counterfactuals & `ΔRain × ΔTemp` stress grid
- `figures/fig3_crop_trade_pareto.png` — Crop × Global Irrigation Pareto frontier & Monte Carlo uncertainty
- `figures/fig4_district_index.png` — 22-district sustainability index with weighting sensitivity bars
- `figures/fig5_india_crop_allocation.png` — All-India agro-climatic crop relocation matrix
