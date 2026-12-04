# Dynamic electricity tariff optimizer

How much does a German household save on a dynamic electricity tariff, and how much of that comes from *moving* the load rather than from switching contract?

**[Interactive case study](https://abeer-khan.vercel.app/projects/dynamic-tariff-optimizer)** · Python, SQL, linear programming, forecasting

## In plain words

- **What a dynamic tariff is:** on a normal contract a unit of electricity (kWh) costs the same all day. On a dynamic tariff the price changes every 15 minutes with the market: cheap when it is sunny (around midday) or windy, expensive in the evening. Tomorrow's prices are published every afternoon, so a home can plan ahead.
- **Why it can save money:** an electric car, a heat pump and a home battery don't need power at one exact moment. Software can run them in the cheap hours instead.
- **What I built:** a program that plans, every afternoon, when the car charges, the heat pump runs and the battery fills, using the prices published for the next day. I replayed a full year of real German prices to see what an example home in Berlin would have paid.
- **What I found:** smart timing saved this home €701 a year. Just switching to a dynamic tariff *without* changing when power is used made it €318 more expensive than a 32 ct fixed contract.

![Cost per year and average day](docs/result.png)

## Problem

Dynamic tariffs pass the hourly exchange price on to the customer. Savings calculators often blend two different effects: a cheaper contract, and using power at cheaper times. Only the second depends on smart control of a car, heat pump or battery. This project separates them by replaying a full year of real prices.

## Results

Example home: 3,500 kWh household use, electric car (12,000 km/yr), heat pump (12,000 kWh heat/yr), 10 kWh battery, Berlin grid fees, 1 Dec 2025 to 30 Nov 2026.

| Setup | Cost per year | Pays off if your fixed price is above* |
|---|---|---|
| Dynamic tariff, nothing shifted | €3,437 | 35.3 ct/kWh |
| + smart control | €2,959 | 30.4 ct/kWh |
| + time-variable grid fee (§14a Module 3) | €2,736 | 28.1 ct/kWh |

<sub>*Including €25/yr extra smart-meter cost and battery wear; base fees assumed equal. Device purchase costs are not included.</sub>

*§14a Module 3* is a German rule since 2025: if the grid operator may slow a car charger or heat pump in rare emergencies, the home gets a cheaper grid fee at night and pays a higher one in the evening.

- **Shifting is worth €478 a year, and Module 3 adds another €223.** Neither figure depends on which fixed tariff you compare with.
- **Switching without shifting can lose money.** Against an example fixed price of 32 ct/kWh, this home pays €318 *more* per year. Prices in autumn 2026 were unusually high, which weighs on the result.
- **The car is the biggest single lever:** €249 a year on its own, against €105 for the heat pump and €116 for the battery after wear.
- **Module 3 needs control.** An uncontrolled evening-charging car gets €131 a year *more* expensive with it.
- **The plan reaches 97% of the saving possible with perfect foresight.** Forecasting adds about €31 a year over using published prices only; most of the value is already in the day-ahead prices.

Full table: [`results/scenarios.csv`](results/scenarios.csv).

## Stack

| Part | Tools |
|---|---|
| Data | Python, requests, pandas |
| Storage and data checks | SQL on DuckDB ([`sql/`](sql)) |
| Optimization | Linear programming, SciPy HiGHS |
| Forecast | scikit-learn gradient boosting |
| App | Streamlit, Plotly (English and German) |
| Tests | pytest |

```
Energy-Charts prices ─┐
Open-Meteo forecasts ─┼─> DuckDB (SQL) ─> price forecast ─┐
BDEW load profile ────┘         └─> tariff + household ───┴─> LP, re-planned daily ─> year backtest ─> app
```

## How I checked the output

| Check | Outcome |
|---|---|
| No look-ahead: prices not yet published are scrambled, earlier decisions must stay identical | pass |
| Forecast inputs unchanged when later prices are altered | pass |
| Optimizer against a problem with a known answer (cheapest slots first for a single charge) | equal |
| Consumer price against a hand calculation; grid-fee windows at every boundary | equal |
| Physics: battery energy balance, no simultaneous charge/discharge, no export, heat always delivered, car ready | pass |
| Load profile sums to the requested 3,500 kWh (3,498.7) | pass |
| SQL data checks: duplicates, gaps, clock-change days (92/100 intervals), price limits, missing values | 0 problems |
| Every scenario: perfect foresight ≤ forecast plan ≤ no control | pass |

Forecast error on 8,760 hours the model had not seen, retrained monthly on the past only (mean absolute error, ct/kWh):

| Day | Model | Copy last known day | Copy last week |
|---|---|---|---|
| D+2 | **2.29** | 3.25 | 4.37 |
| D+3 | **2.62** | 4.16 | 4.37 |

Weather inputs are forecasts *as issued* at least three days before delivery, not measured weather.

## Method in short

- Every day at 14:00 the model sees the published prices through the end of the next day, adds a forecast for two more days, and solves one linear program. The first 24 hours are carried out, then it plans again.
- Price = (exchange price + supplier fee + levies + grid fee) × 1.19. Sources are in [`tariffopt/config.py`](tariffopt/config.py).
- Car: must hold 40% at every departure, normally charges to 80%, only while at home. Heat pump: efficiency depends on outdoor temperature, small heat buffer. Battery: 90% round trip, 8 ct wear per kWh, no export.

## Limitations

- One year of prices and Berlin grid fees. Other regions differ.
- Driving times and heat demand are assumed known in advance, so real savings would be lower.
- No solar, no EV feed-in, no intraday trading.
- Supplier fee (1.8 ct net), battery wear and the 32 ct fixed price are assumptions. The app lets you change the supplier fee and fixed price.
- The heat pump and car are models, not measured households.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py               # data and results are included; the load profile is fetched once from BDEW
```

Rebuild from scratch: `python -m tariffopt.ingest`, `python -m tariffopt.forecast`, `python -m tariffopt.scenarios`, `python -m pytest`.

## Data and credits

Prices: Bundesnetzagentur | SMARD.de via [Energy-Charts](https://energy-charts.info) (CC BY 4.0). Weather: [Open-Meteo](https://open-meteo.com) (CC BY 4.0). Load profile: [BDEW H25](https://www.bdew.de/energie/standardlastprofile-strom/), downloaded at run time. Levies: [BDEW-Strompreisanalyse 10/2026](https://www.bdew.de/media/documents/BDEW_Strompreisanalyse_102026_1.pdf). Grid fees: [Stromnetz Berlin 2026](https://www.stromnetz.berlin/files/globalassets/dokumente/entgelte/zugang/entgelte-01-01-2026/nne-b-2026_20260522.pdf).

Built by Muhammad Abeer Khan.
