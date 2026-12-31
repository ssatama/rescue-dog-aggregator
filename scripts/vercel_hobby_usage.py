"""Vercel usage against the Hobby limits: the last 30 days, and the last 7 scaled to 30.

rescuedogs.me and Berlin Sun Seeker share one Hobby account. Going over a limit
can pause the projects or block deploys, so the weekly run flags anything
projected above 60% of a limit, or already above 90% of it over 30 days.

    uv run python scripts/vercel_hobby_usage.py            # table, exit 1 if any >60%
    uv run python scripts/vercel_hobby_usage.py --threshold 0.8

Reads ``vercel billing usage``, which reports each limit too. ``vercel metrics``
needs Observability Plus, which Hobby can't buy, so there is no split by route
or bot. The CLI leaves out ISR reads and writes (1M and 200K a month) and
storage (10 GB), which still have limits: see them in the dashboard. Needs the Vercel CLI, logged in to the team; a CLI error ends in a
traceback.
"""

import argparse
import json
import subprocess
import sys
from typing import Any

TEAM = "sampos-projects-3759789d"
MONTH_DAYS = 30
WEEK_DAYS = 7
NEARLY_FULL = 0.9


def usage(days: int) -> dict[str, dict[str, Any]]:
    """Vercel's allowances by name, with what each project used over the last ``days`` days."""
    out = subprocess.run(
        ["vercel", "--scope", TEAM, "billing", "usage", "--since", f"{days}d", "--group-by", "project", "--json"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    allowances = {allowance["name"]: allowance for allowance in json.loads(out)["allowances"]}
    if not allowances:
        raise RuntimeError("Vercel reported no allowances, so nothing was checked")
    return allowances


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--threshold", type=float, default=0.6, help="Flag projections above this share of a limit")
    args = parser.parse_args()

    month, week = usage(MONTH_DAYS), usage(WEEK_DAYS)
    flagged = []
    print(f"{'metric':36} {'30 days':>12} {'7d x 30/7':>12} {'limit':>12} {'share':>7}  by project (7 days)")
    for name, allowance in month.items():
        recent = week.get(name, {"used": 0, "groups": []})
        projected = recent["used"] * MONTH_DAYS / WEEK_DAYS
        share = projected / allowance["limit"]
        over = share > args.threshold or allowance["used"] / allowance["limit"] > NEARLY_FULL
        mark = "  <-- over threshold" if over else ""
        split = ", ".join(f"{g['name']} {g['used'] / recent['used']:.0%}" for g in recent["groups"] if g["used"] > recent["used"] * 0.005)
        print(f"{name + ' (' + allowance['unit'] + ')':36} {allowance['used']:12,.1f} {projected:12,.1f} {allowance['limit']:12,} {share:7.0%}  {split}{mark}")
        if over:
            flagged.append(name)

    if flagged:
        print(f"\nProjected above {args.threshold:.0%} of the Hobby limit, or {NEARLY_FULL:.0%} used: {', '.join(flagged)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
