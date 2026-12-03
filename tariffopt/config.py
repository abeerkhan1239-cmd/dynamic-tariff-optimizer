"""Every number that is not measured data lives here, with its source."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA, RAW, RESULTS = ROOT / "data", ROOT / "data" / "raw", ROOT / "results"
DB = DATA / "energy.duckdb"
TZ = "Europe/Berlin"
BT_START, BT_END = "2025-12-01", "2026-12-01"  # local midnight, end exclusive

VAT = 1.19
# ct/kWh net. BDEW-Strompreisanalyse 10/2026, p. 10
STROMSTEUER, KWKG, OFFSHORE, SPECIAL_GRID = 2.050, 0.446, 0.941, 1.559
CONCESSION = 2.39  # KAV s.2(2): statutory maximum for cities above 500k inhabitants (Berlin)
LEVIES = STROMSTEUER + KWKG + OFFSHORE + SPECIAL_GRID + CONCESSION
# Stromnetz Berlin, NNE-B 2026 (22.05.2026), ct/kWh net
GRID_STD, GRID_HIGH, GRID_LOW = 7.46, 13.94, 2.61
M3_HIGH = (17.25, 20.25)   # 17:15-20:15
M3_LOW = (22.25, 6.5)      # 22:15-06:30

# ASSUMPTIONS (not quotes from any supplier)
MARGIN = 1.8          # ct/kWh net supplier procurement/handling fee
EXTRA_METER = 25.0    # EUR/yr gross extra for a smart meter vs. a basic digital meter
FIXED_PRICE = 32.0    # ct/kWh gross example; base fees assumed equal in both contracts

# (lat, lon) points averaged into one national weather signal
POINTS = [(53.6, 8.5), (54.1, 12.1), (52.5, 13.4), (52.3, 9.7), (51.2, 6.8), (50.1, 8.7), (48.4, 11.8), (48.8, 9.2)]
SLP_URL = ("https://www.bdew.de/media/documents/Kopie_von_Repr%C3%A4sentative_Profile_BDEW_"
           "H25_G25_L25_P25_S25_Ver%C3%B6ffentlichung.xlsx")
