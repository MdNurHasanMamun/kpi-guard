# kpi-guard

**Versioned KPI definitions with change control for manufacturing dashboards.**

A dashboard can stay green while the number on it quietly changes meaning. One plant starts counting rework as
scrap, a source table is swapped, a filter is added, and the company report keeps comparing two different numbers as
if they were the same. `kpi-guard` keeps every KPI definition in a small YAML registry, fingerprints the approved
version, and fails loudly when a definition changes without approval or differs between sites.

It is one of four open tools for keeping AI-enabled business-intelligence and predictive-analytics systems reliable
in the production, maintenance, and supply-chain decisions of small and medium-sized manufacturers:

| Tool | Control family |
|---|---|
| **kpi-guard** | KPI definitions and change control |
| [feed-check](https://github.com/MdNurHasanMamun/feed-check) | Data freshness and completeness |
| [drift-sentinel](https://github.com/MdNurHasanMamun/drift-sentinel) | Data and model drift; model performance |
| [failure-drill](https://github.com/MdNurHasanMamun/failure-drill) | Validation of the controls by deliberate failure |

## Install

```bash
pip install git+https://github.com/MdNurHasanMamun/kpi-guard.git
```

Requires Python 3.10+, pandas, NumPy, and PyYAML.

## Quick start

```bash
# 1. Approve the current definitions (writes examples/kpis.lock.json)
kpi-guard lock examples/kpis.yaml

# 2. Later, in CI or before each dashboard refresh: has any definition changed without approval?
kpi-guard check examples/kpis.yaml --lock examples/kpis.lock.json

# 3. Do two plants define "the same" KPI the same way?
kpi-guard compare plant_a=examples/kpis.yaml plant_b=examples/plant_b_kpis.yaml
#  [FAIL] KPI-04 scrap_rate: same KPI id, different definitions: plant_a -> 010c5b43fd51; plant_b -> 2514b9723915

# 4. Compute KPI values per plant and test them against their action thresholds
kpi-guard compute examples/kpis.yaml examples/production.csv --group-by plant
```

The command exits with status 1 when any check fails, so it can gate a CI pipeline or a scheduled refresh.

## What a KPI entry looks like

```yaml
- id: scrap_rate
  name: Scrap rate
  owner: Quality manager
  formula: scrap_units / units_produced
  numerator: scrap_units
  denominator: units_produced
  source: mes.production_daily
  grain: plant-day
  unit: ratio
  version: 2
  effective_date: 2026-09-01
  action_threshold: 0.05
  approved_by: Plant controller
  approved_on: 2026-08-28
  failure_action: Hold the scrap tile and alert the quality manager
```

The fingerprint covers the fields that define what the number means (`formula`, `numerator`, `denominator`,
`source`, `unit`, `filters`, `grain`); whitespace and letter case are ignored. Ratio KPIs are computed as
sum(numerator) / sum(denominator), not as an average of row-level ratios.

## Controls

| ID | Check | Fails when | Default failure action |
|---|---|---|---|
| KPI-01 | Required fields | owner, formula, source, unit, version, effective date, or approver is missing | Hide the KPI until the definition is complete |
| KPI-02 | Approved definition | the fingerprint differs from the locked one (same version: unapproved change; new version: not yet approved) | Freeze the tile at the last approved value; notify the owner |
| KPI-03 | Retired KPIs | an approved KPI disappears from the registry (warning) | Confirm it was retired on purpose |
| KPI-04 | Cross-site consistency | one KPI id has different definitions at different sites | Do not aggregate across sites |
| KPI-05 | Action threshold | a computed value crosses its action threshold | The KPI's own `failure_action` |
| KPI-06 | Shift against own history | a value is more than *z* robust standard deviations from the site's recent median | Check for an upstream definition change before acting |

Each result carries the control id, subject, status, detail, owner, failure action, and the NIST AI Risk Management
Framework function it supports, in the same JSON format as the other three tools (`--json`).

## Python API

```python
from kpi_guard import load_registry, lock_registry, check_registry, compute_kpi, shift_check
kpis = load_registry("kpis.yaml")
lock = lock_registry(kpis)            # store this after the owner approves
results = check_registry(kpis, lock)  # list of Result objects
```

`kpi_guard.drill.detect_kpi_shift` is the adapter used by `failure-drill` to measure how well KPI-06 catches an
unapproved counting change.

## Status and limitations

Version 0.1.0, an early release. The examples use synthetic data; the controls have not yet been piloted at a
manufacturing site. In a development run of `failure-drill` on synthetic data, KPI-06 at *z* = 4 caught a 40%
change in how one plant counts scrap in 80% of trials, below the 90% target set for it; the misses are listed in
that report. Catching smaller or slower changes needs a multi-day test (for example CUSUM), which is planned.
Registry-based checks (KPI-02, KPI-04) catch any recorded definition change, but only if definitions are kept in
the registry.

## Contributing

Issues and pull requests are welcome, especially failure cases from real plants (anonymised) and KPI definitions
that the registry format cannot express.

## License

MIT. See [LICENSE](LICENSE). Citation details are in [CITATION.cff](CITATION.cff).
