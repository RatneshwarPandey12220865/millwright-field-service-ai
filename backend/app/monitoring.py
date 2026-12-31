"""Takes in readings, judges each machine, and keeps one open incident per machine."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import numpy as np
from sqlalchemy import case, delete, func, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.catalog import TYPES
from app.config import get_settings
from app.detection import WINDOW, Baseline, assess, learn
from app.models import Asset, Incident, LogEntry, Reading, Rollup, Sensor, WorkOrder, now

BUCKET = timedelta(minutes=5)
HISTORY = timedelta(days=14)
CHECK_READINGS = 20  # after a repair, before it counts as confirmed
MAX_AHEAD = timedelta(minutes=5)


@dataclass(frozen=True)
class Sample:
    sensor: str
    at: datetime
    value: float


def bucket_of(at: datetime) -> datetime:
    seconds = BUCKET.total_seconds()
    return datetime.fromtimestamp(at.timestamp() // seconds * seconds, UTC)


def _insert(db: Session, model):
    dialect = postgresql if db.get_bind().dialect.name == "postgresql" else sqlite
    return dialect.insert(model)


def add_rollups(db: Session, samples: list[Sample]) -> None:
    groups: dict[tuple[str, datetime], list[float]] = defaultdict(list)
    for sample in samples:
        groups[sample.sensor, bucket_of(sample.at)].append(sample.value)
    rows = [
        {
            "sensor_id": sensor,
            "at": at,
            "count": len(values),
            "total": sum(values),
            "squares": sum(value * value for value in values),
            "low": min(values),
            "high": max(values),
        }
        for (sensor, at), values in sorted(groups.items())
    ]
    insert = _insert(db, Rollup)
    new = insert.excluded
    db.execute(
        insert.on_conflict_do_update(
            index_elements=["sensor_id", "at"],
            set_={
                "count": Rollup.count + new.count,
                "total": Rollup.total + new.total,
                "squares": Rollup.squares + new.squares,
                "low": case((new.low < Rollup.low, new.low), else_=Rollup.low),
                "high": case((new.high > Rollup.high, new.high), else_=Rollup.high),
            },
        ),
        rows,
    )


def ingest(db: Session, samples: list[Sample]) -> dict:
    """Store readings and judge the machines they belong to. Sending a batch twice is harmless."""
    known = set(db.scalars(select(Sensor.id).where(Sensor.id.in_({s.sensor for s in samples}))))
    oldest = now() - timedelta(hours=get_settings().raw_hours)
    newest = now() + MAX_AHEAD
    usable = {
        (s.sensor, s.at): s for s in samples if s.sensor in known and oldest <= s.at <= newest
    }
    fresh: list[Sample] = []
    if usable:
        rows = [{"sensor_id": s.sensor, "at": s.at, "value": s.value} for s in usable.values()]
        stored = db.execute(
            _insert(db, Reading)
            .values(rows)
            .on_conflict_do_nothing()
            .returning(Reading.sensor_id, Reading.at)
        ).all()
        fresh = [usable[row.sensor_id, row.at] for row in stored]
    if fresh:
        # Only new readings are added to the averages, or a repeated batch would count twice.
        add_rollups(db, fresh)
        for asset_id in sorted({s.sensor.split(".")[0] for s in fresh}):
            judge(db, asset_id)
    db.commit()
    return {
        "stored": len(fresh),
        "repeated": len(usable) - len(fresh),
        "unknown_sensors": sorted({s.sensor for s in samples} - known),
        "outside_time_window": sum(
            1 for s in samples if s.sensor in known and not oldest <= s.at <= newest
        ),
    }


def _recent(db: Session, sensor_id: str, since: datetime | None) -> dict[datetime, float]:
    query = select(Reading.at, Reading.value).where(Reading.sensor_id == sensor_id)
    if since:
        query = query.where(Reading.at > since)
    rows = db.execute(query.order_by(Reading.at.desc()).limit(WINDOW)).all()
    return {row.at: row.value for row in reversed(rows)}


def judge(db: Session, asset_id: str) -> None:
    # The lock keeps two batches for one machine from opening two incidents.
    asset = db.scalar(
        select(Asset).where(Asset.id == asset_id).with_for_update(of=Asset),
        execution_options={"populate_existing": True},
    )
    machine = TYPES[asset.model]
    series = {s.kind: _recent(db, s.id, asset.repaired_at) for s in asset.sensors}
    loads = series["load"]
    for sensor in asset.sensors:
        values = series[sensor.kind]
        if not values:
            continue
        sensor.seen_at, sensor.value = max(values), values[max(values)]
        shared = [at for at in values if at in loads]
        if sensor.kind == "load" or not shared:
            continue
        channel = machine.channel(sensor.kind)
        result = assess(
            baseline_of(sensor),
            np.array([loads[at] for at in shared]),
            np.array([values[at] for at in shared]),
            channel.low,
            channel.high,
        )
        sensor.state, sensor.expected, sensor.score = result.state, result.expected, result.score
        if result.state == "ok":
            sensor.muted = False
    db.flush()
    _update_incident(db, asset)
    _check_repairs(db, asset, readings=len(loads))


def baseline_of(sensor: Sensor) -> Baseline | None:
    if sensor.noise is None:
        return None
    return Baseline(sensor.intercept, sensor.slope, sensor.noise, sensor.wander)


def _update_incident(db: Session, asset: Asset) -> None:
    abnormal = [
        s for s in asset.sensors if s.state == "limit" or (s.state == "drift" and not s.muted)
    ]
    if not abnormal:
        return
    incident = db.scalar(
        select(Incident).where(Incident.asset_id == asset.id, Incident.status == "open")
    )
    moment = now()
    if incident is None:
        incident = Incident(asset_id=asset.id, symptoms=[], opened_at=moment, changed_at=moment)
        db.add(incident)
    symptoms = {item["kind"]: dict(item) for item in incident.symptoms}
    for sensor in abnormal:
        channel = TYPES[asset.model].channel(sensor.kind)
        if sensor.expected is None:  # no history yet, so only the limits can tell
            rises = channel.high is not None and sensor.value > channel.high
        else:
            rises = sensor.value > sensor.expected
        if sensor.kind not in symptoms:
            symptoms[sensor.kind] = {
                "kind": sensor.kind,
                "name": channel.name,
                "unit": channel.unit,
                "direction": "rises" if rises else "falls",
                "since": moment.isoformat(),
                "limit": False,
            }
            incident.changed_at = moment
        item = symptoms[sensor.kind]
        if sensor.state == "limit" and not item["limit"]:
            item["limit"] = incident.limit_breached = True
            incident.changed_at = moment
        item["value"] = round(sensor.value, 2)
        item["expected"] = None if sensor.expected is None else round(sensor.expected, 2)
    incident.symptoms = list(symptoms.values())


def _check_repairs(db: Session, asset: Asset, readings: int) -> None:
    """Close a repair once the machine has run normally for a while, or send it back."""
    order = db.scalar(
        select(WorkOrder).where(WorkOrder.asset_id == asset.id, WorkOrder.status == "checking")
    )
    if order is None or readings < CHECK_READINGS:
        return
    abnormal = [s for s in asset.sensors if s.state != "ok"]
    if abnormal:
        order.status, order.done_at = "assigned", None
        order.reopened += 1
        names = " and ".join(TYPES[asset.model].channel(s.kind).name.lower() for s in abnormal)
        text = f"Sent back: {names} still outside the normal range after the repair"
    else:
        order.status, order.closed_at = "closed", now()
        if order.incident:
            order.incident.status, order.incident.closed_at = "resolved", now()
        text = f"Closed: all readings normal for {readings} readings after the repair"
    db.add(LogEntry(work_order_id=order.id, author="Millwright", text=text))


def learn_baselines(db: Session, asset: Asset, until: datetime | None = None) -> None:
    """Learn what is normal from the last two weeks of this machine."""
    until = until or now()
    rows = db.execute(
        select(Rollup.sensor_id, Rollup.at, Rollup.count, Rollup.total, Rollup.squares)
        .where(
            Rollup.sensor_id.in_([s.id for s in asset.sensors]),
            Rollup.at >= until - HISTORY,
            Rollup.at < until,
            Rollup.count > 1,
        )
        .order_by(Rollup.at)
    ).all()
    series: dict[str, dict] = defaultdict(dict)
    for row in rows:
        mean = row.total / row.count
        variance = max(0.0, (row.squares - row.count * mean * mean) / (row.count - 1))
        series[row.sensor_id][row.at] = (mean, variance**0.5)
    loads = series[f"{asset.id}.load"]
    for sensor in asset.sensors:
        if sensor.kind == "load":
            continue
        shared = [at for at in series[sensor.id] if at in loads]
        if not shared:
            continue
        means, within = np.array([series[sensor.id][at] for at in shared]).T
        baseline = learn(np.array([loads[at][0] for at in shared]), means, within)
        if baseline is not None:
            sensor.intercept, sensor.slope = baseline.intercept, baseline.slope
            sensor.noise, sensor.wander = baseline.noise, baseline.wander
            sensor.learned_at = now()


def refresh_baselines(db: Session) -> int:
    """Learn again once a day, except on machines with a problem: a fault must not become normal."""
    due = select(Sensor.asset_id).where(
        Sensor.kind != "load",
        (Sensor.learned_at.is_(None)) | (Sensor.learned_at < now() - timedelta(days=1)),
    )
    troubled = select(Incident.asset_id).where(Incident.status == "open")
    assets = db.scalars(select(Asset).where(Asset.id.in_(due), Asset.id.not_in(troubled))).all()
    for asset in assets:
        learn_baselines(db, asset)
    db.commit()
    return len(assets)


def prune(db: Session) -> int:
    cutoff = now() - timedelta(hours=get_settings().raw_hours)
    removed = db.execute(delete(Reading).where(Reading.at < cutoff)).rowcount
    db.commit()
    return removed


def dismiss(db: Session, incident: Incident, reason: str) -> None:
    incident.status, incident.closed_at = "dismissed", now()
    incident.dismiss_reason = reason
    db.execute(
        update(Sensor)
        .where(Sensor.asset_id == incident.asset_id, Sensor.state != "ok")
        .values(muted=True)
    )


def history(db: Session, asset: Asset, hours: int) -> list[dict]:
    """Values of each sensor over time, with the range that was expected at that load."""
    since = now() - timedelta(hours=hours)
    step = max(1, round(hours / 24))  # at most about 290 points, each a multiple of 5 minutes
    # Works on both databases: the five-minute rows are few enough to group here.
    rows = db.execute(
        select(Rollup.sensor_id, Rollup.at, Rollup.count, Rollup.total, Rollup.low, Rollup.high)
        .where(Rollup.sensor_id.in_([s.id for s in asset.sensors]), Rollup.at >= since)
        .order_by(Rollup.at)
    ).all()
    width = step * BUCKET.total_seconds()
    grouped: dict[str, dict[float, list]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        grouped[row.sensor_id][row.at.timestamp() // width * width].append(row)
    loads = {
        moment: sum(r.total for r in group) / sum(r.count for r in group)
        for moment, group in grouped[f"{asset.id}.load"].items()
    }
    result = []
    for sensor in asset.sensors:
        baseline = baseline_of(sensor)
        points = []
        for moment, group in sorted(grouped[sensor.id].items()):
            point = {
                "at": datetime.fromtimestamp(moment, UTC),
                "value": sum(r.total for r in group) / sum(r.count for r in group),
                "low": min(r.low for r in group),
                "high": max(r.high for r in group),
                "expected_low": None,
                "expected_high": None,
            }
            if baseline and moment in loads:
                middle = baseline.expected(loads[moment])
                margin = 3 * (baseline.noise**2 + baseline.wander**2) ** 0.5
                point["expected_low"], point["expected_high"] = middle - margin, middle + margin
            points.append(point)
        result.append({"kind": sensor.kind, "points": points})
    return result


def last_reading(db: Session) -> datetime | None:
    return db.scalar(select(func.max(Sensor.seen_at)))
