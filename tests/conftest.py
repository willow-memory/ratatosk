"""One date for every test, so a rung's verify_at never goes stale under CI.

The ladder refuses a rung whose ``verify_at`` is older than
``rotate_after_days``. With the real clock, the shipped ladder's tests fail
the day its dates pass that age, whatever the code does. Tests that are
about staleness pass ``today`` themselves and are not moved by this.
"""

from datetime import date

import pytest

from ratatosk import ladder

#: Within rotate_after_days of every verify_at in provider_ladder.json.
TODAY = date(2026, 10, 1)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(ladder, "utc_today", lambda: TODAY)
