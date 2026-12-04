"""Draws the charts in docs/ from the data and results/. Run: python docs/make_chart.py

docs/result.png            README summary (cost per year + average day)
docs/charts/*.png          one chart per file, used on the portfolio case study
"""
import json
import sys
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, pandas as pd

R = Path(__file__).resolve().parents[1]
OUT = R / "docs/charts"; OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(R))
from tariffopt.tariff import consumer_price

TEAL, TEAL2, GREY, INK, MUTED = "#0C6E62", "#15B8A2", "#B7C2BC", "#0E1311", "#5C645F"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.titlesize": 13})

s = json.loads((R / "results/summary.json").read_text()); m = s["extra_meter_eur"]
fc = json.loads((R / "results/forecast.json").read_text())
sc = pd.read_csv(R / "results/scenarios.csv")
d = pd.read_parquet(R / "results/schedule_full_house.parquet")
h = d.groupby(d.index.hour)[["grid", "grid_unmanaged", "price"]].mean()

# Average consumer price by hour, standard grid fee, Dec 2025 - Nov 2026
p = pd.read_parquet(R / "data/prices.parquet").set_index("ts")
p = p[(p.index >= "2025-11-30 23:00") & (p.index < "2026-11-30 23:00")]
loc = p.index.tz_convert("Europe/Berlin")
hourly = pd.Series(consumer_price(p.eur_mwh.values / 10, loc), index=loc).groupby(loc.hour).mean()

COST_LABELS = ["Fixed contract, 32 ct", "Dynamic, same habits", "Dynamic + smart control", "+ cheaper night grid fee (§14a)"]
COST = [s["fixed_eur"], s["dynamic_unshifted"] + m, s["shifted"] + m, s["shifted_m3"] + m]


def title(ax, t, sub=None):
    ax.set_title(t, loc="left", weight="bold", pad=22 if sub else 8)
    if sub: ax.text(0, 1.02, sub, transform=ax.transAxes, fontsize=9.5, color=MUTED)


def save(f, name):
    f.tight_layout(); f.savefig(OUT / name, dpi=200); plt.close(f)


def cost_bars(ax):
    ax.barh(COST_LABELS, COST, color=[GREY, GREY, TEAL2, TEAL]); ax.invert_yaxis(); ax.set_xlim(0, 4000)
    for i, x in enumerate(COST): ax.text(x + 40, i, f"€{x:,.0f}", va="center")
    ax.set_xlabel("€ per year (car + heat pump + battery home)")


def day_chart(ax):
    ax.bar(h.index, h.grid * 4, color=TEAL2, label="with smart control")
    ax.plot(h.index, h.grid_unmanaged * 4, "--", color=MUTED, label="without control"); ax.set_ylabel("power drawn from the grid (kW)")
    c = ax.twinx(); c.plot(h.index, h.price, color=INK, lw=2, label="price (right axis)"); c.set_ylabel("ct/kWh"); c.set_ylim(0, 55)
    c.spines["right"].set_visible(True); ax.set_xlabel("hour of day"); ax.set_ylim(0, 7)
    l = [x.get_legend_handles_labels() for x in (ax, c)]
    ax.legend(l[0][0] + l[1][0], l[0][1] + l[1][1], frameon=False, fontsize=9, loc="upper left")


# 1. README summary
f, (a, b) = plt.subplots(1, 2, figsize=(13, 4.3), gridspec_kw=dict(width_ratios=[1, 1.25]))
cost_bars(a); a.set_title("Cost per year", loc="left", weight="bold")
day_chart(b); b.set_title("Average day: load moves away from expensive hours", loc="left", weight="bold")
f.tight_layout(); f.savefig(R / "docs/result.png", dpi=130); plt.close(f)

# 2. Average price per hour vs fixed price
f, ax = plt.subplots(figsize=(9, 4.2))
ax.bar(hourly.index, hourly.values, color=[TEAL2 if v < 32 else (INK if v > 38 else GREY) for v in hourly.values])
ax.axhline(32, color=TEAL, ls="--", lw=1.5); ax.text(12.5, 32.6, "fixed contract 32 ct", ha="center", color=TEAL, fontsize=9.5)
ax.set_ylim(20, 44); ax.set_xticks(range(0, 24, 3), [f"{x}:00" for x in range(0, 24, 3)]); ax.set_ylabel("ct/kWh")
title(ax, "Average price per hour on a dynamic tariff", "Berlin, Dec 2025 to Nov 2026, all fees and taxes included. Green: below the fixed price.")
save(f, "price_by_hour.png")

# 3. Cost per year
f, ax = plt.subplots(figsize=(9, 3.8)); cost_bars(ax)
title(ax, "What the example home pays per year", "Electric car 12,000 km, heat pump, 10 kWh battery. Real prices, Dec 2025 to Nov 2026.")
save(f, "cost_per_year.png")

# 4. Average day
f, ax = plt.subplots(figsize=(9, 4.4)); day_chart(ax)
title(ax, "Average day: smart control moves use out of the evening", "Bars: power drawn with smart control. Dashed: without. Line: price with the night grid fee.")
save(f, "average_day.png")


# 5. Saving per device (each on its own, standard grid fee)
def saving(ev, heat, batt):
    x = sc[(sc.ev_km == ev) & (sc.heat_kwh == heat) & (sc.batt_kwh == batt) & (~sc.module3)].set_index("strategy").total_eur
    return x["unmanaged"] - x["model"]


dev = {"Electric car (12,000 km)": saving(12000, 0, 0), "Home battery (10 kWh)": saving(0, 0, 10), "Heat pump": saving(0, 12000, 0)}
f, ax = plt.subplots(figsize=(9, 3.2))
ax.barh(list(dev), list(dev.values()), color=[TEAL, TEAL2, TEAL2]); ax.invert_yaxis(); ax.set_xlim(0, 300)
for i, x in enumerate(dev.values()): ax.text(x + 4, i, f"€{x:,.0f}", va="center")
ax.set_xlabel("€ saved per year by smart control")
title(ax, "Which device saves the most?", "Each device on its own in a 3,500 kWh home, battery after wear.")
save(f, "saving_by_device.png")

# 6. Forecast error
f, ax = plt.subplots(figsize=(9, 3.8)); w = 0.26
names = [("mae_model", "My forecast model", TEAL), ("mae_yesterday", "Copy last known day", GREY), ("mae_last_week", "Copy last week", "#D9E0DC")]
for i, (k, lab, c) in enumerate(names):
    v = [fc[dd][k] for dd in ("D+2", "D+3")]
    ax.bar([j + (i - 1) * w for j in range(2)], v, w, color=c, label=lab)
    for j, x in enumerate(v): ax.text(j + (i - 1) * w, x + 0.08, f"{x:.2f}", ha="center", fontsize=9.5)
ax.set_xticks([0, 1], ["2 days ahead", "3 days ahead"]); ax.set_ylabel("average error (ct/kWh)"); ax.set_ylim(0, 5.2)
ax.legend(frameon=False, fontsize=9.5, loc="upper left", ncol=3)
title(ax, "Price forecast error on 8,760 unseen hours", "Lower is better. Model retrained monthly on past data only.")
save(f, "forecast_error.png")
print("charts written to", OUT)
