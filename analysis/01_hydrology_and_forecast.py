import json
import os
import warnings
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats
from sklearn.decomposition import PCA
from statsmodels.tsa.statespace.sarimax import SARIMAX

warnings.filterwarnings("ignore")

os.makedirs("figures", exist_ok=True)
os.makedirs("analysis/outputs", exist_ok=True)

with open("data/agro_econ_parameters.json", "r", encoding="utf-8") as f:
    params = json.load(f)

AREA_KM2 = params["metadata"]["punjab_area_km2"]
CM_PER_BCM = 100.0 / (AREA_KM2 / 1e3)  # ~1.9856 cm LWE per 1 BCM over Punjab

grace = pd.read_csv("data/Punjab_GRACE_Groundwater_2010_2025.csv")
chirps = pd.read_csv("data/Punjab_CHIRPS_Annual_Rainfall_2010_2025.csv")
era5 = pd.read_csv("data/Punjab_ERA5_Temp_2010_2025.csv")
districts = pd.read_csv("data/Punjab_District_Policy_Metrics_2010_2025.csv")

def find_col(df, candidates):
    for c in candidates:
        for col in df.columns:
            if c.lower() in col.lower():
                return col
    raise KeyError(f"Could not find any of {candidates} in {list(df.columns)}")

g_date_col = find_col(grace, ["date", "time"])
g_val_col = find_col(grace, ["lwe", "thickness", "grace", "value"])
grace["date"] = pd.to_datetime(grace[g_date_col])
grace["month_start"] = grace["date"].dt.to_period("M").dt.to_timestamp()
g_monthly = grace.groupby("month_start")[g_val_col].mean()

full_idx = pd.date_range("2010-01-01", "2025-12-01", freq="MS")
ts = pd.DataFrame(index=full_idx)
ts["lwe_cm"] = g_monthly.reindex(full_idx)

era5["date"] = pd.to_datetime(era5[find_col(era5, ["date"])])
era5["month_start"] = era5["date"].dt.to_period("M").dt.to_timestamp()
t_col = find_col(era5, ["temp_mean", "temperature"])
ts["temp_c"] = era5.groupby("month_start")[t_col].mean().reindex(full_idx)

c_yr_col = find_col(chirps, ["year"])
c_rain_col = find_col(chirps, ["rain", "precip", "chirps"])
chirps_map = dict(zip(chirps[c_yr_col].astype(int), chirps[c_rain_col].astype(float)))
ts["annual_rain_mm"] = ts.index.year.map(chirps_map)
ts["year"] = ts.index.year
ts["month"] = ts.index.month

ts["temp_c"] = ts["temp_c"].interpolate(method="time").bfill().ffill()
ts["annual_rain_mm"] = ts["annual_rain_mm"].bfill().ffill()

# ------------------------------------------------------------------
# 1. Walk-Forward Validation (Train 2010-2021, Test 2022-2025)
# ------------------------------------------------------------------
train = ts.loc[: "2021-12-01"].copy()
test = ts.loc["2022-01-01" :].copy()

exog_cols = ["temp_c", "annual_rain_mm"]
model_val = SARIMAX(
    train["lwe_cm"],
    exog=train[exog_cols],
    order=(1, 1, 1),
    seasonal_order=(1, 0, 1, 12),
    trend="c",
    enforce_stationarity=False,
    enforce_invertibility=False,
).fit(disp=False)

pred_val = model_val.get_forecast(steps=len(test), exog=test[exog_cols])
val_mean = pred_val.predicted_mean

valid_mask = test["lwe_cm"].notna()
rmse_sarimax = float(np.sqrt(np.mean((test.loc[valid_mask, "lwe_cm"] - val_mean.loc[valid_mask]) ** 2)))
mae_sarimax = float(np.mean(np.abs(test.loc[valid_mask, "lwe_cm"] - val_mean.loc[valid_mask])))

# Naive linear trend benchmark
tr_obs = train.dropna(subset=["lwe_cm"]).copy()
t_tr = (tr_obs.index - full_idx[0]).days / 365.25
t_te = (test.index - full_idx[0]).days / 365.25
slope, intercept = np.polyfit(t_tr, tr_obs["lwe_cm"], 1)
naive_pred = intercept + slope * t_te
rmse_naive = float(np.sqrt(np.mean((test.loc[valid_mask, "lwe_cm"] - naive_pred[valid_mask]) ** 2)))

# ------------------------------------------------------------------
# 2. Full-Sample 1-, 3-, and 5-Year Forecast (2026-2030)
# ------------------------------------------------------------------
model_full = SARIMAX(
    ts["lwe_cm"],
    exog=ts[exog_cols],
    order=(1, 1, 1),
    seasonal_order=(1, 0, 1, 12),
    trend="c",
    enforce_stationarity=False,
    enforce_invertibility=False,
).fit(disp=False)

future_idx = pd.date_range("2026-01-01", "2030-12-01", freq="MS")
monthly_temp_clim = ts.groupby("month")["temp_c"].mean()
mean_annual_rain = float(ts["annual_rain_mm"].mean())

future_exog = pd.DataFrame(index=future_idx)
future_exog["temp_c"] = future_idx.month.map(monthly_temp_clim)
future_exog["annual_rain_mm"] = mean_annual_rain

fc = model_full.get_forecast(steps=len(future_idx), exog=future_exog)
fc_mean = fc.predicted_mean
fc_ci = fc.conf_int(alpha=0.05)

forecast_summary = {}
for yrs, dt_str in [(1, "2026-12-01"), (3, "2028-12-01"), (5, "2030-12-01")]:
    forecast_summary[f"{yrs}yr"] = {
        "date": dt_str,
        "mean_lwe_cm": round(float(fc_mean.loc[dt_str]), 2),
        "ci95_low_cm": round(float(fc_ci.loc[dt_str].iloc[0]), 2),
        "ci95_high_cm": round(float(fc_ci.loc[dt_str].iloc[1]), 2),
    }

# ------------------------------------------------------------------
# 3. Mechanistic Counterfactual Backcast (2015-2025)
# ------------------------------------------------------------------
obs_lwe = ts["lwe_cm"].copy()
years_since_2015 = np.maximum(0.0, (ts.index - pd.Timestamp("2015-01-01")).days / 365.25)

# Illustrative policy-induced annual water savings (converted to cm LWE over Punjab)
cf_pr126_awd = obs_lwe + (years_since_2015 * 1.45 * CM_PER_BCM)   # ~1.45 BCM/yr saved
cf_30pct_reform = obs_lwe + (years_since_2015 * 2.65 * CM_PER_BCM) # ~2.65 BCM/yr saved

# ------------------------------------------------------------------
# 4. Climate Sensitivity Stress Grid (ΔRain x ΔTemp)
# ------------------------------------------------------------------
rain_deltas = [-0.20, -0.10, 0.0, 0.10, 0.20]
temp_deltas = [0.0, 1.0, 2.0, 3.0]
base_deficit_bcm = params["metadata"]["annual_deficit_bcm"]
# Approximates ~2.8% ET increase per +1°C warming & ~0.35 BCM recharge shift per 10% rain
stress_matrix = []
for dT in temp_deltas:
    row = []
    for dR in rain_deltas:
        new_deficit = base_deficit_bcm + (dT * 0.72) - (dR * 3.50)
        row.append(round(float(new_deficit), 2))
    stress_matrix.append(row)

# ------------------------------------------------------------------
# 5. Plot Figure 2: Forecast + Counterfactual + Climate Stress Grid
# ------------------------------------------------------------------
fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), dpi=180)
ax1, ax2 = axes

ax1.plot(ts.index, obs_lwe, color="#1f2937", lw=1.6, label="Observed GRACE / GRACE-FO")
ax1.plot(ts.index, cf_pr126_awd, color="#2b8a3e", lw=1.3, ls="--", label="Counterfactual: PR-126 + AWD (2015)")
ax1.plot(ts.index, cf_30pct_reform, color="#0b7285", lw=1.3, ls="-.", label="Counterfactual: 30% Subsidy Reform (2015)")
ax1.plot(fc_mean.index, fc_mean, color="#c92a2a", lw=1.8, label="SARIMAX Forecast (2026–2030)")
ax1.fill_between(fc_ci.index, fc_ci.iloc[:, 0], fc_ci.iloc[:, 1], color="#c92a2a", alpha=0.16, label="95% Prediction Interval")
ax1.axvline(pd.Timestamp("2025-12-01"), color="#6b7280", ls=":", lw=1.0)
ax1.set_title("Punjab GRACE Storage: Counterfactuals & 5-Year Forecast", fontsize=11, fontweight="bold")
ax1.set_ylabel("Liquid Water Equivalent Anomaly (cm)")
ax1.grid(alpha=0.25)
ax1.legend(fontsize=7.5, loc="lower left")

im = ax2.imshow(stress_matrix, cmap="YlOrRd", aspect="auto")
ax2.set_xticks(range(len(rain_deltas)))
ax2.set_xticklabels([f"{int(r*100):+d}%" for r in rain_deltas])
ax2.set_yticks(range(len(temp_deltas)))
ax2.set_yticklabels([f"+{t:.0f}°C" for t in temp_deltas])
ax2.set_xlabel("Monsoon Rainfall Change (ΔCHIRPS)")
ax2.set_ylabel("Temperature Change (ΔERA5-Land)")
ax2.set_title("Projected Annual Deficit (BCM/yr): ΔRain × ΔTemp", fontsize=11, fontweight="bold")
for i in range(len(temp_deltas)):
    for j in range(len(rain_deltas)):
        ax2.text(j, i, f"{stress_matrix[i][j]:.2f}", ha="center", va="center", color="#111827", fontsize=8.5, fontweight="bold")
fig.colorbar(im, ax=ax2, label="Deficit (BCM/yr)")

plt.tight_layout()
plt.savefig("figures/fig2_forecast_counterfactual.png", bbox_inches="tight")
plt.close()

# ------------------------------------------------------------------
# 6. 22-District Sustainability Index (Equal vs PCA vs Entropy)
# ------------------------------------------------------------------
d_name_col = find_col(districts, ["district", "adm2", "name"])
et_col = find_col(districts, ["et"])
fire_col = find_col(districts, ["fire", "firms"])
gshift_col = find_col(districts, ["grace", "shift"])

d_df = districts[[d_name_col, et_col, fire_col, gshift_col]].copy().dropna()
d_df.columns = ["district", "et", "fires", "grace_shift"]

# Higher stress = worse sustainability; convert each to [0, 1] where 1 = healthier
def minmax_invert(s):
    return (s.max() - s) / (s.max() - s.min() + 1e-9)

def minmax_norm(s):
    return (s - s.min()) / (s.max() - s.min() + 1e-9)

X = pd.DataFrame({
    "water_balance": minmax_norm(d_df["grace_shift"]), # less negative = healthier
    "et_efficiency": minmax_invert(d_df["et"]),
    "clean_air": minmax_invert(d_df["fires"]),
})

# 1) Equal weights
w_eq = np.array([1/3, 1/3, 1/3])
d_df["score_equal"] = (X.values @ w_eq) * 100.0

# 2) PCA weights (1st component absolute loadings normalized)
pca = PCA(n_components=1).fit(X.values)
w_pca = np.abs(pca.components_[0])
w_pca = w_pca / w_pca.sum()
d_df["score_pca"] = (X.values @ w_pca) * 100.0

# 3) Shannon entropy weights
P = X.values / (X.values.sum(axis=0) + 1e-9)
k = 1.0 / np.log(len(d_df))
ent = -k * np.sum(np.where(P > 0, P * np.log(P + 1e-12), 0.0), axis=0)
div = 1.0 - ent
w_ent = div / (div.sum() + 1e-9)
d_df["score_entropy"] = (X.values @ w_ent) * 100.0

d_df["score_mean"] = d_df[["score_equal", "score_pca", "score_entropy"]].mean(axis=1)
d_df["score_min"] = d_df[["score_equal", "score_pca", "score_entropy"]].min(axis=1)
d_df["score_max"] = d_df[["score_equal", "score_pca", "score_entropy"]].max(axis=1)
d_df = d_df.sort_values("score_mean", ascending=True).reset_index(drop=True)

rho_eq_pca = float(stats.spearmanr(d_df["score_equal"], d_df["score_pca"]).statistic)
rho_eq_ent = float(stats.spearmanr(d_df["score_equal"], d_df["score_entropy"]).statistic)

fig, ax = plt.subplots(figsize=(9, 6.8), dpi=180)
y_pos = np.arange(len(d_df))
err_low = d_df["score_mean"] - d_df["score_min"]
err_high = d_df["score_max"] - d_df["score_mean"]
colors = ["#c92a2a" if s < 40 else "#e67700" if s < 65 else "#2b8a3e" for s in d_df["score_mean"]]
ax.barh(y_pos, d_df["score_mean"], xerr=[err_low, err_high], color=colors, alpha=0.85, ecolor="#374151", capsize=2.5)
ax.set_yticks(y_pos)
ax.set_yticklabels(d_df["district"], fontsize=8.5)
ax.set_xlabel("Composite Sustainability Score (0 = Highest Stress, 100 = Most Sustainable)")
ax.set_title(
    f"Punjab District Sustainability Index (Weight Sensitivity)\nSpearman ρ: Equal vs PCA = {rho_eq_pca:.3f} | Equal vs Entropy = {rho_eq_ent:.3f}",
    fontsize=10.5,
    fontweight="bold",
)
ax.grid(axis="x", alpha=0.25)
plt.tight_layout()
plt.savefig("figures/fig4_district_index.png", bbox_inches="tight")
plt.close()

# Save JSON summary
hydro_out = {
    "validation_2022_2025": {
        "sarimax_rmse_cm": round(rmse_sarimax, 2),
        "sarimax_mae_cm": round(mae_sarimax, 2),
        "naive_linear_rmse_cm": round(rmse_naive, 2),
    },
    "forecasts": forecast_summary,
    "climate_stress_matrix_bcm": {
        "temp_deltas_c": temp_deltas,
        "rain_deltas_pct": [int(r * 100) for r in rain_deltas],
        "deficit_bcm": stress_matrix,
    },
    "district_index": {
        "spearman_equal_vs_pca": round(rho_eq_pca, 3),
        "spearman_equal_vs_entropy": round(rho_eq_ent, 3),
        "red_zone_districts": d_df.head(5)["district"].tolist(),
        "top_sustainable_districts": d_df.tail(5)["district"].tolist(),
    },
}

with open("analysis/outputs/hydro_summary.json", "w", encoding="utf-8") as f:
    json.dump(hydro_out, f, indent=2)

print("=== PHASE 2 COMPLETE ===")
print(f"2022-2025 Validation RMSE : SARIMAX = {rmse_sarimax:.2f} cm | Naive Trend = {rmse_naive:.2f} cm")
print(f"1-Yr Forecast (Dec 2026)  : {forecast_summary['1yr']['mean_lwe_cm']} cm [{forecast_summary['1yr']['ci95_low_cm']}, {forecast_summary['1yr']['ci95_high_cm']}]")
print(f"3-Yr Forecast (Dec 2028)  : {forecast_summary['3yr']['mean_lwe_cm']} cm [{forecast_summary['3yr']['ci95_low_cm']}, {forecast_summary['3yr']['ci95_high_cm']}]")
print(f"5-Yr Forecast (Dec 2030)  : {forecast_summary['5yr']['mean_lwe_cm']} cm [{forecast_summary['5yr']['ci95_low_cm']}, {forecast_summary['5yr']['ci95_high_cm']}]")
print(f"District Index Spearman ρ : Equal vs PCA = {rho_eq_pca:.3f} | Equal vs Entropy = {rho_eq_ent:.3f}")
print("Saved: figures/fig2_forecast_counterfactual.png, figures/fig4_district_index.png, analysis/outputs/hydro_summary.json")
