import json
import pandas as pd, plotly.graph_objects as go, streamlit as st
from tariffopt.backtest import simulate, total
from tariffopt.config import *
from tariffopt.db import connect
from tariffopt.household import House
from tariffopt.live import charge_plan, live_prices, windows

st.set_page_config("Dynamic tariff optimizer", "⚡", layout="wide")
TEAL, MINT, INK, GREY = "#0C6E62", "#15B8A2", "#0E1311", "#B7C2BC"
DE = st.sidebar.radio("Language / Sprache", ["English", "Deutsch"], horizontal=True) == "Deutsch"
t = lambda en, de: de if DE else en
eur = lambda x: (("−" if x < 0 else "") + f"€{abs(x):,.0f}") if not DE else f"{x:,.0f} €".replace(",", ".")

st.title(t("Dynamic electricity tariff optimizer", "Optimierer für dynamische Stromtarife"))
st.caption(t("Real German day-ahead prices, Dec 2025 – Nov 2026. Berlin grid fees.",
             "Echte deutsche Day-Ahead-Preise, Dez. 2025 – Nov. 2026. Berliner Netzentgelte."))
sb = st.sidebar
base = sb.slider(t("Household use (kWh/yr)", "Haushaltsstrom (kWh/Jahr)"), 1500, 6000, 3500, 250)
km = sb.slider(t("Electric car (km/yr)", "E-Auto (km/Jahr)"), 0, 30000, 12000, 1000)
heat = sb.slider(t("Heat pump: heat demand (kWh/yr)", "Wärmepumpe: Wärmebedarf (kWh/Jahr)"), 0, 20000, 12000, 1000)
batt = sb.slider(t("Home battery (kWh)", "Heimspeicher (kWh)"), 0, 15, 10)
fixed = sb.number_input(t("Your fixed price (ct/kWh, gross)", "Ihr Festpreis (ct/kWh, brutto)"), 20.0, 60.0, FIXED_PRICE, .5)
margin = sb.number_input(t("Dynamic supplier fee (ct/kWh, net)", "Anbieteraufschlag (ct/kWh, netto)"), 0.0, 6.0, MARGIN, .1)
m3 = sb.checkbox(t("Time-variable grid fee (§14a Module 3)", "Zeitvariables Netzentgelt (§14a Modul 3)"), True,
                 disabled=not (km or heat or batt)) and bool(km or heat or batt)


@st.cache_data(show_spinner=False)
def run(base, km, heat, batt, m3, strat, margin):
    a, s = simulate(House(base_kwh=base, ev_km=km, heat_kwh=heat, batt_kwh=batt), m3, strat, margin)
    return total(a), a, s[["grid", "price"] + [c for c in ("ev", "hp", "c", "d") if c in s]]


tab1, tab2, tab3, tab4 = st.tabs([t("Savings", "Ersparnis"), t("What to run when", "Was wann läuft"),
                                  t("The market", "Der Markt"), t("Can I trust it?", "Wie verlässlich?")])
with tab1:
    with st.spinner(t("Replaying 365 days…", "365 Tage werden durchgerechnet…")):
        u, au, su = run(base, km, heat, batt, False, "unmanaged", margin)
        s, as_, ss = run(base, km, heat, batt, False, "model", margin)
        z, az, sz = run(base, km, heat, batt, True, "model", margin) if m3 else (s, as_, ss)
    f = au["kwh"] * fixed / 100; u2, s2, z2 = (x + EXTRA_METER for x in (u, s, z))
    c = st.columns(3)
    c[0].metric(t("Total saving per year", "Ersparnis pro Jahr gesamt"), eur(f - z2))
    c[1].metric(t("…from shifting", "…durch Steuerung") + (" + Module 3" if m3 and not DE else " + Modul 3" if m3 else ""), eur(u - z))
    c[2].metric(t("…from switching tariff alone", "…nur durch Tarifwechsel"), eur(f - u2))
    lab = [t("Fixed tariff", "Festpreis"), t("Dynamic, no shifting", "Dynamisch, ohne Steuerung"),
           t("Dynamic + shifting", "Dynamisch + Steuerung")] + ([t("+ Module 3", "+ Modul 3")] if m3 else [])
    val = [f, u2, s2] + ([z2] if m3 else [])
    st.plotly_chart(go.Figure(go.Bar(x=val, y=lab, orientation="h", text=[eur(v) for v in val],
        marker_color=[GREY, GREY, MINT, TEAL][:len(val)])).update_layout(height=280, margin=dict(l=0, r=0, t=10, b=0),
        yaxis_autorange="reversed", xaxis_title=t("€ per year", "€ pro Jahr")), width="stretch")
    st.info(t(f"A dynamic tariff pays off if your fixed price is above **{z2/au['kwh']*100:.1f} ct/kWh** with smart control, "
              f"or above **{u2/au['kwh']*100:.1f} ct/kWh** without it.",
              f"Ein dynamischer Tarif lohnt sich ab einem Festpreis von **{z2/au['kwh']*100:.1f} ct/kWh** mit Steuerung, "
              f"ohne Steuerung erst ab **{u2/au['kwh']*100:.1f} ct/kWh**."))
    if batt:
        st.caption(t(f"Battery wear is counted as a cost ({az['wear_eur']:.0f} €/yr). Buying the devices is not included.",
                     f"Batterieverschleiß ist eingerechnet ({az['wear_eur']:.0f} €/Jahr). Anschaffungskosten nicht."))
    day = st.date_input(t("Look at one day", "Einen Tag ansehen"), pd.Timestamp("2026-08-12"),
                        min_value=pd.Timestamp(BT_START), max_value=pd.Timestamp("2026-11-30"))
    d = sz[sz.index.date == day]; du = su[su.index.date == day]
    fig = go.Figure()
    fig.add_scatter(x=d.index, y=du.grid.to_numpy() * 4, name=t("without control", "ohne Steuerung"), line=dict(color=GREY, shape="hv"))
    fig.add_scatter(x=d.index, y=d.grid * 4, name=t("optimized", "optimiert"), line=dict(color=TEAL, shape="hv"), fill="tozeroy")
    fig.update_layout(height=260, yaxis_title="kW", margin=dict(l=0, r=0, t=10, b=0)); st.plotly_chart(fig, width="stretch")
    fig = go.Figure(go.Scatter(x=d.index, y=d.price, line=dict(color=INK, shape="hv")))
    fig.update_layout(height=180, yaxis_title="ct/kWh", margin=dict(l=0, r=0, t=10, b=0)); st.plotly_chart(fig, width="stretch")

with tab2:
    try:
        lp = st.cache_data(ttl=900)(live_prices)(m3, margin)
        st.write(t(f"Live prices, published until {lp.index[-1]:%d.%m. %H:%M}.", f"Aktuelle Preise, veröffentlicht bis {lp.index[-1]:%d.%m. %H:%M}."))
        c = st.columns(3)
        need = c[0].slider(t("Energy to charge (kWh)", "Lademenge (kWh)"), 2, 60, 20)
        kw = c[1].select_slider(t("Charging power (kW)", "Ladeleistung (kW)"), [2.3, 3.7, 7.4, 11, 22], 11)
        hrs = c[2].slider(t("Ready in (hours)", "Fertig in (Stunden)"), 2, 34, 14)
        w, miss = charge_plan(lp, lp.index[0], lp.index[0] + pd.Timedelta(hours=hrs), need, kw)
        for a, b, k, p in windows(w):
            st.success(t(f"Charge {a:%a %H:%M}–{b:%H:%M}: {k:.1f} kWh at {p:.1f} ct/kWh", f"Laden {a:%d.%m. %H:%M}–{b:%H:%M}: {k:.1f} kWh zu {p:.1f} ct/kWh"))
        if miss: st.warning(t(f"{miss:.1f} kWh do not fit in this window.", f"{miss:.1f} kWh passen nicht in das Zeitfenster."))
        now_cost, _ = charge_plan(w.assign(price=range(len(w))), w.index[0], w.index[-1] + pd.Timedelta(minutes=15), need, kw)
        st.metric(t("Saved against charging right now", "Ersparnis gegenüber sofort laden"),
                  f"{((now_cost.kwh * w.price).sum() - (w.kwh * w.price).sum()) / 100:.2f} €")
        st.plotly_chart(go.Figure(go.Bar(x=w.index, y=w.price, marker_color=[TEAL if k > 0 else GREY for k in w.kwh])).update_layout(
            height=280, yaxis_title="ct/kWh", margin=dict(l=0, r=0, t=10, b=0)), width="stretch")
    except Exception as e:
        st.warning(t("Live prices are not available right now.", "Aktuelle Preise sind gerade nicht verfügbar.")); st.caption(type(e).__name__)

with tab3:
    c = connect()
    m = c.execute("select * from monthly where month >= date '2024-01-01' and month < date '2026-12-01' order by month").df()
    h = c.execute("""select hour(local_ts) as h, avg(ct_kwh) as ct from prices
                     where local_ts >= timestamp '2025-12-01' and local_ts < timestamp '2026-12-01' group by 1 order by 1""").df(); c.close()
    st.plotly_chart(go.Figure([go.Scatter(x=m.month, y=m.mean_ct, name=t("average price", "Durchschnittspreis"), line_color=INK),
        go.Scatter(x=m.month, y=m.median_spread_ct, name=t("typical daily gap, dearest minus cheapest", "typische Tagesspanne"), line_color=MINT)]).update_layout(
        height=320, yaxis_title="ct/kWh", title=t("Wholesale price by month", "Börsenpreis pro Monat")), width="stretch")
    st.plotly_chart(go.Figure(go.Bar(x=h.h, y=h.ct, marker_color=TEAL)).update_layout(height=280, yaxis_title="ct/kWh",
        title=t("Average wholesale price by hour of day (12 months)", "Mittlerer Börsenpreis je Stunde (12 Monate)")), width="stretch")

with tab4:
    fc = json.loads((RESULTS / "forecast.json").read_text())
    st.write(t("Forecast error on days the model had never seen (ct/kWh, lower is better):",
               "Prognosefehler an ungesehenen Tagen (ct/kWh, niedriger ist besser):"))
    st.dataframe(pd.DataFrame(fc).T[["mae_model", "mae_yesterday", "mae_last_week"]].round(2).set_axis(
        [t("model", "Modell"), t("copy last known day", "letzter bekannter Tag"), t("copy last week", "Vorwoche")], axis=1))
    st.write(t("""- Plans only use prices published at 14:00 each day. A test scrambles later prices and checks that decisions don't change.
- Heat demand and driving times are assumed to be known in advance. Real life is messier, so treat the result as optimistic.
- One year of prices, Berlin grid fees, no solar. Autumn 2026 prices were unusually high.""",
"""- Geplant wird nur mit Preisen, die täglich um 14:00 Uhr bekannt sind. Ein Test verändert spätere Preise und prüft, dass die Entscheidungen gleich bleiben.
- Wärmebedarf und Fahrzeiten gelten als bekannt. In der Praxis ist das Ergebnis eher niedriger.
- Ein Preisjahr, Berliner Netzentgelte, ohne PV. Die Preise im Herbst 2026 waren ungewöhnlich hoch."""))
st.caption("Prices: Bundesnetzagentur | SMARD.de via Energy-Charts (CC BY 4.0) · Weather: Open-Meteo.com (CC BY 4.0) · Load profile: BDEW H25")
