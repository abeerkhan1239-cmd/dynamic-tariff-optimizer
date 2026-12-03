"""Linear program: cheapest way to run car, heat pump and battery within their physical limits."""
import numpy as np, scipy.sparse as sp
from scipy.optimize import linprog

Q = .25  # hours per step


def solve(h, dem, price, state, term_ev=None, final=None):
    """price ct/kWh; state = dict(ev, buf, bat) in kWh. Returns dict of per-step arrays (kWh).
    term_ev: ct/kWh value of energy left in the car; final: required end state instead."""
    n = len(price); names = []
    if h.ev_km: names += ["ev", "sev"]
    if h.heat_kwh: names += ["q", "sbuf"]
    if h.batt_kwh: names += ["c", "d", "sbat"]
    if not names:
        return {"grid": dem["base"].copy()}
    pos = {k: i * n for i, k in enumerate(names)}; N = len(names) * n
    cost = np.zeros(N); lo = np.zeros(N); hi = np.zeros(N)
    I = sp.identity(n, format="csr"); L = sp.diags([np.ones(n - 1)], [-1], shape=(n, n), format="csr")
    Z = None; eq, beq = [], []
    sl = lambda k: slice(pos[k], pos[k] + n)
    def row(parts): return sp.hstack([parts.get(k, sp.csr_matrix((n, n))) for k in names], format="csr")
    e0 = np.zeros(n); e0[0] = 1
    grid = {}
    if h.ev_km:
        cost[sl("ev")] = price; hi[sl("ev")] = dem["home"] * h.ev_kw * Q
        lo[sl("sev")] = 0; hi[sl("sev")] = h.ev_cap * h.ev_hi
        # after driving off, the car must still have (minimum at departure - trip)
        l = np.zeros(n); l[dem["dep"]] = h.ev_cap * h.ev_lo - dem["trip"][dem["dep"]]; lo[sl("sev")] = l
        eq.append(row({"sev": I - L, "ev": -I})); beq.append(e0 * state["ev"] - dem["trip"])
        grid["ev"] = I
        if term_ev is not None: cost[pos["sev"] + n - 1] -= term_ev
        if final is not None: lo[pos["sev"] + n - 1] = final["ev"]
    if h.heat_kwh:
        keep = 1 - h.buffer_loss_h * Q; inv = 1 / dem["cop"]
        cost[sl("q")] = price * inv; hi[sl("q")] = dem["qmax"]; hi[sl("sbuf")] = h.buffer_kwh
        eq.append(row({"sbuf": I - keep * L, "q": -I})); beq.append(e0 * keep * state["buf"] - dem["heat"])
        grid["q"] = sp.diags(inv)
    if h.batt_kwh:
        cost[sl("c")] = price; cost[sl("d")] = -price + h.wear_ct
        hi[sl("c")] = hi[sl("d")] = h.batt_kw * Q; hi[sl("sbat")] = h.batt_kwh
        eq.append(row({"sbat": I - L, "c": -h.batt_eff * I, "d": I / h.batt_eff})); beq.append(e0 * state["bat"])
        grid["c"], grid["d"] = I, -I
    G = row(grid); b = dem["base"]
    A_ub = sp.vstack([G, -G], format="csr"); b_ub = np.r_[h.main_kw * Q - b, b]  # 0 <= grid <= fuse
    r = linprog(cost, A_ub=A_ub, b_ub=b_ub, A_eq=sp.vstack(eq, format="csr"), b_eq=np.concatenate(beq),
                bounds=np.c_[lo, np.maximum(hi, lo)], method="highs")
    if r.status != 0:
        raise RuntimeError(r.message)
    out = {k: r.x[sl(k)] for k in names}
    out["grid"] = b + G @ r.x
    if "q" in out: out["hp"] = out["q"] / dem["cop"]
    return out


def unmanaged(h, dem, price, state):
    """No smart control: car charges on arrival, heat pump follows demand, battery is not used."""
    n = len(price); g = dem["base"].copy(); out = {}
    if h.ev_km:
        ev = np.zeros(n); s = state["ev"]; S = np.zeros(n)
        for t in range(n):
            s -= dem["trip"][t]
            if dem["home"][t]:
                ev[t] = min(h.ev_kw * Q, max(0, h.ev_cap * h.ev_hi - s)); s += ev[t]
            S[t] = s
        out.update(ev=ev, sev=S); g = g + ev
    if h.heat_kwh:
        out["hp"] = dem["heat"] / dem["cop"]; g = g + out["hp"]
    out["grid"] = g
    return out
