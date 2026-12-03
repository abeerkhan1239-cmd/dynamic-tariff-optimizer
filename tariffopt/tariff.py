"""Consumer price in ct/kWh gross."""
import numpy as np, pandas as pd
from .config import *


def grid_fee(local_index, module3):
    if not module3:
        return np.full(len(local_index), GRID_STD)
    h = local_index.hour.to_numpy() + local_index.minute.to_numpy() / 60
    f = np.full(len(h), GRID_STD)
    f[(h >= M3_HIGH[0]) & (h < M3_HIGH[1])] = GRID_HIGH
    f[(h >= M3_LOW[0]) | (h < M3_LOW[1])] = GRID_LOW
    return f


def consumer_price(spot_ct, local_index, module3=False, margin=MARGIN):
    return (np.asarray(spot_ct) + margin + LEVIES + grid_fee(local_index, module3)) * VAT
