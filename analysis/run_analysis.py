import os
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.optimize import linprog
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

os.makedirs("figures", exist_ok=True)

# -------------------------------------------------------------------------
# 1. LOAD EXPORTED EARTH ENGINE CSVs
# -------------------------------------------------------------------------
grace = pd.read_csv("data/Punjab_GRACE_Groundwater_2010_2025.csv")
rain = pd.read_csv("data/Punjab_CHIRPS_Annual_Rainfall_2010_2025.csv")
aod = pd.read_csv("data/Punjab_Weekly_Smog_AOD_2010_2025.csv")

grace["Date"] = pd.to_datetime(grace["Date"])
grace = grace.sort_values("Date").dropna(subset=["LWE_cm"]).reset_index(drop=True)
grace["Year_Frac"] = grace["Date"].dt.year + (grace["Date"].dt.dayofyear - 1) / 365.25
grace["Year"] = grace["Date"].dt.year

# Merge annual rainfall as a climate control variable
grace = grace.merge(rain[["Year", "Annual_Rainfall_mm"]], on="Year", how="left")

# -------------------------------------------------------------------------
# 2. SEGMENTED STRUCTURAL BREAK REGRESSION (PRE- vs. POST-2017)
# -------------------------------------------------------------------------
# Breakpoint at 2017.5 (mid-2017 GRACE decommissioning / deep aquifer shift)
t0 = 2010.0
break_yr = 2017.5

grace["t"] = grace["Year_Frac"] - t0
grace["post_2017"] = (grace["Year_Frac"] >= break_yr).astype(int)
grace["t_post"] = np.maximum(0, grace["Year_Frac"] - break_yr)
grace["sin_yr"] = np.sin(2 * np.pi * grace["Year_Frac"])
grace["cos_yr"] = np.cos(2 * np.pi * grace["Year_Frac"])

X = sm.add_constant(
    grace[["t", "post_2017", "t_post", "Annual_Rainfall_mm", "sin_yr", "cos_yr"]]
)
y = grace["LWE_cm"]

# Newey-West HAC standard errors (maxlags=3) to account for serial correlation
model = sm.OLS(y, X).fit(cov_type="HAC", cov_kwds={"maxlags": 3})

pre_slope = model.params["t"]
post_slope = model.params["t"] + model.params["t_post"]
slope_diff_p = model.pvalues["t_post"]
rain_p = model.pvalues["Annual_Rainfall_mm"]

print("=== SEGMENTED GROUNDWATER DEPLETION REGRESSION (HAC ROBUST) ===")
print(f"Pre-2017 Depletion Rate : {pre_slope:.2f} cm/year (p = {model.pvalues['t']:.4f})")
print(f"Post-2017 Depletion Rate: {post_slope:.2f} cm/year")
print(f"Slope Change (t_post)   : {model.params['t_post']:.2f} cm/year (p = {slope_diff_p:.4f})")
print(f"Annual Rainfall Control : {model.params['Annual_Rainfall_mm']:.4f} cm/mm (p = {rain_p:.4f})")
print(f"Adjusted R-squared      : {model.rsquared_adj:.3f}\n")

# -------------------------------------------------------------------------
# 3. CONSTRAINED FISCAL REALLOCATION OPTIMIZATION (LINEAR PROGRAMMING)
# -------------------------------------------------------------------------
# Decision variables (in INR Crore reallocated from Rs 11,249 Cr power subsidy):
#   x1: Direct Benefit Transfer (DBT) power cash-back ("Pani Bachao, Paisa Kamao")
#   x2: Per-acre crop diversification incentive (paddy -> maize/pulses/cotton)
#   x3: Viability gap funding for village CHCs + CBG straw collection hubs
#
# Objective: Maximize groundwater saved (Million Cubic Meters, MCM per INR Cr)
# Benchmark estimates derived from PAU/ICRIER pilot water-duty parameters:
#   x1 saves ~0.42 MCM/Cr, x2 saves ~0.68 MCM/Cr, x3 saves ~0.12 MCM/Cr (soil moisture)
c = [-0.42, -0.68, -0.12]  # Negative for maximization in scipy.optimize.linprog

# Constraints:
# 1. Total reallocation cap <= 30% of Rs 11,249 Cr (~Rs 3,375 Cr) for political feasibility
# 2. Minimum straw-hub floor (x3 >= Rs 450 Cr) to hit autumn air-quality targets
# 3. Diversification absorption cap (x2 <= Rs 1,800 Cr) due to cold-chain/procurement limits
A_ub = [
    [1, 1, 1],    # Total budget reallocation <= 3375 Cr
    [0, 0, -1],   # -x3 <= -450  (x3 >= 450 Cr)
    [0, 1, 0],    # x2 <= 1800 Cr
]
b_ub = [3375, -450, 1800]
bounds = [(300, 2000), (0, 1800), (450, 1000)]

res = linprog(c, A_ub=A_ub, b_ub=b_ub, bounds=bounds, method="highs")

if res.success:
    x1, x2, x3 = res.x
    total_water_bcm = -res.fun / 1000.0
    print("=== OPTIMAL SUBSIDY REALLOCATION (30% REFORM SCENARIO) ===")
    print(f"Power DBT Cash-Back (x1)      : Rs {x1:,.0f} Crore")
    print(f"Diversification Support (x2)  : Rs {x2:,.0f} Crore")
    print(f"CHC & CBG Straw Hubs (x3)     : Rs {x3:,.0f} Crore")
    print(f"Projected Annual Water Saved  : {total_water_bcm:.2f} Billion Cubic Meters (BCM/yr)\n")

# -------------------------------------------------------------------------
# 4. PUBLICATION-GRADE 3-PANEL FIGURE
# -------------------------------------------------------------------------
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
fig, axes = plt.subplots(3, 1, figsize=(11, 9.5), dpi=300)

# Panel A: GRACE Groundwater Anomaly + Fitted Piecewise Trend
ax1 = axes[0]
ax1.plot(grace["Date"], grace["LWE_cm"], color="#b91c1c", linewidth=1.6, label="GRACE / GRACE-FO Monthly LWE (cm)")
ax1.plot(grace["Date"], model.fittedvalues, color="#111827", linestyle="--", linewidth=1.3, label="Segmented Trend + Seasonal Fit")
ax1.axvspan(pd.Timestamp("2017-07-01"), pd.Timestamp("2018-05-31"), color="#9ca3af", alpha=0.25, label="GRACE to GRACE-FO Mission Gap")
ax1.set_ylabel("Water Anomaly (cm)")
ax1.set_title("A. Punjab Groundwater Mass Depletion (2010–2025): Post-2017 Acceleration", loc="left", fontweight="bold")
ax1.legend(loc="lower left", frameon=False, fontsize=8.5)
ax1.grid(axis="y", linestyle=":", alpha=0.5)

# Panel B: CHIRPS Annual Precipitation
ax2 = axes[1]
ax2.bar(rain["Year"], rain["Annual_Rainfall_mm"], color="#2563eb", alpha=0.85, width=0.6)
ax2.axhline(rain["Annual_Rainfall_mm"].mean(), color="#1e3a8a", linestyle="--", linewidth=1.2, label=f"16-Yr Mean ({rain['Annual_Rainfall_mm'].mean():.0f} mm/yr)")
ax2.set_ylabel("Rainfall (mm/yr)")
ax2.set_title("B. CHIRPS Annual Precipitation Supply (Stationary Monsoon Baseline)", loc="left", fontweight="bold")
ax2.legend(loc="upper right", frameon=False, fontsize=8.5)
ax2.grid(axis="y", linestyle=":", alpha=0.5)

# Panel C: Winter Oct-Dec Weekly MODIS AOD
ax3 = axes[2]
aod_clean = aod.dropna(subset=["AOD_047"]).reset_index(drop=True)
ax3.bar(range(len(aod_clean)), aod_clean["AOD_047"], color="#6b21a8", width=0.85)
tick_positions = [i for i, w in enumerate(aod_clean["WeekStr"]) if w.endswith("-10-01") or "-10-02" in w]
ax3.set_xticks(tick_positions)
ax3.set_xticklabels([aod_clean.loc[i, "WeekStr"][:4] for i in tick_positions])
ax3.set_ylabel("MODIS AOD (0.47 µm)")
ax3.set_title("C. Seasonal Atmospheric Aerosol Load (Oct–Dec Weekly Composites, 2010–2025)", loc="left", fontweight="bold")
ax3.grid(axis="y", linestyle=":", alpha=0.5)

plt.tight_layout()
plt.savefig("figures/fig1_systems_synthesis.png")
print("Saved figure to figures/fig1_systems_synthesis.png")
