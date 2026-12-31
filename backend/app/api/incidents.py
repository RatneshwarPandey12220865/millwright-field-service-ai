from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, Db, Planner
from app.dispatch import note
from app.models import Incident
from app.monitoring import dismiss
from app.schemas import DismissIn, IncidentOut

router = APIRouter(prefix="/api/incidents", tags=["incidents"])


def describe(incident: Incident) -> IncidentOut:
    return IncidentOut(
        id=incident.id,
        asset_id=incident.asset_id,
        asset_name=incident.asset.name,
        status=incident.status,
        limit_breached=incident.limit_breached,
        symptoms=incident.symptoms,
        opened_at=incident.opened_at,
        closed_at=incident.closed_at,
        dismiss_reason=incident.dismiss_reason,
        diagnosis=incident.diagnosis,
        diagnosed_at=incident.diagnosed_at,
        error=incident.error,
        model=incident.model,
        work_order_id=incident.work_order.id if incident.work_order else None,
    )


@router.get("")
def list_incidents(
    db: Db, _: CurrentUser, asset_id: str | None = None, status: str | None = None
) -> list[IncidentOut]:
    query = select(Incident).options(selectinload(Incident.work_order))
    if asset_id:
        query = query.where(Incident.asset_id == asset_id)
    if status:
        query = query.where(Incident.status == status)
    return [describe(i) for i in db.scalars(query.order_by(Incident.opened_at.desc()).limit(50))]


@router.post("/{incident_id}/dismiss")
def dismiss_incident(incident_id: str, body: DismissIn, db: Db, user: Planner) -> IncidentOut:
    incident = db.get(Incident, incident_id, with_for_update={"of": Incident})
    if incident is None:
        raise HTTPException(404, "No such incident")
    if incident.status != "open":
        raise HTTPException(409, "This incident is already closed")
    if any(sensor.state == "limit" for sensor in incident.asset.sensors):
        raise HTTPException(409, "A reading is beyond its alarm limit, so this cannot be dismissed")
    order = incident.work_order
    if order and order.status not in ("planned", "assigned"):
        raise HTTPException(409, "Work on this incident has already started")
    dismiss(db, incident, body.reason)
    if order:
        order.status = "cancelled"
        note(order, user.name, f"Cancelled, the incident was dismissed: {body.reason}")
    db.commit()
    return describe(incident)
