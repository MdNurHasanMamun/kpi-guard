"""KPI registry: load, validate, fingerprint, lock, and compare KPI definitions."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

# Fields every KPI definition must carry before it may appear on a dashboard.
REQUIRED_FIELDS = ("id", "name", "owner", "formula", "source", "unit", "version", "effective_date", "approved_by")
# Fields that define what the number means. A change to any of them is a definition change.
DEFINITION_FIELDS = ("formula", "numerator", "denominator", "source", "unit", "filters", "grain")

CONTROL = {
    "family": "KPI definitions",
    "nist_ai_rmf": "GOVERN (documented, owned definitions); MEASURE 2.4 (monitoring in production)",
}


@dataclass
class Result:
    """Outcome of one control check, in the common format used by all four tools."""
    control_id: str
    subject: str
    status: str  # "pass" | "warn" | "fail"
    detail: str
    family: str = CONTROL["family"]
    failure_action: str = ""
    owner: str = ""
    nist_ai_rmf: str = CONTROL["nist_ai_rmf"]
    checked_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_registry(path: str | Path) -> list[dict[str, Any]]:
    """Read a registry file of the form ``{"kpis": [ {...}, ... ]}``."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    kpis = data.get("kpis", [])
    if not isinstance(kpis, list):
        raise ValueError(f"{path}: 'kpis' must be a list")
    return kpis


def _normalise(value: Any) -> Any:
    if isinstance(value, str):
        return " ".join(value.split()).lower()
    if isinstance(value, dict):
        return {k: _normalise(v) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return [_normalise(v) for v in value]
    return value


def fingerprint(kpi: dict[str, Any]) -> str:
    """SHA-256 of the fields that define what a KPI means (whitespace and case are ignored)."""
    core = {f: _normalise(kpi.get(f)) for f in DEFINITION_FIELDS}
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def lock_registry(kpis: list[dict[str, Any]], approved_by: str | None = None) -> dict[str, Any]:
    """Record the fingerprint of each KPI's current, approved definition.

    The lock file is what later checks compare against. Re-locking is the act of approving a new version, so it
    should be done only after the KPI owner has signed off on the change.
    """
    entries = {}
    for k in kpis:
        entries[str(k["id"])] = {
            "version": k.get("version"),
            "fingerprint": fingerprint(k),
            "approved_by": approved_by or k.get("approved_by"),
            "approved_on": str(k.get("approved_on", "")),
        }
    return {"locked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kpis": entries}


def check_registry(kpis: list[dict[str, Any]], lock: dict[str, Any] | None = None) -> list[Result]:
    """Validate required fields and compare each definition with the locked, approved one."""
    results: list[Result] = []
    locked = (lock or {}).get("kpis", {})
    seen: set[str] = set()
    for k in kpis:
        kid = str(k.get("id", "<missing id>"))
        owner = str(k.get("owner", ""))
        if kid in seen:
            results.append(Result("KPI-00", kid, "fail", "duplicate KPI id in registry",
                                  failure_action="Remove the duplicate; one id, one definition", owner=owner))
        seen.add(kid)
        missing = [f for f in REQUIRED_FIELDS if k.get(f) in (None, "")]
        if missing:
            results.append(Result("KPI-01", kid, "fail", "missing required fields: " + ", ".join(missing),
                                  failure_action="Hide the KPI from dashboards until the definition is complete",
                                  owner=owner))
        else:
            results.append(Result("KPI-01", kid, "pass", "all required fields present", owner=owner))
        if lock is None:
            continue
        entry = locked.get(kid)
        fp = fingerprint(k)
        if entry is None:
            results.append(Result("KPI-02", kid, "fail", "KPI is not in the approved lock file (unregistered KPI)",
                                  failure_action="Obtain owner approval and re-lock before publishing", owner=owner))
        elif entry["fingerprint"] != fp:
            if k.get("version") == entry.get("version"):
                detail = (f"definition changed but version is still {k.get('version')}: unapproved change "
                          f"(locked {entry['fingerprint'][:12]}, now {fp[:12]})")
            else:
                detail = (f"definition changed to version {k.get('version')} (locked version {entry.get('version')}) "
                          "but the new version has not been approved and locked")
            results.append(Result("KPI-02", kid, "fail", detail,
                                  failure_action="Freeze the dashboard tile at the last approved value; notify the owner",
                                  owner=owner))
        else:
            results.append(Result("KPI-02", kid, "pass", f"matches approved version {entry.get('version')}", owner=owner))
    for kid in set(locked) - seen:
        results.append(Result("KPI-03", kid, "warn", "approved KPI is missing from the registry (deleted?)",
                              failure_action="Confirm the KPI was retired on purpose"))
    return results


def compare_sites(registries: dict[str, list[dict[str, Any]]]) -> list[Result]:
    """Flag KPIs that share an id across sites but are defined differently.

    ``registries`` maps a site name (for example ``"plant_a"``) to that site's list of KPI definitions.
    """
    by_id: dict[str, dict[str, str]] = {}
    for site, kpis in registries.items():
        for k in kpis:
            by_id.setdefault(str(k["id"]), {})[site] = fingerprint(k)
    results = []
    for kid, sites in sorted(by_id.items()):
        if len(sites) < 2:
            continue
        if len(set(sites.values())) > 1:
            groups: dict[str, list[str]] = {}
            for site, fp in sites.items():
                groups.setdefault(fp[:12], []).append(site)
            detail = "same KPI id, different definitions: " + "; ".join(
                f"{', '.join(sorted(v))} -> {fp}" for fp, v in groups.items())
            results.append(Result("KPI-04", kid, "fail", detail,
                                  failure_action="Do not aggregate across sites until the definitions are reconciled"))
        else:
            results.append(Result("KPI-04", kid, "pass", f"consistent across {len(sites)} sites"))
    return results


def save_json(obj: Any, path: str | Path) -> None:
    Path(path).write_text(json.dumps(obj, indent=2, default=str), encoding="utf-8")
