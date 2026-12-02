"""Detector adapter for failure-drill (deliberate-failure validation).

Signature shared by all four tools: ``detector(batch, baseline, state, **params) -> bool`` (True = alert).
"""
from __future__ import annotations

import pandas as pd

from .compute import shift_check


def detect_kpi_shift(batch: pd.DataFrame, baseline: pd.DataFrame, state: dict, numerator: str = "scrap_units",
                     denominator: str = "units_produced", group_by: str = "plant", z: float = 4.0) -> bool:
    """Alert when a site's ratio KPI shifts away from its own history (for example, a changed scrap-counting rule)."""
    hist = state.setdefault("history", {})
    if not hist:  # seed history from the baseline period, one value per site per day
        for (site, _), g in baseline.groupby([group_by, baseline["timestamp"].dt.date]):
            hist.setdefault(site, []).append(g[numerator].sum() / g[denominator].sum())
    alert = False
    for site, g in batch.groupby(group_by):
        value = g[numerator].sum() / g[denominator].sum()
        if shift_check(pd.Series(hist.get(site, [])), value, z=z, subject=str(site)).status == "fail":
            alert = True
        else:
            hist.setdefault(site, []).append(value)  # only clean values extend the reference history
    return alert
