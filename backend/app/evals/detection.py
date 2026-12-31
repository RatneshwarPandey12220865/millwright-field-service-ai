"""How early are faults caught, and how often is a healthy machine accused?

    uv run python -m app.evals.detection [--check]

Simulates every fault on several machines, each with its own week of history, and compares three
methods on the same data. A fault grows over 24 hours. "Early" means it was found before any alarm
limit was reached. False alarms are counted on machines without a fault.
"""

import argparse
import json
from datetime import UTC, datetime, timedelta

import numpy as np

from app.catalog import TYPES, MachineType
from app.detection import (
    PERSIST,
    THRESHOLD,
    Baseline,
    beyond_limit,
    learn,
    weighted_average,
)
from app.simulation import load_at, measure, weather_at

START = datetime(2026, 3, 2, tzinfo=UTC)
HISTORY, TEST = 7 * 1440, 2 * 1440  # minutes
ONSET, RAMP = 360, 1440
METHODS = {
    "limits": "Alarm limits only",
    "fixed": "Limits and drift from a fixed average",
    "load": "Limits and drift from the value expected at this load",
}


def rollup(values: np.ndarray, size: int = 5) -> tuple[np.ndarray, np.ndarray]:
    blocks = values.reshape(-1, size)
    return blocks.mean(axis=1), blocks.std(axis=1, ddof=1)


def _run_of(flags: np.ndarray, length: int) -> int | None:
    """Index at which `length` flags in a row are first complete."""
    streak = 0
    for index, flag in enumerate(flags):
        streak = streak + 1 if flag else 0
        if streak == length:
            return index
    return None


def first_alarm(channel, baseline: Baseline | None, load, values) -> int | None:
    outside = np.array([beyond_limit(v, channel.low, channel.high) for v in values])
    found = [np.flatnonzero(outside)[1]] if outside.sum() >= 2 else []
    if baseline is not None:
        scores = weighted_average(values - baseline.expected(load)) / baseline.spread
        for side in (scores > THRESHOLD, scores < -THRESHOLD):
            index = _run_of(side, PERSIST)
            if index is not None:
                found.append(index)
    return int(min(found)) if found else None


def simulate(machine: MachineType, fault: str | None, seed: int):
    random = np.random.default_rng(seed)
    times = [START + timedelta(days=seed, minutes=m) for m in range(HISTORY + TEST)]
    load = np.array([load_at(at, seed) for at in times])
    weather = np.array([weather_at(at) for at in times])
    severity = np.clip((np.arange(HISTORY + TEST) - HISTORY - ONSET) / RAMP, 0, 1)
    return load, measure(machine, load, weather, {fault: severity} if fault else {}, random)


def alarms(machine: MachineType, load, values) -> dict[str, int | None]:
    """Minute of the first alarm in the test period, for each method."""
    past, load_means = slice(0, HISTORY), rollup(load[:HISTORY])[0]
    result: dict[str, list[int]] = {method: [] for method in METHODS}
    for channel in machine.channels[1:]:
        means, within = rollup(values[channel.kind][past])
        baselines = {
            "limits": None,
            "fixed": learn(np.zeros_like(load_means), means, within),
            "load": learn(load_means, means, within),
        }
        for method, baseline in baselines.items():
            at = first_alarm(channel, baseline, load[HISTORY:], values[channel.kind][HISTORY:])
            if at is not None:
                result[method].append(at)
    return {method: min(found) if found else None for method, found in result.items()}


def evaluate(seeds: int = 4) -> dict:
    rows = {m: {"found": 0, "early": 0, "lead": [], "false": 0} for m in METHODS}
    faulty = healthy = 0
    for machine in TYPES.values():
        for fault in machine.faults:
            for seed in range(seeds):
                faulty += 1
                at = alarms(machine, *simulate(machine, fault, seed))
                limit = at["limits"] if at["limits"] is not None else TEST
                for method, minute in at.items():
                    if minute is None or minute < ONSET:  # before the fault is a false alarm
                        rows[method]["false"] += minute is not None
                        continue
                    rows[method]["found"] += 1
                    if minute < limit:
                        rows[method]["early"] += 1
                        rows[method]["lead"].append((limit - minute) / 60)
        for seed in range(100, 100 + 3 * seeds):
            healthy += 1
            for method, minute in alarms(machine, *simulate(machine, None, seed)).items():
                rows[method]["false"] += minute is not None
    days = healthy * TEST / 1440 + faulty * ONSET / 1440
    return {
        "faults": faulty,
        "healthy_days": round(days),
        "methods": [
            {
                "key": method,
                "name": METHODS[method],
                "found": row["found"] / faulty,
                "early": row["early"] / faulty,
                "lead_hours": round(float(np.median(row["lead"])), 1) if row["lead"] else None,
                "false_alarms": row["false"],
            }
            for method, row in rows.items()
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail when quality has dropped")
    parser.add_argument("--save", help="write the result to this file")
    options = parser.parse_args()
    result = evaluate()
    print(f"{result['faults']} faults, {result['healthy_days']} days without a fault")
    print(f"{'':56}{'found':>7}{'early':>7}{'lead':>8}{'false alarms':>14}")
    for row in result["methods"]:
        lead = f"{row['lead_hours']} h" if row["lead_hours"] else "none"
        print(
            f"{row['name']:56}{row['found']:>7.0%}{row['early']:>7.0%}{lead:>8}"
            f"{row['false_alarms']:>14}"
        )
    if options.save:
        with open(options.save, "w", encoding="utf-8", newline="\n") as file:
            json.dump(result, file, indent=2)
            file.write("\n")
    best = result["methods"][-1]
    if options.check and (best["early"] < 0.95 or best["false_alarms"] > 2):
        raise SystemExit("Detection quality is below the agreed level")


if __name__ == "__main__":
    main()
