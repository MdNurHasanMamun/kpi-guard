"""Command line: kpi-guard {lock,check,compare,compute}."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from .compute import compute_kpi, threshold_check
from .registry import check_registry, compare_sites, load_registry, lock_registry, save_json


def _print(results, as_json: bool) -> int:
    if as_json:
        print(json.dumps([r.to_dict() for r in results], indent=2))
    else:
        for r in results:
            print(f"[{r.status.upper():4}] {r.control_id} {r.subject}: {r.detail}"
                  + (f"  -> {r.failure_action}" if r.status != "pass" and r.failure_action else ""))
    return 1 if any(r.status == "fail" for r in results) else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kpi-guard", description="Versioned KPI definitions with change control.")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("lock", help="approve the current definitions and write a lock file")
    a.add_argument("registry"); a.add_argument("-o", "--out", default=None); a.add_argument("--approved-by", default=None)
    b = sub.add_parser("check", help="validate the registry and compare it with the lock file")
    b.add_argument("registry"); b.add_argument("--lock", default=None); b.add_argument("--json", action="store_true")
    c = sub.add_parser("compare", help="compare the same KPIs across site registries")
    c.add_argument("registries", nargs="+", help="site=path.yaml"); c.add_argument("--json", action="store_true")
    d = sub.add_parser("compute", help="compute KPI values from a CSV and test action thresholds")
    d.add_argument("registry"); d.add_argument("data"); d.add_argument("--group-by", default=None)
    d.add_argument("--json", action="store_true")
    args = p.parse_args(argv)

    if args.cmd == "lock":
        kpis = load_registry(args.registry)
        out = args.out or str(Path(args.registry).with_suffix(".lock.json"))
        save_json(lock_registry(kpis, args.approved_by), out)
        print(f"locked {len(kpis)} KPI definitions -> {out}")
        return 0
    if args.cmd == "check":
        lock = json.loads(Path(args.lock).read_text(encoding="utf-8")) if args.lock else None
        return _print(check_registry(load_registry(args.registry), lock), args.json)
    if args.cmd == "compare":
        regs = {}
        for item in args.registries:
            site, _, path = item.partition("=")
            if not path:
                p.error("use site=path.yaml")
            regs[site] = load_registry(path)
        return _print(compare_sites(regs), args.json)
    if args.cmd == "compute":
        df = pd.read_csv(args.data)
        results = []
        for k in load_registry(args.registry):
            vals = compute_kpi(k, df, args.group_by)
            for idx, v in vals.items():
                subject = f"{k['id']}[{idx}]" if args.group_by else str(k["id"])
                results.append(threshold_check(k, float(v), subject))
        return _print(results, args.json)
    return 2


if __name__ == "__main__":
    sys.exit(main())
