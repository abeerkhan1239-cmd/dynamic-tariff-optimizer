"""Runs every household combination and writes results/. python -m tariffopt.scenarios"""
import itertools, json
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from .backtest import *

EV, HEAT, BATT = (0, 8000, 12000, 20000), (0, 8000, 12000, 18000), (0, 5, 10)
STRATS = ("unmanaged", "day_ahead", "naive", "model", "perfect")


def one(a):
    ev, heat, batt, m3 = a
    h = House(ev_km=ev, heat_kwh=heat, batt_kwh=batt); out = []
    for s in STRATS:
        # the two "reference" strategies only need the full house, the rest run everywhere
        if s in ("naive",) and not (ev in (0, 12000) and heat in (0, 12000) and batt in (0, 10)): continue
        r, _ = simulate(h, m3, s)
        out.append(dict(ev_km=ev, heat_kwh=heat, batt_kwh=batt, module3=m3, strategy=s, total_eur=total(r), **r))
    return out


def main():
    jobs = [j for j in itertools.product(EV, HEAT, BATT, (False, True)) if any(j[:3])] + [(0, 0, 0, False)]
    with ProcessPoolExecutor() as ex:
        rows = [r for x in ex.map(one, jobs) for r in x]
    df = pd.DataFrame(rows); RESULTS.mkdir(exist_ok=True)
    df.round(3).to_csv(RESULTS / "scenarios.csv", index=False)
    h = House(ev_km=12000, heat_kwh=12000, batt_kwh=10)
    _, sched = simulate(h, True, "model"); _, un = simulate(h, False, "unmanaged")
    sched["grid_unmanaged"] = un.grid
    sched.round(4).to_parquet(RESULTS / "schedule_full_house.parquet")
    k = df[(df.ev_km == 12000) & (df.heat_kwh == 12000) & (df.batt_kwh == 10)].set_index(["module3", "strategy"]).total_eur
    kwh = df[(df.ev_km == 12000) & (df.heat_kwh == 12000) & (df.batt_kwh == 10) & (df.strategy == "unmanaged")].kwh.iloc[0]
    g = lambda m, s: float(k[(m, s)])
    s = dict(kwh_year=float(kwh), fixed_eur=float(kwh * FIXED_PRICE / 100), extra_meter_eur=EXTRA_METER,
             dynamic_unshifted=g(False, "unmanaged"), shifted=g(False, "model"), shifted_m3=g(True, "model"),
             day_ahead_only_m3=g(True, "day_ahead"), perfect_m3=g(True, "perfect"),
             switching_saving=float(kwh * FIXED_PRICE / 100 - g(False, "unmanaged") - EXTRA_METER),
             shifting_saving=g(False, "unmanaged") - g(False, "model"), module3_saving=g(False, "model") - g(True, "model"),
             forecast_gain_m3=g(True, "day_ahead") - g(True, "model"),
             share_of_perfect_m3=(g(False, "unmanaged") - g(True, "model")) / (g(False, "unmanaged") - g(True, "perfect")),
             breakeven_fixed_ct=dict(unshifted=(g(False, "unmanaged") + EXTRA_METER) / kwh * 100,
                                     shifted=(g(False, "model") + EXTRA_METER) / kwh * 100,
                                     shifted_m3=(g(True, "model") + EXTRA_METER) / kwh * 100))
    (RESULTS / "summary.json").write_text(json.dumps(s, indent=1)); print(json.dumps(s, indent=1))


if __name__ == "__main__":
    main()
