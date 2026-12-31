import os

# Settings are read once, so the environment has to be ready before the app is imported.
os.environ.setdefault("MILLWRIGHT_DATABASE_URL", "sqlite:///./test.db")
os.environ.update(
    MILLWRIGHT_ENVIRONMENT="test",
    MILLWRIGHT_LLM_PROVIDER="offline",
    MILLWRIGHT_SETTLE_SECONDS="0",
)

from datetime import date, timedelta

import numpy as np
import pytest

from app.catalog import TYPES
from app.db import Base, get_engine, session
from app.models import Asset, Sensor, Site, User, now
from app.monitoring import Sample, ingest
from app.simulation import measure

LOAD = 75.0


@pytest.fixture(autouse=True)
def database():
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    engine.dispose()


@pytest.fixture
def db(database):
    with session() as db:
        yield db


def add_machine(db, asset_id="P-1", model="cp40", site="north", criticality=1, learned=True):
    asset = Asset(
        id=asset_id,
        name="Test machine",
        site_id=site,
        model=model,
        criticality=criticality,
        installed_on=date(2020, 1, 1),
    )
    for position, channel in enumerate(TYPES[model].channels):
        sensor = Sensor(id=f"{asset_id}.{channel.kind}", kind=channel.kind, position=position)
        if learned and channel.kind != "load":
            sensor.intercept, sensor.slope = channel.base, channel.gain
            sensor.noise, sensor.wander = channel.noise, channel.noise / 4
            sensor.learned_at = now()
        asset.sensors.append(sensor)
    db.add(asset)
    db.commit()
    return asset


@pytest.fixture
def plant(db):
    """Two sites, one pump and the people around it."""
    db.add_all(
        [
            Site(id="north", name="North", latitude=20.0, longitude=73.8),
            Site(id="south", name="South", latitude=18.6, longitude=73.8),
        ]
    )
    db.flush()
    for user_id, role, site, skills in (
        ("noor", "planner", None, []),
        ("near", "technician", "north", ["mechanical", "vibration"]),
        ("far", "technician", "south", ["mechanical", "vibration"]),
        ("chills", "technician", "north", ["refrigeration"]),
    ):
        email, name = f"{user_id}@plant.example", user_id.title()
        db.add(
            User(
                id=user_id,
                email=email,
                name=name,
                password_hash="-",
                role=role,
                site_id=site,
                skills=skills,
            )
        )
    db.commit()
    return add_machine(db)


class Machine:
    """Sends readings for one machine, one every ten seconds."""

    def __init__(self, asset):
        self.asset, self.random = asset, np.random.default_rng(3)
        self.clock = now() - timedelta(hours=2)

    def batch(self, count=40, **faults):
        self.clock = max(self.clock, self.asset.repaired_at or self.clock)
        times = [self.clock + timedelta(seconds=10 * (i + 1)) for i in range(count)]
        self.clock = times[-1]
        values = measure(
            TYPES[self.asset.model], np.full(count, LOAD), np.zeros(count), faults, self.random
        )
        return [
            Sample(f"{self.asset.id}.{kind}", at, float(value))
            for kind, series in values.items()
            for at, value in zip(times, series, strict=True)
        ]

    def run(self, db, count=40, **faults):
        return ingest(db, self.batch(count, **{k.replace("_", "-"): v for k, v in faults.items()}))


@pytest.fixture
def machine(plant):
    return Machine(plant)
