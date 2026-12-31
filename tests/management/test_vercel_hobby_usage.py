"""The weekly check of Vercel usage against the Hobby limits."""

import json
import subprocess

import pytest

from scripts import vercel_hobby_usage


def _cli(monkeypatch, used_by_window: dict[str, float]) -> None:
    def run(command, **_):
        used = used_by_window[command[command.index("--since") + 1]]
        allowance = {"name": "Active CPU", "unit": "hours", "used": used, "limit": 4, "groups": [{"name": "rescue-dog-aggregator", "used": used}]}
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps({"allowances": [allowance]}))

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr("sys.argv", ["vercel_hobby_usage.py"])


@pytest.mark.unit
class TestVercelHobbyUsage:
    def test_flags_a_week_heading_over_the_limit(self, monkeypatch, capsys):
        _cli(monkeypatch, {"30d": 2.0, "7d": 0.98})

        assert vercel_hobby_usage.main() == 1
        assert "105%" in capsys.readouterr().out

    def test_passes_when_recent_usage_is_low(self, monkeypatch):
        """The 30-day total still holds usage from before a fix, so the week decides."""
        _cli(monkeypatch, {"30d": 3.4, "7d": 0.0})

        assert vercel_hobby_usage.main() == 0

    def test_flags_a_limit_that_is_nearly_used_up(self, monkeypatch):
        _cli(monkeypatch, {"30d": 3.9, "7d": 0.0})

        assert vercel_hobby_usage.main() == 1

    def test_an_empty_report_is_an_error(self, monkeypatch):
        monkeypatch.setattr(subprocess, "run", lambda command, **_: subprocess.CompletedProcess(command, 0, stdout='{"allowances": []}'))

        with pytest.raises(RuntimeError):
            vercel_hobby_usage.usage(7)
