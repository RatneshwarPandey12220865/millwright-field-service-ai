"""Demo company: three sites, eleven machines, two weeks of history and work in every stage.

The history comes from the simulator and goes through the real detector and agent, so what the
interface shows is what the application found, not text written for the demo.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

import numpy as np
from sqlalchemy import insert, select

from app import dispatch, worker
from app.agent.graph import diagnose
from app.agent.model import Case
from app.catalog import TYPES
from app.config import get_settings
from app.db import session
from app.models import Asset, Fault, Incident, LogEntry, Rollup, Sensor, Site, User, WorkOrder, now
from app.monitoring import BUCKET, HISTORY, Sample, bucket_of, ingest, learn_baselines
from app.security import hash_password
from app.simulation import load_at, measure, weather_at
from app.simulator import seed_of

PASSWORD = "millwright-demo"
SITES = [
    Site(id="nashik", name="Nashik plant", latitude=19.9975, longitude=73.7898),
    Site(id="pune", name="Pune plant", latitude=18.6298, longitude=73.7997),
    Site(id="satara", name="Satara depot", latitude=17.6805, longitude=74.0183),
]
PEOPLE = [
    ("Noor Sayed", "planner", None, [], True),
    ("Dev Kulkarni", "technician", "nashik", ["mechanical", "lubrication"], True),
    ("Joseph Dsouza", "technician", "nashik", ["mechanical", "vibration"], True),
    ("Tsering Lama", "technician", "nashik", ["refrigeration"], True),
    ("Farah Contractor", "technician", "pune", ["refrigeration", "compressed-air"], True),
    ("Meena Pillai", "technician", "pune", ["compressed-air", "lubrication"], True),
    ("Ravi Shinde", "technician", "satara", ["mechanical", "vibration", "lubrication"], False),
]
MACHINES = [
    ("P-101", "Syrup transfer pump", "nashik", "cp40", 1, date(2019, 4, 2)),
    ("P-102", "Cooling water pump", "nashik", "cp40", 2, date(2019, 4, 2)),
    ("G-110", "Filler conveyor", "nashik", "gx200", 1, date(2020, 9, 14)),
    ("C-120", "Main air compressor", "nashik", "sc75", 1, date(2021, 2, 8)),
    ("H-130", "Process chiller", "nashik", "wc300", 1, date(2022, 5, 30)),
    ("P-201", "Bottle rinser pump", "pune", "cp40", 2, date(2018, 11, 19)),
    ("G-210", "Palletiser conveyor", "pune", "gx200", 2, date(2018, 11, 19)),
    ("C-220", "Main air compressor", "pune", "sc75", 1, date(2020, 1, 27)),
    ("H-230", "Cold store chiller", "pune", "wc300", 2, date(2021, 7, 5)),
    ("P-301", "Borehole pump", "satara", "cp40", 3, date(2016, 3, 11)),
    ("C-320", "Workshop compressor", "satara", "sc75", 3, date(2017, 8, 22)),
]


@dataclass(frozen=True)
class Past:
    """A repair in the last two weeks. Times in hours: before now, and from there on."""

    asset: str
    fault: str
    hours_ago: float
    technician: str
    repaired_after: float
    report: str
    limit: bool = False
    found: str | None = None  # when the technician found something else
    reopened: int = 0


PAST = [
    Past("P-201", "bearing-wear", 290, "Joseph Dsouza", 19, "Replaced both bearings."),
    Past("H-230", "fouled-condenser", 262, "Farah Contractor", 9, "Cleaned the fins."),
    Past("C-120", "blocked-intake-filter", 240, "Meena Pillai", 5, "New filter element fitted."),
    Past("G-210", "low-oil", 214, "Dev Kulkarni", 30, "Seal replaced, oil filled up.", limit=True),
    Past("P-102", "cavitation", 170, "Dev Kulkarni", 8, "Suction strainer was full of scale."),
    Past(
        "C-320",
        "worn-screw-bearing",
        150,
        "Ravi Shinde",
        46,
        "Spectrum was clean. A motor foot was loose, tightened it.",
        found="other",
    ),
    Past("P-301", "blocked-impeller", 118, "Ravi Shinde", 20, "Removed fibres.", reopened=1),
    Past("H-130", "low-water-flow", 74, "Tsering Lama", 3, "Cleaned the water strainer.", True),
]


@dataclass(frozen=True)
class Active:
    asset: str
    fault: str
    hours_ago: float
    ramp_hours: float
    technician: str | None = None
    started: bool = False
    notes: list[str] = field(default_factory=list)


ACTIVE = [
    Active("C-220", "fouled-oil-cooler", 7, 20),
    Active("P-102", "bearing-wear", 9, 24, "Joseph Dsouza"),
    Active(
        "G-110",
        "misaligned-coupling",
        6,
        4,
        "Joseph Dsouza",
        started=True,
        notes=["Two bolts of the left motor foot were loose."],
    ),
]


def _severity(minutes: np.ndarray, start: float, ramp: float, end: float | None) -> np.ndarray:
    """Severity over time, with everything in minutes relative to now (the past is negative)."""
    grown = np.clip((minutes - start) / ramp, 0, 1)
    return grown if end is None else np.where(minutes < end, grown, 0.0)


def _write_history(db, asset: Asset, moment: datetime, random: np.random.Generator) -> None:
    """Two weeks of readings, one a minute, stored as five-minute values."""
    end = bucket_of(moment)
    size = int(BUCKET.total_seconds() // 60)
    count = int(HISTORY / BUCKET) * size
    times = [end - timedelta(minutes=count - i) for i in range(count)]
    offset = np.arange(count) - count
    seed = seed_of(asset.id)
    faults: dict[str, np.ndarray] = {}
    for item in PAST:
        if item.asset == asset.id:
            start = -item.hours_ago * 60 - 480
            faults[item.fault] = _severity(
                offset, start, 720, (item.repaired_after - item.hours_ago) * 60
            )
    for item in ACTIVE:
        if item.asset == asset.id:
            grown = _severity(offset, -item.hours_ago * 60, item.ramp_hours * 60, None)
            faults[item.fault] = np.maximum(faults.get(item.fault, 0.0), grown)
    values = measure(
        TYPES[asset.model],
        np.array([load_at(at, seed) for at in times]),
        np.array([weather_at(at) for at in times]),
        faults,
        random,
    )
    rows = []
    for kind, series in values.items():
        blocks = series.reshape(-1, size)
        rows += [
            {
                "sensor_id": f"{asset.id}.{kind}",
                "at": times[index * size],
                "count": size,
                "total": float(block.sum()),
                "squares": float((block**2).sum()),
                "low": float(block.min()),
                "high": float(block.max()),
            }
            for index, block in enumerate(blocks)
        ]
    db.execute(insert(Rollup), rows)


def _write_past(db, item: Past, people: dict[str, User], moment: datetime) -> None:
    asset = db.get(Asset, item.asset)
    machine = TYPES[asset.model]
    opened = moment - timedelta(hours=item.hours_ago)
    at_time, seed = np.array([load_at(opened, seed_of(asset.id))]), np.random.default_rng(1)
    severity = 1.0 if item.limit else 0.6
    healthy = measure(machine, at_time, np.zeros(1), {}, seed)
    faulty = measure(machine, at_time, np.zeros(1), {item.fault: severity}, seed)
    symptoms, normal = [], []
    for channel in machine.channels[1:]:
        value, usual = float(faulty[channel.kind][0]), float(healthy[channel.kind][0])
        if abs(value - usual) < 4 * channel.noise:
            normal.append(channel.name)
            continue
        beyond = (channel.high and value > channel.high) or (channel.low and value < channel.low)
        symptoms.append(
            {
                "kind": channel.kind,
                "name": channel.name,
                "unit": channel.unit,
                "direction": "rises" if value > usual else "falls",
                "since": opened.isoformat(),
                "value": round(value, 2),
                "expected": round(usual, 2),
                "limit": bool(beyond),
            }
        )
    outcome = diagnose(Case(f"{asset.id} {asset.name}", asset.model, symptoms, normal))
    done = opened + timedelta(hours=item.repaired_after)
    incident = Incident(
        asset_id=asset.id,
        asset=asset,
        status="open",
        limit_breached=item.limit,
        symptoms=symptoms,
        opened_at=opened,
        changed_at=opened,
        diagnosis=outcome.diagnosis.model_dump(),
        diagnosed_at=opened + timedelta(seconds=20),
        model=outcome.model,
    )
    db.add(incident)
    db.flush()
    order = dispatch.plan(db, incident, outcome.diagnosis)
    technician = people[item.technician]
    order.created_at = opened + timedelta(seconds=20)
    order.due_at = order.created_at + timedelta(hours=dispatch.DUE_HOURS[order.priority])
    order.technician_id, order.status = technician.id, "closed"
    order.assigned_at = opened + timedelta(minutes=25)
    order.started_at = done - timedelta(hours=order.hours)
    order.done_at, order.closed_at = done, done + timedelta(minutes=10)
    order.steps = [{**step, "done": True} for step in order.steps]
    order.found = item.found or f"{asset.model}#{item.fault}"
    order.report, order.reopened = item.report, item.reopened
    incident.status, incident.closed_at = "resolved", order.closed_at
    log = [
        (order.assigned_at, "Noor Sayed", f"Assigned to {technician.name}"),
        (order.started_at, technician.name, "Started work"),
        (done, technician.name, f"Finished work. {item.report}"),
        (order.closed_at, "Millwright", "Closed: all readings normal after the repair"),
    ]
    db.add_all(LogEntry(work_order_id=order.id, at=at, author=a, text=t) for at, a, t in log)


def _recent_samples(asset: Asset, moment: datetime, random) -> list[Sample]:
    """The last ten minutes, every 15 seconds, as a gateway would have sent them."""
    times = [moment - timedelta(seconds=15 * (40 - i)) for i in range(40)]
    seed = seed_of(asset.id)
    faults = {
        item.fault: min(1.0, item.hours_ago / item.ramp_hours)
        for item in ACTIVE
        if item.asset == asset.id
    }
    values = measure(
        TYPES[asset.model],
        np.array([load_at(at, seed) for at in times]),
        np.array([weather_at(at) for at in times]),
        faults,
        random,
    )
    return [
        Sample(f"{asset.id}.{kind}", at, float(value))
        for kind, series in values.items()
        for at, value in zip(times, series, strict=True)
    ]


def seed() -> bool:
    if get_settings().environment == "production":
        raise SystemExit("The demo accounts have a public password, so they are not for production")
    random, moment = np.random.default_rng(7), now().astimezone(UTC)
    with session() as db:
        if db.scalar(select(Site.id).limit(1)):
            return False
        db.add_all(SITES)
        db.flush()
        password, people = hash_password(PASSWORD), {}
        for name, role, site_id, skills, on_shift in PEOPLE:
            people[name] = User(
                name=name,
                email=f"{name.split()[0].lower()}@sahyadri.example",
                password_hash=password,
                role=role,
                site_id=site_id,
                skills=skills,
                on_shift=on_shift,
            )
        db.add_all(people.values())
        for asset_id, name, site_id, model, criticality, installed in MACHINES:
            asset = Asset(
                id=asset_id,
                name=name,
                site_id=site_id,
                model=model,
                criticality=criticality,
                installed_on=installed,
            )
            asset.sensors = [
                Sensor(id=f"{asset_id}.{channel.kind}", kind=channel.kind, position=position)
                for position, channel in enumerate(TYPES[model].channels)
            ]
            db.add(asset)
            db.flush()
            _write_history(db, asset, moment, random)
            starts = [item.hours_ago for item in ACTIVE if item.asset == asset_id]
            until = moment - timedelta(hours=max(starts)) if starts else moment
            learn_baselines(db, asset, until)
        for item in PAST:
            _write_past(db, item, people, moment)
        for item in ACTIVE:
            db.add(
                Fault(
                    asset_id=item.asset,
                    kind=item.fault,
                    started_at=moment - timedelta(hours=item.hours_ago),
                    ramp_seconds=int(item.ramp_hours * 3600),
                )
            )
        db.commit()
        samples = [
            sample
            for asset in db.scalars(select(Asset))
            for sample in _recent_samples(asset, moment, random)
        ]
        for start in range(0, len(samples), 2000):
            ingest(db, samples[start : start + 2000])

    get_settings().settle_seconds = 0
    while worker.diagnose_next():
        pass
    with session() as db:
        for item in ACTIVE:
            order = db.scalar(
                select(WorkOrder).where(
                    WorkOrder.asset_id == item.asset, WorkOrder.status == "planned"
                )
            )
            if order is None or item.technician is None:
                continue
            technician = db.scalar(select(User).where(User.name == item.technician))
            dispatch.assign(db, order, technician, "Noor Sayed")
            if item.started:
                dispatch.start(order, technician.name)
                dispatch.tick(order, 0, True)
                dispatch.tick(order, 1, True)
            for text in item.notes:
                dispatch.note(order, technician.name, text)
        db.commit()
    return True


if __name__ == "__main__":
    print("Demo company added" if seed() else "The database is not empty, nothing changed")
