"""Plays the part of the gateways on the plant floor: reads the machines and sends the values.

    python -m app.simulator [http://127.0.0.1:8300]

It talks to the application over the same HTTP endpoint a real gateway would use.
"""

import logging
import sys
import time
import zlib
from datetime import UTC, datetime

import httpx
import numpy as np

from app.catalog import TYPES
from app.config import get_settings
from app.simulation import load_at, measure, weather_at

log = logging.getLogger(__name__)
INTERVAL = 3.0


def seed_of(asset_id: str) -> int:
    return zlib.crc32(asset_id.encode()) % 1000


def read_machine(machine: dict, at: datetime, random: np.random.Generator) -> list[dict]:
    load = np.array([load_at(at, seed_of(machine["id"]))])
    weather = np.array([weather_at(at)])
    values = measure(TYPES[machine["model"]], load, weather, machine["faults"], random)
    return [
        {"sensor": f"{machine['id']}.{kind}", "at": at.isoformat(), "value": float(value[0])}
        for kind, value in values.items()
    ]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    address = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8300"
    random = np.random.default_rng()
    headers = {"x-ingest-key": get_settings().ingest_key}
    unsent: list[dict] = []
    with httpx.Client(base_url=address, headers=headers, timeout=10) as http:
        log.info("Sending readings to %s every %s seconds", address, INTERVAL)
        machines: list[dict] = []
        while True:
            at = datetime.now(UTC)
            try:
                answer = http.get("/api/demo/machines").raise_for_status()
                machines = answer.json()
            except httpx.HTTPError as error:
                log.warning("No answer from the application: %s", type(error).__name__)
            for machine in machines:
                unsent += read_machine(machine, at, random)
            # A gateway keeps what it could not send. Ten minutes are enough for a restart.
            unsent = unsent[-12_000:]
            try:
                while unsent:
                    http.post("/api/readings", json={"readings": unsent[:2000]}).raise_for_status()
                    unsent = unsent[2000:]
            except httpx.HTTPError as error:
                log.warning("%s readings are waiting: %s", len(unsent), type(error).__name__)
            time.sleep(max(0.0, INTERVAL - (datetime.now(UTC) - at).total_seconds()))


if __name__ == "__main__":
    main()
