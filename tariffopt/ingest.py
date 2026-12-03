"""Download prices, weather and load profile. Run: python -m tariffopt.ingest"""
import time
import pandas as pd, requests
from .config import *

UA = {"User-Agent": "tariff-optimizer/1.0 (research)"}


def get(url, params=None, tries=4):
    for k in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=90)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if k == tries - 1:
                raise
            time.sleep(3 * (k + 1))


def fetch_prices(start, end):
    """DE-LU day-ahead price in EUR/MWh, indexed by UTC start of the delivery interval."""
    j = get("https://api.energy-charts.info/price", {"bzn": "DE-LU", "start": start, "end": end}).json()
    s = pd.DataFrame({"ts": pd.to_datetime(j["unix_seconds"], unit="s", utc=True), "eur_mwh": j["price"]})
    return s.dropna().drop_duplicates("ts")


def fetch_weather_forecasts(start, end):
    """Forecasts as issued 3 and 4 days before delivery, so a backtest never sees later information."""
    out = []
    var = ["temperature_2m", "wind_speed_100m", "shortwave_radiation"]
    cols = [f"{v}_previous_day{d}" for v in var for d in (3, 4)]
    for lat, lon in POINTS:
        j = get("https://previous-runs-api.open-meteo.com/v1/forecast", dict(
            latitude=lat, longitude=lon, start_date=start, end_date=end, hourly=",".join(cols),
            models="icon_seamless", timezone="UTC")).json()["hourly"]
        d = pd.DataFrame(j); d["ts"] = pd.to_datetime(d.pop("time"), utc=True); out.append(d)
        time.sleep(.5)
    w = pd.concat(out)
    for d in (3, 4):  # turbine output rises roughly with the cube of wind speed, then saturates
        w[f"wind{d}"] = (w[f"wind_speed_100m_previous_day{d}"].clip(upper=45) ** 3)
    g = w.groupby("ts").mean().reset_index()
    return g.rename(columns={f"{a}_previous_day{d}": f"{b}{d}" for a, b in
                    (("temperature_2m", "temp"), ("shortwave_radiation", "solar"), ("wind_speed_100m", "windms")) for d in (3, 4)})


def fetch_berlin_temp(start, end):
    j = get("https://archive-api.open-meteo.com/v1/archive", dict(latitude=52.52, longitude=13.41,
            start_date=start, end_date=end, hourly="temperature_2m", timezone="UTC")).json()["hourly"]
    return pd.DataFrame({"ts": pd.to_datetime(j["time"], utc=True), "temp_c": j["temperature_2m"]})


def slp():
    f = RAW / "bdew_slp_2025.xlsx"
    if not f.exists():
        RAW.mkdir(parents=True, exist_ok=True); f.write_bytes(get(SLP_URL).content)
    x = pd.read_excel(f, sheet_name="H25", header=None)
    months = pd.to_datetime(x.iloc[2, 2:38]).dt.month
    rows = [dict(month=int(months[c]), daytype=x.iat[3, c], qh=q, kwh=float(x.iat[4 + q, c]))
            for c in range(2, 38) for q in range(96)]
    return pd.DataFrame(rows)


def main():
    DATA.mkdir(exist_ok=True)
    yrs = [("2023-12-01", "2024-11-30"), ("2024-12-01", "2025-11-30"), ("2025-12-01", "2026-12-02")]
    p = pd.concat([fetch_prices(*y) for y in yrs]).drop_duplicates("ts")
    p.to_parquet(DATA / "prices.parquet", index=False)
    fetch_weather_forecasts("2024-02-01", "2026-12-02").to_parquet(DATA / "weather_forecasts.parquet", index=False)
    fetch_berlin_temp("2025-11-25", "2026-12-01").to_parquet(DATA / "berlin_temp.parquet", index=False)
    from .db import build
    build()


if __name__ == "__main__":
    main()
