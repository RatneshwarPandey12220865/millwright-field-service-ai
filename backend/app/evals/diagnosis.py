"""Does the agent name the right fault, at the first signs and when the fault is fully developed?

    uv run python -m app.evals.diagnosis [--check]

Every fault is simulated at three stages. The readings go through the real detector, so the agent
sees what it would see in operation, including signs that are still too weak to notice.
"""

import argparse
import json
from datetime import UTC, datetime, timedelta

import numpy as np

from app.agent.graph import diagnose
from app.agent.model import Case, get_diagnoser
from app.catalog import TYPES
from app.detection import assess, learn
from app.evals.detection import rollup
from app.simulation import load_at, measure, weather_at

STAGES = {"Early (30%)": 0.3, "Half developed": 0.6, "Fully developed": 1.0}
START = datetime(2026, 3, 2, tzinfo=UTC)
MINUTES = 7 * 1440


def observe(machine, fault: str, severity: float, seed: int) -> Case | None:
    random = np.random.default_rng(seed)
    times = [START + timedelta(days=seed, minutes=m) for m in range(MINUTES + 40)]
    load = np.array([load_at(at, seed) for at in times])
    weather = np.array([weather_at(at) for at in times])
    developed = np.zeros(len(times))
    developed[MINUTES:] = severity
    values = measure(machine, load, weather, {fault: developed}, random)
    symptoms, normal = [], []
    for channel in machine.channels[1:]:
        series = values[channel.kind]
        baseline = learn(rollup(load[:MINUTES])[0], *rollup(series[:MINUTES]))
        result = assess(baseline, load[MINUTES:], series[MINUTES:], channel.low, channel.high)
        if result.state == "ok":
            normal.append(channel.name)
            continue
        symptoms.append(
            {
                "kind": channel.kind,
                "name": channel.name,
                "unit": channel.unit,
                "direction": "rises" if series[-1] > result.expected else "falls",
                "value": round(float(series[-1]), 2),
                "expected": round(result.expected, 2),
                "limit": result.state == "limit",
            }
        )
    return Case("Test machine", machine.key, symptoms, normal) if symptoms else None


def evaluate(seeds: int = 3) -> dict:
    rows, misses = [], []
    for stage, severity in STAGES.items():
        right = seen = 0
        for machine in TYPES.values():
            for fault in machine.faults:
                for seed in range(seeds):
                    case = observe(machine, fault, severity, seed)
                    if case is None:
                        continue
                    seen += 1
                    found = diagnose(case).diagnosis.fault
                    if found == f"{machine.key}#{fault}":
                        right += 1
                    else:
                        signs = ", ".join(f"{s['name']} {s['direction']}" for s in case.symptoms)
                        misses.append(f"{stage}: {machine.key}#{fault} taken for {found} ({signs})")
        rows.append({"stage": stage, "cases": seen, "accuracy": right / seen})
    return {"model": get_diagnoser().name, "stages": rows, "misses": misses}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="fail when quality has dropped")
    parser.add_argument("--save", help="write the result to this file")
    options = parser.parse_args()
    result = evaluate()
    print(f"Model: {result['model']}")
    for row in result["stages"]:
        print(f"{row['stage']:20}{row['accuracy']:>6.0%}  of {row['cases']} cases")
    for miss in dict.fromkeys(result["misses"]):
        print(f"  {miss}")
    if options.save:
        with open(options.save, "w", encoding="utf-8", newline="\n") as file:
            json.dump(result, file, indent=2)
            file.write("\n")
    if options.check and result["stages"][-1]["accuracy"] < 0.9:
        raise SystemExit("Diagnosis quality is below the agreed level")


if __name__ == "__main__":
    main()
