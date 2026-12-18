# Model Card: Punjab & All-India Agro-Hydro-Economic System (v2.0)

## 1. Purpose & Research Question
Can satellite-driven hydrological modeling, global irrigation technology benchmarks, and constrained agricultural optimization identify economically viable crop transitions that reduce long-term groundwater depletion in Punjab and across India while protecting BPL agricultural labor incomes?

## 2. Primary Data Sources
- **Hydrology & Climate (GEE 2010–2025):** NASA GRACE / GRACE-FO JPL Mascon V04 (`lwe_thickness`), UCSB CHIRPS Pentad rainfall, ECMWF ERA5-Land monthly air temperature (`temperature_2m`), MODIS `MOD16A2` ET, `MOD13Q1` NDVI, `MCD19A2` AOD, and NASA FIRMS active fires.
- **Baselines & Costs:** CGWB 2025 Dynamic Ground Water Resources (`26.27 BCM` extraction vs. `18.60 BCM` recharge), CACP/DES KMS 2026–27 MSP & A2+FL cost schedules, PSPCL 2025–26 power subsidy (`₹11,249 Cr`), and 2025 PLFS rural wages.
- **Trade & Macro Scenarios:** December 2026 India–EU FTA and India–US Interim Bilateral Trade Agreement (staples excluded from import concessions; export pull on GI Basmati, cotton, horticulture, and bio-economy off-take), World Bank Oct 2026 poverty baseline, and a `1.55×` agro-rural I-O multiplier.

## 3. Core Validation & Uncertainty Metrics
- **Out-of-Sample Forecast (2022–2025):** `SARIMAX` RMSE = `9.30 cm` vs. naive linear trend RMSE = `7.51 cm`, confirming a dominant chronic structural trend (`-2.51` to `-2.33 cm/yr`, break `p = 0.7990`).
- **District Sustainability Index:** Spearman rank correlation across weighting schemes: Equal vs. PCA = `0.998`, Equal vs. Entropy = `0.971`.
- **Monte Carlo (1,000 runs, ±8% water duty, ±7% price shocks):** Optimal 20.5 BCM cap scenario saves `5.77 BCM/yr` (`90% CI: [4.4, 7.1] BCM/yr`).

## 4. Known Limitations & Scaling Path
- **GRACE Footprint:** Effective resolution is ~300 km; block-level deployment must pair satellite anomalies with CGWB observation wells.
- **Mechanistic Counterfactuals:** Water-balance shifts assume ~`1.99 cm` LWE per BCM over Punjab's `50,362 km²` (total terrestrial water storage, not drainable aquifer yield alone).
- **Global PhD Extension:** This same parameter-driven pipeline generalizes directly to groundwater-stressed basins in Sub-Saharan Africa, the Middle East, and South America once local crop-duty and wage schedules are supplied.
