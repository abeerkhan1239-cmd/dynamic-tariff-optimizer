"""Replays one year, re-planning every day at 14:00 with only the prices published by then."""
import numpy as np, pandas as pd
from functools import lru_cache
from .config import *
from .db import connect
from .household import House, build
from .ingest import slp
from .optimize import solve, unmanaged
from .tariff import consumer_price


@lru_cache(1)
def inputs():
    c = connect()
    p = c.execute("select ts, ct_kwh from prices order by ts").df().set_index("ts").ct_kwh
    t = c.execute("select ts, temp_c from berlin_temp order by ts").df().set_index("ts").temp_c; c.close()
    p.index = pd.to_datetime(p.index, utc=True); t.index = pd.to_datetime(t.index, utc=True)
    idx = pd.date_range(BT_START, BT_END, freq="15min", tz=TZ, inclusive="left").tz_convert("UTC")
    f = pd.read_parquet(DATA / "forecast.parquet") if (DATA / "forecast.parquet").exists() else None
    return idx, p, t.loc[idx[0]:idx[-1]].dropna(), slp(), f


def slice_dem(dem, a, b):
    return {k: (v[a:b] if isinstance(v, np.ndarray) else v) for k, v in dem.items()}


def predicted_spot(idx, p, f, mode):
    """Per lead day: hourly forecast plus the average quarter-hour shape of the previous 14 days."""
    loc = idx.tz_convert(TZ)
    hour = idx.floor("h")
    dev = p - p.groupby(p.index.floor("h")).transform("mean")
    key = (dev.index.tz_convert(TZ).hour * 4 + dev.index.tz_convert(TZ).minute // 15)
    tab = dev.groupby([dev.index.tz_convert(TZ).date, key]).mean().unstack()
    shape = tab.rolling(14, min_periods=3).mean().shift(4).reindex(loc.date)   # only days already published
    qh = (loc.hour * 4 + loc.minute // 15).to_numpy()
    s = np.nan_to_num(shape.to_numpy()[np.arange(len(idx)), qh])
    col = {"model": "pred", "naive": "lag_week"}[mode]
    return {lead: f[f.lead == lead].set_index("ts")[col].reindex(hour).to_numpy() + s for lead in (2, 3)}


def simulate(h: House, module3=False, strategy="day_ahead", margin=MARGIN):
    """strategy: unmanaged | day_ahead | naive | model | perfect. Returns (cost dict, schedule frame)."""
    idx, p, temp, prof, f = inputs()
    loc = idx.tz_convert(TZ); n = len(idx)
    spot = p.reindex(idx).to_numpy(); price = consumer_price(spot, loc, module3, margin)
    dem = build(h, idx, prof, temp)
    st0 = dict(ev=h.ev_cap * .6, buf=h.buffer_kwh / 2, bat=0.)
    if strategy == "unmanaged":
        r = unmanaged(h, dem, price, st0)
    elif strategy == "perfect":
        r = _perfect(h, dem, price, st0)
    else:
        pred = predicted_spot(idx, p, f, strategy) if strategy in ("model", "naive") else None
        days = np.array([d.toordinal() for d in loc.date]); hr = loc.hour.to_numpy()
        starts = [0] + [int(i) for i in np.flatnonzero((hr == 14) & (loc.minute == 0))] + [n]
        parts, st = [], dict(st0)
        for a, b in zip(starts[:-1], starts[1:]):
            # at the very first midnight only that day is published; from 14:00 also the next day
            D = days[a] - (1 if a == 0 else 0)
            known = days[a:] <= D + 1
            end = a + (known.sum() if pred is None else (days[a:] <= D + 3).sum())
            ph = price[a:end].copy()
            if pred is not None:
                dd = days[a:end] - D
                for lead in (2, 3):
                    m = dd == lead
                    fc = pred[lead][a:end][m]
                    ph[m] = consumer_price(fc, loc[a:end][m], module3, margin)
            # value of leaving energy in the car: typical cheap-hour price of the past 14 published days
            past = price[max(0, a - 14 * 96):a + known.sum()]
            tv = float(np.quantile(past, .2))
            o = solve(h, slice_dem(dem, a, end), ph, st, term_ev=tv if h.ev_km else None)
            k = b - a; parts.append({x: v[:k] for x, v in o.items()})
            if h.ev_km: st["ev"] = float(o["sev"][k - 1])
            if h.heat_kwh: st["buf"] = float(np.clip(o["sbuf"][k - 1], 0, h.buffer_kwh))
            if h.batt_kwh: st["bat"] = float(np.clip(o["sbat"][k - 1], 0, h.batt_kwh))
        r = {x: np.concatenate([q[x] for q in parts]) for x in parts[0]}
    return account(h, dem, price, spot, r, st0), pd.DataFrame({**r, "price": price, "spot": spot}, index=loc)


def _perfect(h, dem, price, st):
    """Upper bound: the whole year known in advance, in overlapping 14-day windows (7 days kept)."""
    n, parts, a, st = len(price), [], 0, dict(st)
    while a < n:
        end, b = min(n, a + 14 * 96), min(n, a + 7 * 96)
        o = solve(h, slice_dem(dem, a, end), price[a:end], st,
                  term_ev=float(np.quantile(price[a:end], .2)) if h.ev_km else None)
        k = b - a; parts.append({x: v[:k] for x, v in o.items()})
        if h.ev_km: st["ev"] = float(o["sev"][k - 1])
        if h.heat_kwh: st["buf"] = float(np.clip(o["sbuf"][k - 1], 0, h.buffer_kwh))
        if h.batt_kwh: st["bat"] = float(np.clip(o["sbat"][k - 1], 0, h.batt_kwh))
        a = b
    return {x: np.concatenate([q[x] for q in parts]) for x in parts[0]}


def account(h, dem, price, spot, r, st0):
    """EUR per year. Differences in energy left in storage at the end are priced at the yearly mean."""
    grid = r["grid"]; mean = price.mean()
    left = 0.
    if h.ev_km: left += r["sev"][-1] - st0["ev"]
    if h.heat_kwh: left += ((r["sbuf"][-1] - st0["buf"]) if "sbuf" in r else 0) / dem["cop"][-1]
    if h.batt_kwh and "sbat" in r: left += r["sbat"][-1] * h.batt_eff
    wear = float(r["d"].sum() * h.wear_ct / 100) if "d" in r else 0.
    return dict(energy_eur=float((grid * price).sum() / 100 - left * mean / 100), wear_eur=wear,
                kwh=float(grid.sum() - left), avg_ct=float((grid * price).sum() / grid.sum()),
                ev_kwh=float(r["ev"].sum()) if "ev" in r else 0., hp_kwh=float(r["hp"].sum()) if "hp" in r else 0.,
                bat_kwh=float(r["d"].sum()) if "d" in r else 0.)


def total(a):
    return a["energy_eur"] + a["wear_eur"]
