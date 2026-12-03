"""Exports results for the portfolio page: python export_web.py <target dir>"""
import json, sys
from pathlib import Path
import pandas as pd
from tariffopt.config import *
from tariffopt.db import connect

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
d = pd.read_csv(RESULTS / "scenarios.csv")
sc = {}
for k, g in d.groupby(["ev_km", "heat_kwh", "batt_kwh"]):
    r = {}
    for m, q in g.groupby("module3"):
        q = q.set_index("strategy"); r["m3" if m else "std"] = {s: round(q.total_eur[s], 1) for s in ("unmanaged", "day_ahead", "model", "perfect")}
        r["kwh"] = round(q.kwh["unmanaged"], 1)
    sc["_".join(str(int(x)) for x in k)] = r
s = pd.read_parquet(RESULTS / "schedule_full_house.parquet"); h = s.index.hour
hr = s.groupby(h)[["grid", "grid_unmanaged", "price"]].mean(); hr[["grid", "grid_unmanaged"]] *= 4
c = connect()
mon = c.execute("select strftime(month,'%Y-%m') m, mean_ct, median_spread_ct s, neg_pct n from monthly where month>=date '2024-01-01' and month<date '2026-12-01' order by 1").df()
c.close()
json.dump(dict(scenarios=sc, hours=hr.round(2).to_dict("list"), months=mon.round(2).to_dict("list"), extra_meter=EXTRA_METER,
               summary=json.loads((RESULTS / "summary.json").read_text()), forecast=json.loads((RESULTS / "forecast.json").read_text())),
          open(out / "data.json", "w"), separators=(",", ":"))
