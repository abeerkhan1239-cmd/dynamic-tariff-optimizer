"""Turns a household description into 15-minute demands."""
from dataclasses import dataclass
import numpy as np, pandas as pd
from .config import *

HOLIDAYS = pd.to_datetime([  # Berlin public holidays inside the data window
    "2025-12-25", "2025-12-26", "2026-01-01", "2026-03-08", "2026-04-03", "2026-04-06", "2026-05-01",
    "2026-05-14", "2026-05-25", "2026-10-03", "2026-12-25", "2026-12-26"]).date


@dataclass(frozen=True)
class House:
    base_kwh: float = 3500
    ev_km: float = 0            # 0 = no car
    heat_kwh: float = 0         # thermal demand per year incl. hot water, 0 = no heat pump
    batt_kwh: float = 0
    ev_kwh_km: float = 0.20     # at the wall
    ev_cap: float = 60; ev_kw: float = 11; ev_lo: float = .4; ev_hi: float = .8
    buffer_kwh: float = 8; buffer_loss_h: float = .01
    batt_kw: float = 5; batt_eff: float = .95; wear_ct: float = 8.0   # ct per kWh discharged
    main_kw: float = 24


def dyn(doy):  # BDEW dynamisation function for H-type profiles
    return np.round(-3.92e-10 * doy**4 + 3.2e-7 * doy**3 - 7.02e-5 * doy**2 + 2.1e-3 * doy + 1.24, 4)


def base_profile(idx, slp, annual):
    loc = idx.tz_convert(TZ); d = loc.date
    hol = np.isin(d, HOLIDAYS)
    xmas = ((loc.month == 12) & np.isin(loc.day, (24, 31)))        # BDEW: treated as Saturday
    wd = loc.weekday.to_numpy()
    typ = np.where(hol | (wd == 6), "FT", np.where((wd == 5) | xmas, "SA", "WT"))
    key = pd.MultiIndex.from_arrays([loc.month, typ, loc.hour * 4 + loc.minute // 15])
    v = slp.set_index(["month", "daytype", "qh"]).kwh.reindex(key).to_numpy()
    return v * dyn(loc.dayofyear.to_numpy().astype(float)) / 1e6 * annual


def build(h: House, idx, slp, temp, ref_days=365):
    loc = idx.tz_convert(TZ); n = len(idx); hr = (loc.hour + loc.minute / 60).to_numpy()
    out = dict(base=base_profile(idx, slp, h.base_kwh))
    if h.ev_km:
        we = loc.weekday.to_numpy() >= 5
        home = np.where(we, (hr < 11) | (hr >= 16), (hr < 7.5) | (hr >= 17.5))
        dep = np.where(we, hr == 11, hr == 7.5)
        out.update(home=home, trip=dep * (h.ev_km * h.ev_kwh_km / 365), dep=dep)
    if h.heat_kwh:
        T = temp.reindex(idx, method="ffill").to_numpy(float)
        hdd = np.clip(15 - T, 0, None); dhw = min(2500, .3 * h.heat_kwh)
        # normalise on the full temperature year that was passed in
        full = np.clip(15 - temp.to_numpy(float), 0, None).sum() * (ref_days / (len(temp) / 24)) * 4
        out["heat"] = (h.heat_kwh - dhw) * hdd / full + dhw / (ref_days * 96)
        out["cop"] = np.clip(2.5 + .065 * (T + 7), 1.8, 4.8)
        out["qmax"] = max(.25 * 1.2 * h.heat_kwh / 2000, 1.15 * out["heat"].max())
    return out
