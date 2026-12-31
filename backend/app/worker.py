"""Background work: diagnoses, daily learning, and deleting old raw readings.

The incidents table is the queue. A worker claims an incident with one UPDATE that only succeeds if
nobody else holds it, so several workers can run, and a claim that is not finished expires.
"""

import logging
import time
from datetime import timedelta

from sqlalchemy import or_, select, update

from app.agent.graph import Outcome, diagnose
from app.agent.model import Case, ModelUnavailable
from app.catalog import TYPES
from app.config import get_settings
from app.db import session
from app.dispatch import note, plan
from app.library import get_section
from app.models import Incident, WorkOrder, now
from app.monitoring import prune, refresh_baselines

log = logging.getLogger(__name__)
CLAIM = timedelta(minutes=2)
ATTEMPTS = 3


def build_case(db, incident: Incident) -> Case:
    asset = incident.asset
    abnormal = {item["kind"] for item in incident.symptoms}
    earlier = db.scalars(
        select(WorkOrder)
        .where(WorkOrder.status == "closed", WorkOrder.found.like(f"{asset.model}#%"))
        .order_by(WorkOrder.closed_at.desc())
        .limit(5)
    )
    return Case(
        asset=f"{asset.id} {asset.name}",
        machine=asset.model,
        symptoms=incident.symptoms,
        normal=[
            channel.name
            for channel in TYPES[asset.model].channels
            if channel.kind != "load" and channel.kind not in abnormal
        ],
        past=[
            f"{order.asset_id}: {get_section(order.found).title}. {order.report}"
            for order in earlier
        ],
    )


def _claim(db) -> Incident | None:
    settled = now() - timedelta(seconds=get_settings().settle_seconds)
    busy = select(WorkOrder.incident_id).where(
        WorkOrder.incident_id.is_not(None), WorkOrder.status.not_in(("planned", "assigned"))
    )
    free = or_(Incident.claimed_at.is_(None), Incident.claimed_at < now() - CLAIM)
    query = (
        select(Incident.id)
        .where(
            Incident.status == "open",
            # New symptoms after the last diagnosis make it worth another look.
            or_(Incident.diagnosed_at.is_(None), Incident.changed_at > Incident.diagnosed_at),
            Incident.changed_at <= settled,
            Incident.attempts < ATTEMPTS,
            Incident.id.not_in(busy),
            free,
        )
        .order_by(Incident.limit_breached.desc(), Incident.opened_at)
    )
    for incident_id in db.scalars(query).all():
        taken = db.execute(
            update(Incident).where(Incident.id == incident_id, free).values(claimed_at=now())
        )
        db.commit()
        if taken.rowcount:
            return db.get(Incident, incident_id, populate_existing=True)
    return None


def _apply(db, incident: Incident, started_at, outcome: Outcome | None) -> None:
    before = incident.diagnosis
    incident.diagnosed_at, incident.claimed_at = started_at, None
    if outcome:
        incident.diagnosis = outcome.diagnosis.model_dump()
        incident.model = outcome.model
        incident.cost_usd += outcome.cost_usd
        incident.error, incident.attempts = None, 0
    order = plan(db, incident, outcome.diagnosis if outcome else None)
    if before and incident.diagnosis and before["fault"] != incident.diagnosis["fault"]:
        note(order, "Millwright", f"New readings changed the diagnosis to: {order.title}")


def diagnose_next() -> bool:
    """Diagnose one incident. Returns False when there is nothing to do."""
    with session() as db:
        started_at = now()
        incident = _claim(db)
        if incident is None:
            return False
        try:
            outcome = diagnose(build_case(db, incident))
        except ModelUnavailable as error:
            incident.attempts += 1
            incident.error = str(error)[:500]
            log.warning("Diagnosis of %s failed: %s", incident.asset_id, error)
            if incident.attempts >= ATTEMPTS:
                # A person has to look at the machine even when the model cannot.
                _apply(db, incident, started_at, None)
            db.commit()  # the claim stays, so the next attempt waits until it expires
            return True
        _apply(db, incident, started_at, outcome)
        db.commit()
        return True


def maintain() -> None:
    with session() as db:
        learned, removed = refresh_baselines(db), prune(db)
    if learned or removed:
        log.info("Learned %s machines again, deleted %s old readings", learned, removed)


def run(stopping=lambda: False) -> None:
    next_maintenance = 0.0
    while not stopping():
        try:
            if time.monotonic() >= next_maintenance:
                maintain()
                next_maintenance = time.monotonic() + 600
            if not diagnose_next():
                time.sleep(2)
        except Exception:
            log.exception("The worker hit an unexpected problem and carries on")
            time.sleep(5)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    log.info("Worker is ready")
    run()
