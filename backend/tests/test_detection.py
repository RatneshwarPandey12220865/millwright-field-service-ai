import numpy as np
import pytest

from app.catalog import PUMP
from app.detection import assess, learn
from app.evals.detection import alarms, simulate

random = np.random.default_rng(1)
LOAD = 75 + 15 * np.sin(np.arange(600) / 40)


def healthy(count=600, load=None):
    load = LOAD if load is None else load
    return 34 + 0.24 * load + random.normal(0, 0.2, count)


def baseline(means=None):
    return learn(LOAD, healthy() if means is None else means, np.full(600, 0.5))


def test_learns_how_a_value_follows_the_load():
    found = baseline()
    assert found.slope == pytest.approx(0.24, abs=0.01)
    assert found.expected(90) == pytest.approx(55.6, abs=0.3)


def test_a_past_incident_does_not_become_normal():
    means = healthy()
    means[400:470] += 25
    assert baseline(means).expected(75) == pytest.approx(52, abs=0.4)


def test_too_little_history_gives_no_baseline_but_limits_still_work():
    assert learn(LOAD[:20], healthy()[:20], np.ones(20)) is None
    values = np.array([60.0, 85.0, 86.0])
    assert assess(None, np.full(3, 75.0), values, high=80).state == "limit"


def test_one_odd_reading_is_not_an_alarm():
    load = np.full(40, 75.0)
    values = healthy(40, load)
    values[-1] = 95
    assert assess(baseline(), load, values, high=80).state == "ok"


def test_high_load_is_not_a_fault_but_the_same_value_at_low_load_is():
    busy, idle = np.full(40, 95.0), np.full(40, 50.0)
    hot = healthy(40, busy)
    assert assess(baseline(), busy, hot).state == "ok"
    assert assess(baseline(), idle, hot).state == "drift"


def test_small_lasting_shift_is_found_long_before_the_limit():
    load = np.full(40, 75.0)
    result = assess(baseline(), load, healthy(40, load) + 4, high=80)
    assert result.state == "drift"
    assert result.score > 0


def test_drift_is_found_before_the_alarm_limit():
    at = alarms(PUMP, *simulate(PUMP, "bearing-wear", 1))
    assert at["load"] < at["limits"]
