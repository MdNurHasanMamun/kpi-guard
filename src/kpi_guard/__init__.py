"""kpi-guard: versioned KPI definitions with change control for manufacturing dashboards.

A KPI is reliable only if its definition is written down, owned, approved, and changed on purpose. kpi-guard keeps
KPI definitions in a YAML registry, fingerprints each approved definition, and reports:

* definitions that changed without a version bump and a new approval (unapproved change);
* KPIs that are missing required fields (owner, formula, source, ...);
* the same KPI defined differently at two sites (for example, two plants counting scrap differently);
* KPI values that cross their action threshold or shift away from their own recent history.
"""
from .registry import (REQUIRED_FIELDS, Result, check_registry, compare_sites, fingerprint, load_registry, lock_registry)
from .compute import compute_kpi, threshold_check, shift_check

__version__ = "0.1.0"
__all__ = ["REQUIRED_FIELDS", "Result", "check_registry", "compare_sites", "fingerprint", "load_registry", "lock_registry",
           "compute_kpi", "threshold_check", "shift_check", "__version__"]
