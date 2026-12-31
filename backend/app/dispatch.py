"""Work orders: from a diagnosis to a person, and to a repair that is confirmed by the readings."""

import math
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.graph import safety_step
from app.agent.model import Diagnosis
from app.library import get_section
from app.models import Asset, Incident, LogEntry, Site, User, WorkOrder, now

DUE_HOURS = {1: 4, 2: 24, 3: 72, 4: 168}
OPEN = ("planned", "assigned", "started")
ROAD_FACTOR, ROAD_SPEED = 1.3, 45  # detour compared to a straight line, km/h


def priority_of(asset: Asset, limit_breached: bool) -> int:
    """How much the machine matters, one level less urgent while no alarm limit is reached."""
    return asset.criticality if limit_breached else asset.criticality + 1


def plan(db: Session, incident: Incident, diagnosis: Diagnosis | None) -> WorkOrder:
    """Create the work order of an incident, or bring it up to date before work starts."""
    asset = incident.asset
    order = db.scalar(select(WorkOrder).where(WorkOrder.incident_id == incident.id))
    if order is None:
        order = WorkOrder(asset_id=asset.id, incident_id=incident.id, created_at=now())
        order.status = "planned"
        db.add(order)
    elif order.status not in ("planned", "assigned"):
        return order
    fault = get_section(diagnosis.fault) if diagnosis and diagnosis.fault else None
    order.title = fault.title if fault else "Unexplained readings, inspect the machine"
    order.priority = priority_of(asset, incident.limit_breached)
    order.due_at = order.created_at + timedelta(hours=DUE_HOURS[order.priority])
    steps = diagnosis.steps if diagnosis else ["Check the sensors", "Inspect the machine"]
    order.steps = [{"text": text, "done": False} for text in [safety_step(asset.model), *steps]]
    order.parts = diagnosis.parts if diagnosis else []
    order.skills = diagnosis.skills if diagnosis else ["mechanical"]
    order.hours = diagnosis.hours if diagnosis else 1
    db.flush()
    return order


@dataclass(frozen=True)
class Candidate:
    technician: User
    score: float
    missing_skills: list[str]
    travel_minutes: int
    open_hours: float
    visits: int


def travel_minutes(a: Site, b: Site) -> int:
    lat1, lon1, lat2, lon2 = map(math.radians, (a.latitude, a.longitude, b.latitude, b.longitude))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return round(2 * 6371 * math.asin(math.sqrt(h)) * ROAD_FACTOR / ROAD_SPEED * 60)


def candidates(db: Session, order: WorkOrder) -> list[Candidate]:
    """Technicians for this job, best first. Those without a needed skill come last."""
    people = db.scalars(select(User).where(User.role == "technician", User.active.is_(True))).all()
    sites = {site.id: site for site in db.scalars(select(Site))}
    workload = dict(
        db.execute(
            select(WorkOrder.technician_id, func.sum(WorkOrder.hours))
            .where(WorkOrder.status.in_(("assigned", "started")), WorkOrder.id != order.id)
            .group_by(WorkOrder.technician_id)
        ).all()
    )
    visits = dict(
        db.execute(
            select(WorkOrder.technician_id, func.count())
            .where(WorkOrder.asset_id == order.asset_id, WorkOrder.status == "closed")
            .group_by(WorkOrder.technician_id)
        ).all()
    )
    result = []
    for person in people:
        travel = travel_minutes(sites[person.site_id], sites[order.asset.site_id])
        hours = float(workload.get(person.id, 0))
        # Everything is counted in minutes until the work could begin. Knowing the machine is
        # worth half an hour, and an urgent job should not wait for the next shift.
        waiting = travel + hours * 60
        if not person.on_shift:
            waiting += 600 if order.priority == 1 else 240
        if visits.get(person.id):
            waiting -= 30
        missing = [skill for skill in order.skills if skill not in person.skills]
        result.append(Candidate(person, waiting, missing, travel, hours, visits.get(person.id, 0)))
    return sorted(result, key=lambda c: (len(c.missing_skills), c.score, c.technician.name))


def note(order: WorkOrder, author: str, text: str) -> None:
    order.log.append(LogEntry(author=author, text=text, at=now()))


class NotPossible(RuntimeError):
    """The work order is in a state that does not allow this. The message is for people."""


def _expect(order: WorkOrder, *statuses: str) -> None:
    if order.status not in statuses:
        raise NotPossible(f"This is not possible while the work order is {order.status}")


def assign(db: Session, order: WorkOrder, technician: User, author: str) -> None:
    _expect(order, "planned", "assigned")
    if technician.role != "technician" or not technician.active:
        raise NotPossible("This person is not a technician")
    missing = [skill for skill in order.skills if skill not in technician.skills]
    if missing:
        raise NotPossible(f"{technician.name} is not trained for {' and '.join(missing)}")
    order.technician_id, order.technician = technician.id, technician
    order.status, order.assigned_at = "assigned", now()
    note(order, author, f"Assigned to {technician.name}")


def start(order: WorkOrder, author: str) -> None:
    _expect(order, "assigned")
    order.status = "started"
    order.started_at = order.started_at or now()
    note(order, author, "Started work")


def tick(order: WorkOrder, index: int, done: bool) -> None:
    _expect(order, "started")
    if not 0 <= index < len(order.steps):
        raise NotPossible("There is no such step")
    order.steps = [
        {**step, "done": done} if i == index else step for i, step in enumerate(order.steps)
    ]


def finish(db: Session, order: WorkOrder, found: str, report: str, author: str) -> None:
    _expect(order, "started")
    if not order.steps[0]["done"]:
        raise NotPossible("Confirm the lock-out step before you finish the work")
    order.found, order.report, order.done_at = found, report, now()
    note(order, author, f"Finished work. {report}")
    # The repair is judged by the readings that follow it, not by the ones before.
    order.asset.repaired_at = order.done_at
    order.status = "checking"
