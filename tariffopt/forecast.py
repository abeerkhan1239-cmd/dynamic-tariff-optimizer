"""Price forecast for the days the exchange has not published yet.

At 14:00 on day D the prices of D+1 are known. The model predicts D+2 and D+3 per hour, using weather
forecasts that were issued on D-1 or earlier. Retrained at the start of every month on the past only.
"""
import json
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from .config import *
from .db import connect
from .household import HOLIDAYS

FEATS = ["lead", "hour", "dow", "hol", "doy", "temp", "wind", "windms", "solar", "lag_d1", "lag_week", "day1_mean",
         "wk_mean", "wk_std", "wind_rel", "solar_rel"]


def frame():
    c = connect()
    p = c.execute("select ts, ct_kwh from prices_hourly order by ts").df().set_index("ts").ct_kwh
    w = c.execute("select * from weather_forecasts order by ts").df().set_index("ts"); c.close()
    p.index = pd.to_datetime(p.index, utc=True); w.index = pd.to_datetime(w.index, utc=True)
    rows = []
    for lead in (2, 3):
        x = pd.DataFrame({"y": p}); loc = x.index.tz_convert(TZ)
        x["lead"], x["hour"], x["dow"], x["doy"] = lead, loc.hour, loc.weekday, loc.dayofyear
        x["hol"] = np.isin(loc.date, HOLIDAYS).astype(int)
        for k in ("temp", "wind", "windms", "solar"):
            x[k] = w[f"{k}{lead + 1}"].reindex(x.index)
        daily = p.groupby(p.index.tz_convert(TZ).date).mean(); daily.index = pd.to_datetime(daily.index)
        day = pd.DatetimeIndex(pd.to_datetime(loc.date))
        x["issue"] = day - pd.Timedelta(days=lead)
        x["lag_d1"] = p.shift(freq=f"{24 * (lead - 1)}h").reindex(x.index)   # same hour on D+1 (published)
        x["lag_week"] = p.shift(freq="168h").reindex(x.index)
        r7, s7 = daily.rolling(7).mean(), daily.rolling(7).std()
        d1 = day - pd.Timedelta(days=lead - 1)
        x["day1_mean"], x["wk_mean"], x["wk_std"] = (daily.reindex(d1).to_numpy(), r7.reindex(d1).to_numpy(),
                                                     s7.reindex(d1).to_numpy())
        for k in ("wind", "solar"):   # unusually windy / sunny compared with the past month of forecasts
            x[f"{k}_rel"] = x[k] - x[k].rolling(24 * 30).mean()
        rows.append(x)
    d = pd.concat(rows); d["day"] = pd.to_datetime(d.index.tz_convert(TZ).date)
    return d[d.index >= "2024-03-01"]


def run():
    d = frame(); preds = []
    for m in pd.date_range(pd.Timestamp(BT_START) - pd.DateOffset(months=1), BT_END, freq="MS"):
        # trainable only if already published before the first issue day of the month
        tr = d[(d.day < m) & d.lag_week.notna() & d.wk_std.notna()]
        te = d[(d.issue >= m) & (d.issue < m + pd.DateOffset(months=1))]
        if te.empty: continue
        g = HistGradientBoostingRegressor(loss="absolute_error", max_iter=400, learning_rate=.05,
                                          min_samples_leaf=40, l2_regularization=1, random_state=0)
        scale = lambda z: z.wk_mean.clip(lower=3)
        rel = lambda z: z[FEATS].assign(lag_d1=z.lag_d1 / scale(z), lag_week=z.lag_week / scale(z),
                                        day1_mean=z.day1_mean / scale(z), wk_std=z.wk_std / scale(z)).drop(columns="wk_mean")
        g.fit(rel(tr), tr.y / scale(tr))     # relative to the weekly level, so a price-level jump transfers
        preds.append(te.assign(pred=g.predict(rel(te)) * scale(te)))
    f = pd.concat(preds)
    f = f[(f.day >= BT_START) & (f.day < BT_END)]
    out = f.reset_index()[["ts", "lead", "y", "pred", "lag_week", "lag_d1"]]
    out.to_parquet(DATA / "forecast.parquet", index=False)
    res = {}
    for lead, g in out.groupby("lead"):
        e = lambda c: float((g[c] - g.y).abs().mean())
        # what scheduling needs: is the ordering of hours right?
        day = g.ts.dt.tz_convert(TZ).dt.date
        rk = lambda c: float(g.groupby(day).apply(lambda q: q[c].corr(q.y, method="spearman"), include_groups=False).mean())
        res[f"D+{lead}"] = dict(n=len(g), mae_model=e("pred"), mae_last_week=e("lag_week"), mae_yesterday=e("lag_d1"),
                                rank_model=rk("pred"), rank_last_week=rk("lag_week"), rank_yesterday=rk("lag_d1"))
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "forecast.json").write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1))


if __name__ == "__main__":
    run()
