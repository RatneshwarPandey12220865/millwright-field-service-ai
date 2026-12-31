"""The machine types: what is measured, what is normal, and how each fault shows.

`base`, `gain`, `weather`, `noise` and the fault effects drive the simulator only. The detector
never reads them; it learns what is normal from each machine's readings. `low` and `high` are the
alarm limits printed in the manual.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Channel:
    kind: str
    name: str
    unit: str
    base: float
    gain: float  # change per percent of load
    noise: float
    low: float | None = None
    high: float | None = None
    weather: float = 0.0  # change per degree of outside temperature
    decimals: int = 1


@dataclass(frozen=True)
class MachineType:
    key: str  # also the name of the manual's file
    name: str
    channels: tuple[Channel, ...]
    # Fault -> effect on each channel once fully developed. Keys are section names in the manual.
    faults: dict[str, dict[str, float]]

    def channel(self, kind: str) -> Channel:
        return next(channel for channel in self.channels if channel.kind == kind)


LOAD = Channel("load", "Load", "%", 0, 1, 0, decimals=0)

PUMP = MachineType(
    "cp40",
    "Vanta CP-40 centrifugal pump",
    (
        LOAD,
        Channel("current", "Motor current", "A", 6, 0.22, 0.3, high=32),
        Channel("vibration", "Vibration", "mm/s", 1.2, 0.008, 0.12, high=4.5, decimals=2),
        Channel("bearing_temp", "Bearing temperature", "°C", 34, 0.24, 0.5, high=80, weather=0.6),
        Channel("pressure", "Discharge pressure", "bar", 3.0, 0.025, 0.05, low=3.2, decimals=2),
    ),
    {
        "bearing-wear": {"vibration": 3.6, "bearing_temp": 32, "current": 2},
        "cavitation": {"vibration": 3.4, "pressure": -2.1, "current": -3},
        "blocked-impeller": {"pressure": -2.1, "current": 9},
    },
)

COMPRESSOR = MachineType(
    "sc75",
    "Orrin SC-75 screw compressor",
    (
        LOAD,
        Channel("current", "Motor current", "A", 40, 1.0, 1.2, high=160, decimals=0),
        Channel("outlet_temp", "Outlet temperature", "°C", 62, 0.25, 0.7, high=105, weather=0.8),
        Channel("pressure", "Outlet pressure", "bar", 7.2, 0, 0.04, low=6.3, decimals=2),
        Channel("oil_pressure", "Oil pressure", "bar", 2.6, 0.004, 0.04, low=1.8, decimals=2),
        Channel("vibration", "Vibration", "mm/s", 2.0, 0.01, 0.15, high=6, decimals=2),
    ),
    {
        "low-oil": {"oil_pressure": -1.5, "outlet_temp": 26, "vibration": 0.9},
        "blocked-intake-filter": {"pressure": -1.2, "outlet_temp": 9, "current": 14},
        "fouled-oil-cooler": {"outlet_temp": 30},
        "worn-screw-bearing": {"vibration": 5, "outlet_temp": 8, "current": 10},
    },
)

GEARBOX = MachineType(
    "gx200",
    "Dural GX-200 conveyor gearbox",
    (
        LOAD,
        Channel("current", "Motor current", "A", 4, 0.11, 0.15, high=17),
        Channel("oil_temp", "Oil temperature", "°C", 36, 0.28, 0.5, high=85, weather=0.7),
        Channel("vibration", "Vibration", "mm/s", 1.0, 0.01, 0.1, high=4.5, decimals=2),
    ),
    {
        "low-oil": {"oil_temp": 34, "vibration": 0.8, "current": 1.6},
        "misaligned-coupling": {"vibration": 3.5, "current": 2.8},
        "worn-gear-teeth": {"vibration": 3.6, "oil_temp": 13},
    },
)

CHILLER = MachineType(
    "wc300",
    "Boreal WC-300 water chiller",
    (
        LOAD,
        Channel("current", "Compressor current", "A", 60, 1.3, 1.5, high=215, decimals=0),
        Channel("suction", "Suction pressure", "bar", 3.4, -0.004, 0.03, low=2.3, decimals=2),
        Channel("condensing", "Condensing pressure", "bar", 10, 0.04, 0.1, high=17, weather=0.08),
        Channel("supply_temp", "Supply water", "°C", 6.0, 0.008, 0.08, low=4.5, high=9.5),
    ),
    {
        "refrigerant-leak": {
            "suction": -1.1,
            "supply_temp": 3.6,
            "current": -15,
            "condensing": -1.5,
        },
        "fouled-condenser": {"condensing": 5.5, "current": 28, "supply_temp": 1.0},
        "low-water-flow": {"suction": -1.1, "supply_temp": -2.4},
    },
)

TYPES = {item.key: item for item in (PUMP, COMPRESSOR, GEARBOX, CHILLER)}
SKILLS = {
    "mechanical": "Mechanical",
    "vibration": "Vibration analysis",
    "lubrication": "Lubrication",
    "compressed-air": "Compressed air",
    "refrigeration": "Refrigeration",
}
