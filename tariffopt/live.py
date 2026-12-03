"""Plan for the next published prices: what should run when?"""
import pandas as pd
from .config import *
from .ingest import fetch_prices
from .tariff import consumer_price


def live_prices(module3=False, margin=MARGIN):
    now = pd.Timestamp.now(tz=TZ).floor("15min")
    d = fetch_prices(str(now.date()), str((now + pd.Timedelta(days=2)).date()))
    d["local"] = d.ts.dt.tz_convert(TZ); d = d[d.local >= now].set_index("local")
    d["spot"] = d.eur_mwh / 10
    d["price"] = consumer_price(d.spot, d.index, module3, margin)
    return d[["spot", "price"]]


def charge_plan(prices, start, end, kwh, kw):
    """Cheapest quarter-hours for one charge. Optimal, because a single charge has no other limit."""
    w = prices[(prices.index >= start) & (prices.index < end)].copy()
    order = w.price.sort_values(kind="stable").index; left = kwh; w["kwh"] = 0.0
    for t in order:
        x = min(kw * .25, left); w.loc[t, "kwh"] = x; left -= x
        if left <= 1e-9: break
    return w, max(0, left)


def windows(w):
    on = w[w.kwh > 1e-9]; out = []
    for t, r in on.iterrows():
        if out and out[-1][1] == t: out[-1][1] = t + pd.Timedelta(minutes=15); out[-1][2] += r.kwh; out[-1][3] += r.kwh * r.price
        else: out.append([t, t + pd.Timedelta(minutes=15), r.kwh, r.kwh * r.price])
    return [(a, b, k, c / k) for a, b, k, c in out]
