"""Draws docs/result.png from results/. python docs/make_chart.py"""
import json
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, pandas as pd
R = Path(__file__).resolve().parents[1]
s = json.loads((R / "results/summary.json").read_text()); m = s["extra_meter_eur"]
d = pd.read_parquet(R / "results/schedule_full_house.parquet"); h = d.groupby(d.index.hour)[["grid", "grid_unmanaged", "price"]].mean()
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False})
f, (a, b) = plt.subplots(1, 2, figsize=(13, 4.3), gridspec_kw=dict(width_ratios=[1, 1.25]))
lab = ["Fixed 32 ct", "Dynamic, nothing shifted", "Dynamic + smart control", "+ Module 3 grid fee"]
v = [s["fixed_eur"], s["dynamic_unshifted"] + m, s["shifted"] + m, s["shifted_m3"] + m]
a.barh(lab, v, color=["#B7C2BC", "#B7C2BC", "#15B8A2", "#0C6E62"]); a.invert_yaxis(); a.set_xlim(0, 4000)
for i, x in enumerate(v): a.text(x + 40, i, f"€{x:,.0f}", va="center")
a.set_title("Cost per year", loc="left", weight="bold"); a.set_xlabel("€ (car + heat pump + battery)")
b.bar(h.index, h.grid * 4, color="#15B8A2", label="with smart control")
b.plot(h.index, h.grid_unmanaged * 4, "--", color="#5C645F", label="without"); b.set_ylabel("kW from the grid")
c = b.twinx(); c.plot(h.index, h.price, color="#0E1311", lw=2, label="price (right axis)"); c.set_ylabel("ct/kWh"); c.set_ylim(0, 55); c.spines["right"].set_visible(True)
b.set_title("Average day: load moves away from expensive hours", loc="left", weight="bold"); b.set_xlabel("hour of day")
l = [x.get_legend_handles_labels() for x in (b, c)]; b.legend(l[0][0] + l[1][0], l[0][1] + l[1][1], frameon=False, fontsize=8, loc="upper left"); b.set_ylim(0, 7)
f.tight_layout(); f.savefig(R / "docs/result.png", dpi=130)
