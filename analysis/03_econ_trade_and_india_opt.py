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
