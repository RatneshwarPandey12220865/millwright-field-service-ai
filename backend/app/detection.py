"""Decides whether a sensor behaves the way its own history says it should.

Most measurements move with the machine's load, so a fixed band is either too wide to catch a
developing fault or too narrow for a busy shift. For each sensor we learn a line, value = intercept
+ slope * load, and then watch the difference between the reading and that line. An exponentially
weighted average (EWMA) of the difference reacts to a small shift that lasts, and not to one odd
reading. The alarm limits from the manual are checked as well.
"""

from dataclasses import dataclass

import numpy as np

WEIGHT = 0.2  # of the newest reading in the average
THRESHOLD = 5.0  # standard deviations of the average
PERSIST = 3  # readings in a row
WINDOW = 40  # readings needed to settle the average; older ones have no influence left
MINIMUM_HISTORY = 48  # five-minute values, so four hours


@dataclass(frozen=True)
class Baseline:
    intercept: float
    slope: float
    noise: float
    wander: float

    def expected(self, load):
        return self.intercept + self.slope * load

    @property
    def spread(self) -> float:
        """Standard deviation of the weighted average on a healthy machine. Averaging removes most
        of the reading noise and none of the slow wander."""
        return float(np.sqrt(self.wander**2 + self.noise**2 * WEIGHT / (2 - WEIGHT)))


@dataclass(frozen=True)
class Assessment:
    state: str  # ok, drift or limit
    expected: float | None
    score: float


def _spread(values: np.ndarray) -> float:
    """Standard deviation, estimated so that outliers hardly count."""
    return float(1.4826 * np.median(np.abs(values - np.median(values))))


def learn(load: np.ndarray, means: np.ndarray, within: np.ndarray) -> Baseline | None:
    """Fit a baseline to five-minute means and their inner standard deviations.

    Values far from the line are left out and the line is fitted again, so a past incident in the
    history does not become part of what is normal.
    """
    if len(means) < MINIMUM_HISTORY:
        return None
    keep = np.ones(len(means), dtype=bool)
    slope, intercept = 0.0, float(np.median(means))
    for _ in range(4):
        if np.ptp(load[keep]) > 5:
            slope, intercept = np.polyfit(load[keep], means[keep], 1)
        else:  # the load hardly moved, so it says nothing about the slope
            slope, intercept = 0.0, float(np.median(means[keep]))
        rest = means - (intercept + slope * load)
        center, spread = np.median(rest), _spread(rest)
        keep = np.abs(rest - center) <= max(3.5 * spread, 1e-9)
    noise = float(np.median(within))
    # A sensor that never moves would make every tiny change an alarm.
    floor = 0.002 * max(abs(float(np.median(means))), 1e-3)
    return Baseline(float(intercept), float(slope), max(noise, floor), max(_spread(rest), floor))


def weighted_average(rest: np.ndarray) -> np.ndarray:
    average = np.empty(len(rest))
    current = 0.0
    for index, value in enumerate(rest):
        current += WEIGHT * (value - current)
        average[index] = current
    return average


def beyond_limit(value: float, low: float | None, high: float | None) -> bool:
    return (low is not None and value < low) or (high is not None and value > high)


def assess(
    baseline: Baseline | None,
    load: np.ndarray,
    values: np.ndarray,
    low: float | None = None,
    high: float | None = None,
) -> Assessment:
    """Judge the newest of `values`. Both arrays run from old to new."""
    expected, score, drifting = None, 0.0, False
    if baseline is not None:
        scores = weighted_average(values - baseline.expected(load)) / baseline.spread
        expected, score = float(baseline.expected(load[-1])), float(scores[-1])
        recent = scores[-PERSIST:]
        drifting = len(recent) == PERSIST and (
            bool((recent > THRESHOLD).all()) or bool((recent < -THRESHOLD).all())
        )
    # Two of the last three, so that a single spike on the line is not an alarm.
    if sum(beyond_limit(value, low, high) for value in values[-3:]) >= 2:
        return Assessment("limit", expected, score)
    return Assessment("drift" if drifting else "ok", expected, score)
