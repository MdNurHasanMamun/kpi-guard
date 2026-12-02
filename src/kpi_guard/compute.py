"""Compute KPI values from data and test them against thresholds and their own history."""
from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

from .registry import Result

# A formula may contain column names, numbers, arithmetic operators, and parentheses only.
_SAFE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$|^\d+(\.\d+)?$|^[+\-*/()]$")
_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?|[+\-*/()]|\S")


def _validate_formula(formula: str, columns: list[str]) -> None:
    for tok in _TOKEN.findall(formula):
        if not _SAFE.match(tok):
            raise ValueError(f"formula contains a disallowed token: {tok!r}")
        if re.match(r"^[A-Za-z_]", tok) and tok not in columns:
            raise ValueError(f"formula refers to an unknown column: {tok!r}")


def compute_kpi(kpi: dict[str, Any], df: pd.DataFrame, group_by: str | list[str] | None = None) -> pd.Series:
    """Evaluate a KPI formula on a data frame.

    Ratio KPIs are computed as sums of numerator and denominator per group (not as a mean of row-level ratios),
    which is the usual source of disagreement between two dashboards showing "the same" KPI.
    """
    formula = str(kpi["formula"])
    _validate_formula(formula, list(df.columns))
    num, den = kpi.get("numerator"), kpi.get("denominator")
    if num and den and group_by is not None:
        g = df.groupby(group_by)[[num, den]].sum()
        return (g[num] / g[den].replace(0, np.nan)).rename(kpi["id"])
    if num and den:
        return pd.Series([df[num].sum() / df[den].sum() if df[den].sum() else np.nan], name=kpi["id"])
    values = df.eval(formula, engine="python")
    if group_by is not None:
        return values.groupby(df[group_by]).mean().rename(kpi["id"])
    return pd.Series([values.mean()], name=kpi["id"])


def threshold_check(kpi: dict[str, Any], value: float, subject: str | None = None) -> Result:
    """Compare a KPI value with its action threshold (direction set by ``higher_is_worse``, default True)."""
    kid = subject or str(kpi["id"])
    limit = kpi.get("action_threshold")
    if limit is None or value is None or (isinstance(value, float) and np.isnan(value)):
        return Result("KPI-05", kid, "warn", "no action threshold or no value", owner=str(kpi.get("owner", "")))
    worse = bool(kpi.get("higher_is_worse", True))
    breached = value > limit if worse else value < limit
    return Result("KPI-05", kid, "fail" if breached else "pass",
                  f"value {value:.4g} {'exceeds' if worse else 'is below'} action threshold {limit}" if breached
                  else f"value {value:.4g} within action threshold {limit}",
                  failure_action=str(kpi.get("failure_action", "Alert the KPI owner")), owner=str(kpi.get("owner", "")))


def shift_check(history: pd.Series, current: float, z: float = 4.0, min_history: int = 10,
                subject: str = "kpi") -> Result:
    """Flag a KPI value that departs sharply from its own recent history.

    Uses a robust z-score (median and median absolute deviation), so a single past outlier does not mask a shift.
    A sudden shift with no operational explanation is the typical sign that a definition changed somewhere upstream.
    """
    h = pd.Series(history).dropna().astype(float)
    if len(h) < min_history:
        return Result("KPI-06", subject, "warn", f"only {len(h)} historical points; need {min_history}")
    med = float(h.median())
    mad = float((h - med).abs().median()) * 1.4826 or float(h.std(ddof=0)) or 1e-12
    score = abs(current - med) / mad
    status = "fail" if score > z else "pass"
    return Result("KPI-06", subject, status, f"robust z = {score:.2f} (limit {z}); history median {med:.4g}",
                  failure_action="Check for an upstream definition or counting change before acting on the value")
