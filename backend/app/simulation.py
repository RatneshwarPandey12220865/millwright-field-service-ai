"""A stand-in for real machines: turns load, weather and faults into sensor values."""

import math
from datetime import datetime

import numpy as np

from app.catalog import MachineType


def load_at(at: datetime, seed: int) -> float:
    """Percent of full load: two shifts, a lunch dip and some variation of its own per machine."""
    hour = at.hour + at.minute / 60 + at.second / 3600
    day = 74 + 13 * math.tanh((hour - 6) * 1.5) * math.tanh((22 - hour) * 1.5)
    day -= 8 * math.exp(-(((hour - 13) / 0.6) ** 2))
    minutes = at.timestamp() / 60
    own = 4 * math.sin(minutes / 47 + seed) + 3 * math.sin(minutes / 13 + 2.1 * seed)
    return min(95.0, max(50.0, day + own))


def weather_at(at: datetime) -> float:
    """Degrees above or below the average outside temperature."""
    hour = at.hour + at.minute / 60
    return 4 * math.sin((hour - 9) / 24 * 2 * math.pi) + 1.5 * math.sin(at.timestamp() / 260_000)


def measure(
    machine: MachineType,
    load: np.ndarray,
    weather: np.ndarray,
    faults: dict[str, np.ndarray | float],
    random: np.random.Generator,
) -> dict[str, np.ndarray]:
    """Values of every channel. `faults` gives the severity from 0 to 1 at each moment."""
    values = {}
    for channel in machine.channels:
        value = channel.base + channel.gain * load + channel.weather * weather
        for fault, severity in faults.items():
            value = value + machine.faults[fault].get(channel.kind, 0.0) * severity
        noise = random.normal(0, channel.noise, len(load)) if channel.noise else 0.0
        values[channel.kind] = np.maximum(0.0, value + noise)
    return values
