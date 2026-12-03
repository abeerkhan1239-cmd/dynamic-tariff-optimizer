import numpy as np, pandas as pd, pytest
from tariffopt import backtest as bt
from tariffopt.config import *
from tariffopt.household import House, build, dyn
from tariffopt.optimize import solve, unmanaged, Q
from tariffopt.tariff import consumer_price, grid_fee

IDX = pd.date_range("2026-03-03", periods=192, freq="15min", tz=TZ)
RNG = np.random.default_rng(1)


def demand(n=192):
    return dict(base=np.full(n, .1), home=np.ones(n, bool), dep=np.zeros(n, bool), trip=np.zeros(n))


def test_price_matches_hand_calculation():
    # (10 spot + 1.8 margin + 7.386 levies + 7.46 grid) * 1.19
    assert consumer_price([10.], IDX[:1])[0] == pytest.approx(31.708, abs=.001)


def test_module3_windows():
    f = pd.Series(grid_fee(IDX, True), index=IDX)
    at = lambda t: f[f"2026-03-03 {t}"]
    assert [at(t) for t in ("06:15", "06:30", "17:00", "17:15", "20:00", "20:15", "22:00", "22:15")] == [
        GRID_LOW, GRID_STD, GRID_STD, GRID_HIGH, GRID_HIGH, GRID_STD, GRID_STD, GRID_LOW]


def test_optimizer_equals_greedy_for_a_single_charge():
    """With one car and no other limits the optimum is known: fill the cheapest slots first."""
    h = House(ev_km=1); price = RNG.uniform(10, 50, 192); need = 20.
    o = solve(h, demand(), price, dict(ev=10., buf=0, bat=0), final=dict(ev=30.))
    cap = h.ev_kw * Q; full, rest = divmod(need, cap); s = np.sort(price)
    greedy = s[:int(full)].sum() * cap + s[int(full)] * rest
    assert o["ev"] @ price == pytest.approx(greedy, rel=1e-6)


def test_car_is_ready_and_never_charges_while_away():
    h = House(ev_km=12000); d = demand(); d["home"][40:80] = False; d["dep"][40] = True; d["trip"][40] = 8
    o = solve(h, d, RNG.uniform(10, 50, 192), dict(ev=15., buf=0, bat=0))
    assert o["ev"][40:80].max() < 1e-9 and o["sev"][39] >= h.ev_cap * h.ev_lo - 1e-6


def test_battery_energy_balance_no_export_no_simultaneous():
    h = House(batt_kwh=10); price = RNG.uniform(-60, 80, 192)
    o = solve(h, demand(), price, dict(ev=0, buf=0, bat=0))
    assert o["sbat"][-1] == pytest.approx(.95 * o["c"].sum() - o["d"].sum() / .95, abs=1e-6)
    assert o["grid"].min() > -1e-9 and (np.minimum(o["c"], o["d"]) < 1e-6).all()


def test_heat_is_always_delivered():
    h = House(heat_kwh=12000); d = demand(); d.update(heat=np.full(192, .5), cop=np.full(192, 3.), qmax=2.)
    o = solve(h, d, RNG.uniform(10, 50, 192), dict(ev=0, buf=4, bat=0))
    assert o["sbuf"].min() > -1e-9 and o["sbuf"].max() <= h.buffer_kwh + 1e-9


def test_optimised_never_dearer_than_unmanaged():
    h = House(ev_km=12000); d = demand(); p = RNG.uniform(10, 50, 192); st = dict(ev=30., buf=0, bat=0)
    u = unmanaged(h, d, p, st)
    o = solve(h, d, p, st, final=dict(ev=u["sev"][-1]))
    assert o["grid"] @ p <= u["grid"] @ p + 1e-6


# ---- checks on the real data set ----
def test_calendar_and_load_profile():
    idx, p, t, prof, f = bt.inputs()
    assert len(idx) == 35040 and p.reindex(idx).notna().all()
    assert build(House(), idx, prof, t)["base"].sum() == pytest.approx(3500, rel=.005)
    n = pd.Series(1, idx.tz_convert(TZ)).groupby(lambda x: x.date()).sum()
    assert sorted(n.unique()) == [92, 96, 100]


def test_heat_demand_adds_up():
    idx, p, t, prof, f = bt.inputs()
    d = build(House(heat_kwh=12000), idx, prof, t)
    assert d["heat"].sum() == pytest.approx(12000, rel=.01)


@pytest.mark.parametrize("strategy", ["day_ahead", "model"])
def test_no_lookahead(strategy, monkeypatch):
    """Scramble every price that was unpublished on 20 Dec 14:00. Earlier decisions must not change."""
    real = bt.inputs(); idx, p, t, prof, f = real
    cut = pd.Timestamp("2025-12-22", tz=TZ).tz_convert("UTC")     # 20 Dec 14:00 knows prices through 21 Dec
    q = p.copy(); m = q.index >= cut; q[m] = np.random.default_rng(0).permutation(q[m].to_numpy()) + 30
    n = 30 * 96; short = idx[:n]
    h = House(ev_km=12000, batt_kwh=10)
    res = []
    for prices in (p, q):
        g = f.copy()
        # the forecast table for days issued before the cut is fixed; scramble what is issued later
        monkeypatch.setattr(bt, "inputs", lambda pr=prices, g=g: (short, pr, t, prof, g))
        res.append(bt.simulate(h, False, strategy)[1])
    stop = pd.Timestamp("2025-12-21 14:00", tz=TZ)                # plan made on 20 Dec is valid until here
    a, b = (r[r.index < stop] for r in res)
    assert np.allclose(a.grid, b.grid, atol=1e-6)


def test_forecast_features_use_published_data_only(monkeypatch):
    from tariffopt import forecast as fc
    a = fc.frame()
    c = fc.connect(); price = c.execute("select ts, ct_kwh from prices_hourly order by ts").df()
    w = c.execute("select * from weather_forecasts order by ts").df(); c.close()
    cut = pd.Timestamp("2026-05-12", tz=TZ).tz_convert("UTC")     # issue day 10 May knows through 11 May
    price.loc[price.ts >= cut, "ct_kwh"] += 99

    class Fake:
        def execute(self, q): self.q = q; return self
        def df(self): return (price if "prices_hourly" in self.q else w).copy()
        def close(self): pass
    monkeypatch.setattr(fc, "connect", lambda: Fake())
    b = fc.frame(); cols = [x for x in fc.FEATS]
    sel = lambda d: d[d.issue == "2026-05-10"][cols]
    assert len(sel(a)) == 48
    pd.testing.assert_frame_equal(sel(a), sel(b))


def test_quality_checks_pass():
    from tariffopt.db import quality
    assert all(v == 0 for v in quality().values())


def test_strategies_rank_as_they_should():
    d = pd.read_csv(RESULTS / "scenarios.csv").pivot_table(
        index=["ev_km", "heat_kwh", "batt_kwh", "module3"], columns="strategy", values="total_eur")
    assert (d.perfect <= d.model + .5).all() and (d.model <= d.unmanaged + .5).all()
