"""Vercel usage against the Hobby limits: the last 30 days, and the last 7 scaled to 30.

rescuedogs.me and Berlin Sun Seeker share one Hobby account. Going over a limit
can pause the projects or block deploys, so the weekly run flags anything
projected above 60% of a limit.

    uv run python scripts/vercel_hobby_usage.py            # table, exit 1 if any >60%
    uv run python scripts/vercel_hobby_usage.py --threshold 0.8

Reads ``vercel billing usage``, because ``vercel metrics`` needs Observability
Plus, which Hobby can't buy. So there is no split by route or bot. Needs the
Vercel CLI, logged in to the team; a CLI error ends in a traceback. Limits are
the Hobby included usage as of December 2026: https://vercel.com/docs/plans/hobby
"""

import argparse
import json
import subprocess
import sys

TEAM = "sampos-projects-3759789d"
MONTH_DAYS = 30
WEEK_DAYS = 7

# (label, billing service name, divisor to the limit's unit, Hobby limit)
# Storage is billed in GB-days, and its limit is the 30-day average.
METRICS = (
    ("ISR writes (units)", "ISR Writes", 1, 200_000),
    ("ISR reads (units)", "ISR Reads", 1, 1_000_000),
    ("Active CPU (hours)", "Fluid Active CPU", 1, 4),
    ("Fast Origin Transfer (GB)", "Fast Origin Transfer", 1, 10),
    ("Function invocations", "Function Invocations", 1, 1_000_000),
    ("Deployment storage (GB)", "Deployment Storage", MONTH_DAYS, 10),
    ("Function storage (GB)", "Function Storage", MONTH_DAYS, 10),
)


def usage(days: int) -> dict[str, dict[str, float]]:
    """Quantity per service per project over the last ``days`` days."""
    out = subprocess.run(
        ["vercel", "--scope", TEAM, "billing", "usage", "--since", f"{days}d", "--group-by", "project", "--json"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    totals: dict[str, dict[str, float]] = {}
    for project in json.loads(out)["groupBy"]["data"]:
        for service in project["services"]:
            if service["quantity"]:
                per_project = totals.setdefault(service["name"], {})
                per_project[project["name"]] = per_project.get(project["name"], 0) + service["quantity"]
    return totals


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--threshold", type=float, default=0.6, help="Flag projections above this share of a limit")
    args = parser.parse_args()

    month, week = usage(MONTH_DAYS), usage(WEEK_DAYS)
    flagged = []
    print(f"{'metric':28} {'30 days':>12} {'7d x 30/7':>12} {'limit':>12} {'share':>7}  by project (7 days)")
    for label, service, divisor, limit in METRICS:
        per_project = week.get(service, {})
        so_far = sum(per_project.values())
        projected = so_far * MONTH_DAYS / WEEK_DAYS / divisor
        share = projected / limit
        mark = "  <-- over threshold" if share > args.threshold else ""
        split = ", ".join(f"{p} {v / so_far:.0%}" for p, v in per_project.items() if v >= so_far * 0.005)
        print(f"{label:28} {sum(month.get(service, {}).values()) / divisor:12,.1f} {projected:12,.1f} {limit:12,} {share:7.0%}  {split}{mark}")
        if share > args.threshold:
            flagged.append(label)

    if flagged:
        print(f"\nProjected above {args.threshold:.0%} of the Hobby limit: {', '.join(flagged)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
