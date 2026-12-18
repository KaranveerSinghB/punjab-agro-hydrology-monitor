import json
import os
import warnings
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.optimize import linprog

warnings.filterwarnings("ignore")
os.makedirs("figures", exist_ok=True)
os.makedirs("analysis/outputs", exist_ok=True)

with open("data/agro_econ_parameters.json", "r", encoding="utf-8") as f:
    P = json.load(f)

with open("analysis/outputs/hydro_summary.json", "r", encoding="utf-8") as f:
    HYDRO = json.load(f)

meta = P["metadata"]
lp_cfg = P["labor_and_poverty"]
crops = P["punjab_kharif_crops"]
irrs = P["global_irrigation_practices"]
deals = P["trade_and_industry_deals"]

BASE_EXTRACTION = meta["baseline_extraction_bcm"]
RECHARGE = meta["sustainable_recharge_bcm"]
ARABLE_MHA = meta["punjab_kharif_arable_mha"]
SHADOW_INR_KWH = meta["power_tariff_shadow_inr_per_kwh"]
GRID_KG_CO2_KWH = meta["grid_emission_factor_kg_co2_per_kwh"]
HEAD_M = meta["avg_pumping_head_m"]
PUMP_EFF = meta["pump_overall_efficiency"]
WAGE_BLENDED = lp_cfg["blended_rural_wage_inr"]
CARBON_INR_TCO2 = lp_cfg["carbon_credit_price_inr_per_tco2e"]
POVERTY_GAP_HH = lp_cfg["annual_poverty_gap_per_bpl_hh_inr"]
GVA_MULT = lp_cfg["agri_gva_rural_multiplier"]

# kWh needed to pump 1 m^3 of water at head_m: (rho * g * h) / (3.6e6 * eff)
KWH_PER_M3 = (1000.0 * 9.81 * HEAD_M) / (3.6e6 * PUMP_EFF)

# Build decision variable table (crop x irrigation tech)
def build_combos(deal_key):
    deal = deals[deal_key]
    rows = []
    for c_key, c in crops.items():
        p_mult = deal["price_multipliers"].get(c_key, 1.0)
        cap_mult = deal["cap_multipliers"].get(c_key, 1.0)
        straw_price = deal["straw_buyback_inr_per_tonne"]

        eff_price = (
            c["procurement_prob"] * c["msp_inr_per_qtl"]
            + (1.0 - c["procurement_prob"]) * c["msp_inr_per_qtl"] * c["open_market_price_ratio"]
        ) * p_mult
        rev_per_ha_base = c["yield_qtl_per_ha"] * eff_price
        cost_per_ha_base = c["yield_qtl_per_ha"] * c["cost_a2fl_inr_per_qtl"]
        residue_rev = c["residue_tonnes_per_ha"] * straw_price * 0.45  # 45% marketable share

        for m_key, m in irrs.items():
            if c_key not in m["eligible_crops"]:
                continue
            water_m3_ha = c["water_duty_m3_per_ha"] * m["water_multiplier"]
            yield_rev = rev_per_ha_base * m["yield_multiplier"]
            labor_days_ha = c["labor_days_per_ha"] * m["labor_multiplier"]
            ch4_t_ha = c["ch4_tco2e_per_ha"] * m["ch4_multiplier"]
            net_profit_ha = (yield_rev + residue_rev) - (cost_per_ha_base + m["annualized_cost_inr_per_ha"])
            wage_bill_ha = labor_days_ha * WAGE_BLENDED

            rows.append({
                "var": f"{c_key}__{m_key}",
                "crop": c_key,
                "crop_label": c["label"],
                "irr": m_key,
                "water_m3_ha": water_m3_ha,
                "profit_inr_ha": net_profit_ha,
                "wage_inr_ha": wage_bill_ha,
                "labor_days_ha": labor_days_ha,
                "ch4_t_ha": ch4_t_ha,
                "crop_max_mha": c["max_area_mha"] * cap_mult,
            })
    return pd.DataFrame(rows)

def solve_lp(df, water_cap_bcm, min_wage_cr=None):
    n = len(df)
    # Maximize profit in INR Crore (1 Mha = 1e6 ha; 1 Cr = 1e7 INR -> factor 0.1)
    c_obj = -(df["profit_inr_ha"].values * 0.1)

    A_ub = []
    b_ub = []

    # 1) Total arable land <= ARABLE_MHA
    A_ub.append(np.ones(n))
    b_ub.append(ARABLE_MHA)

    # 2) Water extraction <= water_cap_bcm (m3/ha * 1e6 ha / 1e9 = 1e-3 BCM per Mha)
    A_ub.append(df["water_m3_ha"].values * 1e-3)
    b_ub.append(water_cap_bcm)

    # 3) Per-crop absorption/procurement cap
    for c_key in df["crop"].unique():
        mask = (df["crop"] == c_key).astype(float).values
        cap = df.loc[df["crop"] == c_key, "crop_max_mha"].iloc[0]
        A_ub.append(mask)
        b_ub.append(cap)

    # 4) Optional BPL labor wage floor (INR Crore)
    if min_wage_cr is not None:
        A_ub.append(-(df["wage_inr_ha"].values * 0.1))
        b_ub.append(-min_wage_cr)

    # Minimum arable land used >= 98% (avoid artificial fallowing)
    A_ub.append(-np.ones(n))
    b_ub.append(-0.98 * ARABLE_MHA)

    res = linprog(c_obj, A_ub=np.array(A_ub), b_ub=np.array(b_ub), bounds=(0, None), method="highs")
    if not res.success:
        return None
    x = res.x
    profit_cr = float(np.sum(x * df["profit_inr_ha"].values * 0.1))
    water_bcm = float(np.sum(x * df["water_m3_ha"].values * 1e-3))
    wage_cr = float(np.sum(x * df["wage_inr_ha"].values * 0.1))
    ch4_mt = float(np.sum(x * df["ch4_t_ha"].values))
    return {"x": x, "profit_cr": profit_cr, "water_bcm": water_bcm, "wage_cr": wage_cr, "ch4_mt": ch4_mt}

# Baseline numbers (all flood, historical baseline acreage)
base_df = build_combos("baseline_domestic")
base_water_bcm = sum(crops[k]["baseline_area_mha"] * crops[k]["water_duty_m3_per_ha"] * 1e-3 for k in crops)
base_wage_cr = sum(crops[k]["baseline_area_mha"] * crops[k]["labor_days_per_ha"] * WAGE_BLENDED * 0.1 for k in crops)
base_ch4_mt = sum(crops[k]["baseline_area_mha"] * crops[k]["ch4_tco2e_per_ha"] for k in crops)

# 1. Pareto Frontier Across Trade Regimes
water_caps = np.linspace(18.60, 26.27, 12)
pareto_results = {}
for d_key in ["baseline_domestic", "india_eu_us_trade_plus_bioeconomy", "import_liberalization_stress_test"]:
    df_d = build_combos(d_key)
    pts = []
    for wc in water_caps:
        sol = solve_lp(df_d, float(wc), min_wage_cr=base_wage_cr * 0.98)
        if sol is not None:
            pts.append({
                "water_cap_bcm": round(float(wc), 2),
                "water_saved_bcm": round(float(BASE_EXTRACTION - sol["water_bcm"]), 2),
                "profit_cr": round(sol["profit_cr"], 1),
                "wage_cr": round(sol["wage_cr"], 1),
                "ch4_mtco2e": round(sol["ch4_mt"], 2),
            })
    pareto_results[d_key] = pts

# Representative policy scenario: Dec 2026 US/EU Trade + Bioeconomy at 20.5 BCM cap
trade_df = build_combos("india_eu_us_trade_plus_bioeconomy")
opt_sol = solve_lp(trade_df, 20.5, min_wage_cr=base_wage_cr * 0.98)
water_saved_bcm = BASE_EXTRACTION - opt_sol["water_bcm"]
kwh_saved_mwh = water_saved_bcm * 1e9 * KWH_PER_M3 / 1e3
pspcl_saved_cr = (kwh_saved_mwh * 1e3 * SHADOW_INR_KWH) / 1e7
co2_power_mt = (kwh_saved_mwh * 1e3 * GRID_KG_CO2_KWH) / 1e9
ch4_saved_mt = max(0.0, base_ch4_mt - opt_sol["ch4_mt"])
total_co2e_saved_mt = co2_power_mt + ch4_saved_mt
carbon_rev_cr = (total_co2e_saved_mt * 1e6 * CARBON_INR_TCO2) / 1e7

# Macro GSDP & BPL Poverty Leverage
base_profit_sol = solve_lp(base_df, BASE_EXTRACTION, min_wage_cr=None)
delta_profit_cr = opt_sol["profit_cr"] - base_profit_sol["profit_cr"]
delta_gsdp_cr = delta_profit_cr * GVA_MULT
delta_wage_cr = opt_sol["wage_cr"] - base_wage_cr
bpl_hh_equiv = max(0, int((delta_wage_cr * 1e7) / POVERTY_GAP_HH))

# Dynamic pumping-depth penalty (+5m and +10m water table drop)
kwh_per_m3_5m = (1000.0 * 9.81 * (HEAD_M + 5.0)) / (3.6e6 * PUMP_EFF)
kwh_per_m3_10m = (1000.0 * 9.81 * (HEAD_M + 10.0)) / (3.6e6 * PUMP_EFF)
extra_cost_5m_cr = (BASE_EXTRACTION * 1e9 * (kwh_per_m3_5m - KWH_PER_M3) * SHADOW_INR_KWH) / 1e7
extra_cost_10m_cr = (BASE_EXTRACTION * 1e9 * (kwh_per_m3_10m - KWH_PER_M3) * SHADOW_INR_KWH) / 1e7

# 2. 1,000-Run Monte Carlo Uncertainty
rng = np.random.default_rng(42)
mc_profits, mc_waters = [], []
base_x = opt_sol["x"]
for _ in range(1000):
    w_shock = rng.normal(1.0, 0.08, size=len(trade_df))
    p_shock = rng.normal(1.0, 0.07, size=len(trade_df))
    sim_w = float(np.sum(base_x * trade_df["water_m3_ha"].values * w_shock * 1e-3))
    sim_p = float(np.sum(base_x * trade_df["profit_inr_ha"].values * p_shock * 0.1))
    mc_waters.append(BASE_EXTRACTION - sim_w)
    mc_profits.append(sim_p)

mc_summary = {
    "water_saved_bcm_p05": round(float(np.percentile(mc_waters, 5)), 2),
    "water_saved_bcm_p50": round(float(np.percentile(mc_waters, 50)), 2),
    "water_saved_bcm_p95": round(float(np.percentile(mc_waters, 95)), 2),
    "profit_cr_p05": round(float(np.percentile(mc_profits, 5)), 1),
    "profit_cr_p50": round(float(np.percentile(mc_profits, 50)), 1),
    "profit_cr_p95": round(float(np.percentile(mc_profits, 95)), 1),
}

# Plot Figure 3: Pareto Trade-Off Frontier & Monte Carlo Uncertainty
fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), dpi=180)
ax1, ax2 = axes
labels_map = {
    "baseline_domestic": ("Baseline Domestic Mandi", "#4b5563", "-"),
    "india_eu_us_trade_plus_bioeconomy": ("Dec 2026 EU/US Trade + Bio-Economy", "#0b7285", "-"),
    "import_liberalization_stress_test": ("Import Liberalization Stress Test", "#c92a2a", "--"),
}
for k, pts in pareto_results.items():
    if not pts:
        continue
    lbl, col, ls = labels_map[k]
    ax1.plot([p["water_saved_bcm"] for p in pts], [p["profit_cr"] / 1000.0 for p in pts], marker="o", ms=3.5, lw=1.9, ls=ls, color=col, label=lbl)
ax1.set_xlabel("Annual Groundwater Saved vs. 26.27 BCM Baseline (BCM/yr)")
ax1.set_ylabel("Total Kharif Net Farm Return (₹ Thousand Crore)")
ax1.set_title("Pareto Frontier: Farm Income vs. Water Saved\n(Labor-Equity Floor Enforced)", fontsize=10.5, fontweight="bold")
ax1.grid(alpha=0.25)
ax1.legend(fontsize=8)

ax2.hist(mc_waters, bins=32, color="#2b8a3e", alpha=0.80, edgecolor="#1f2937", linewidth=0.4)
ax2.axvline(mc_summary["water_saved_bcm_p05"], color="#c92a2a", ls="--", lw=1.3, label=f"P05: {mc_summary['water_saved_bcm_p05']} BCM")
ax2.axvline(mc_summary["water_saved_bcm_p50"], color="#111827", ls="-", lw=1.5, label=f"Median: {mc_summary['water_saved_bcm_p50']} BCM")
ax2.axvline(mc_summary["water_saved_bcm_p95"], color="#0b7285", ls="--", lw=1.3, label=f"P95: {mc_summary['water_saved_bcm_p95']} BCM")
ax2.set_xlabel("Simulated Groundwater Saved (BCM/yr)")
ax2.set_ylabel("Frequency (1,000 Runs)")
ax2.set_title("Monte Carlo Uncertainty: Water Savings\n(±8% Water Duty, ±7% Price Shocks)", fontsize=10.5, fontweight="bold")
ax2.grid(alpha=0.25)
ax2.legend(fontsize=8)

plt.tight_layout()
plt.savefig("figures/fig3_crop_trade_pareto.png", bbox_inches="tight")
plt.close()

# 3. All-India State Agro-Climatic Crop Allocator
india = pd.read_csv("data/India_States_AgroClimate_2015_2025.csv").dropna()
india["aridity_index"] = india["annual_rain_mm"] / (india["annual_et_mm"] + 1e-6)

def recommend_crop(row):
    rain = row["annual_rain_mm"]
    gs = row["grace_shift_cm"]
    kt = row["kharif_temp_c"]
    if gs <= -15.0 and kt >= 22.0:
        return "Water-Saving Transition (Short Paddy / Maize / Pulses)"
    elif rain >= 1200.0 and gs > -10.0 and kt >= 24.0:
        return "Eastern Paddy Relocation Hub (High-Recharge)"
    elif rain < 950.0 and kt >= 24.0:
        return "Drought-Resilient (Millets / Pulses / Oilseeds)"
    elif kt < 22.0:
        return "Hill Horticulture / Temperate Crops"
    else:
        return "Diversified Commercial (Cotton / Soybean / Drip)"

india["recommended_strategy"] = india.apply(recommend_crop, axis=1)
india_sorted = india.sort_values("grace_shift_cm", ascending=True).head(18)
exclude_uts = ["Delhi", "Chandigarh", "Daman and Diu", "Dadra and Nagar Haveli", "Lakshadweep", "Puducherry", "Andaman and Nicobar"]
india_major = india[~india["state"].isin(exclude_uts)].sort_values("grace_shift_cm", ascending=True)
plot_df = pd.concat([india_major.head(10), india_major.tail(8)]).drop_duplicates(subset=["state"]).sort_values("grace_shift_cm", ascending=True)

fig, ax = plt.subplots(figsize=(11.5, 6.8), dpi=180)
color_map = {
    "Water-Saving Transition (Short Paddy / Maize / Pulses)": "#c92a2a",
    "Eastern Paddy Relocation Hub (High-Recharge)": "#2b8a3e",
    "Drought-Resilient (Millets / Pulses / Oilseeds)": "#e67700",
    "Hill Horticulture / Temperate Crops": "#0b7285",
    "Diversified Commercial (Cotton / Soybean / Drip)": "#5c7cfa",
}
cols = [color_map[s] for s in plot_df["recommended_strategy"]]
ax.barh(plot_df["state"], plot_df["grace_shift_cm"], color=cols, alpha=0.88)

ax.set_xlim(plot_df["grace_shift_cm"].min() - 12, plot_df["grace_shift_cm"].max() + 34)
for idx, (_, r) in enumerate(plot_df.iterrows()):
    short_lbl = r["recommended_strategy"].split("(")[0].strip()
    if r["grace_shift_cm"] < -25:
        ax.text(r["grace_shift_cm"] + 1.2, idx, short_lbl, va="center", ha="left", fontsize=7.8, color="white", fontweight="bold")
    elif r["grace_shift_cm"] < 0:
        ax.text(0.8, idx, short_lbl, va="center", ha="left", fontsize=7.6, color="#111827")
    else:
        ax.text(r["grace_shift_cm"] + 0.8, idx, short_lbl, va="center", ha="left", fontsize=7.6, color="#111827")

ax.axvline(0, color="#374151", lw=1.0)
ax.set_xlabel("GRACE LWE Shift (2021–2025 vs. 2010–2014, cm)", fontsize=10)
ax.set_title("All-India Agro-Climatic Crop Relocation Matrix\n(Red = Over-Exploited Transition | Green = Eastern Paddy Relocation | Blue = Hill/Temperate)", fontsize=11, fontweight="bold")
ax.grid(axis="x", alpha=0.25)
plt.tight_layout()
plt.savefig("figures/fig5_india_crop_allocation.png", bbox_inches="tight")
plt.close()

# Export unified model_summary.json
unified = {
    "hydrology_phase2": HYDRO,
    "punjab_opt_trade_20_5bcm": {
        "water_saved_bcm": round(water_saved_bcm, 2),
        "deficit_closed_pct": round((water_saved_bcm / meta["annual_deficit_bcm"]) * 100.0, 1),
        "pspcl_power_saved_cr": round(pspcl_saved_cr, 1),
        "co2e_saved_mt": round(total_co2e_saved_mt, 2),
        "carbon_credit_rev_cr": round(carbon_rev_cr, 1),
        "delta_farm_profit_cr": round(delta_profit_cr, 1),
        "delta_state_gsdp_cr": round(delta_gsdp_cr, 1),
        "delta_rural_wage_bill_cr": round(delta_wage_cr, 1),
        "bpl_hh_equivalent_lifted": bpl_hh_equiv,
    },
    "pumping_depth_penalty": {
        "extra_subsidy_at_plus5m_cr": round(extra_cost_5m_cr, 1),
        "extra_subsidy_at_plus10m_cr": round(extra_cost_10m_cr, 1),
    },
    "monte_carlo_1000": mc_summary,
    "pareto_frontiers": pareto_results,
    "india_state_recommendations": india[["state", "annual_rain_mm", "kharif_temp_c", "grace_shift_cm", "recommended_strategy"]].round(2).to_dict(orient="records"),
}

with open("analysis/outputs/model_summary.json", "w", encoding="utf-8") as f:
    json.dump(unified, f, indent=2)

print("=== PHASE 3 COMPLETE ===")
print(f"Optimal Scenario (20.5 BCM Cap + EU/US Trade)")
print(f"  Water Saved         : {water_saved_bcm:.2f} BCM/yr ({(water_saved_bcm/meta['annual_deficit_bcm'])*100:.1f}% of deficit)")
print(f"  PSPCL Power Saved   : Rs {pspcl_saved_cr:.1f} Crore/yr")
print(f"  CO2e Saved          : {total_co2e_saved_mt:.2f} Mt/yr (Carbon value: Rs {carbon_rev_cr:.1f} Cr)")
print(f"  Agri-GVA / GSDP Lift: Rs {delta_gsdp_cr:.1f} Crore/yr (1.55x multiplier)")
print(f"  Rural Wage Delta    : Rs {delta_wage_cr:.1f} Crore/yr (~{bpl_hh_equiv:,} BPL HH equiv.)")
print(f"  Monte Carlo 90% CI  : [{mc_summary['water_saved_bcm_p05']}, {mc_summary['water_saved_bcm_p95']}] BCM/yr")
print(f"  Pumping Head Penalty: +5m = +Rs {extra_cost_5m_cr:.1f} Cr/yr | +10m = +Rs {extra_cost_10m_cr:.1f} Cr/yr")
print("Saved: figures/fig3_crop_trade_pareto.png, figures/fig5_india_crop_allocation.png, analysis/outputs/model_summary.json")
