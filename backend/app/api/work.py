from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, select

from app import dispatch
from app.agent.graph import safety_step
from app.api import demo, incidents
from app.catalog import SKILLS
from app.deps import CurrentUser, Db, Planner
from app.library import get_section
from app.models import Asset, Site, User, WorkOrder, now
from app.schemas import (
    AssignIn,
    CandidateOut,
    FinishIn,
    LogOut,
    NoteIn,
    StepIn,
    WorkOrderDetail,
    WorkOrderIn,
    WorkOrderOut,
)

router = APIRouter(prefix="/api/work-orders", tags=["work orders"])


def _summary(order: WorkOrder) -> dict:
    return {
        "id": order.id,
        "title": order.title,
        "asset_id": order.asset_id,
        "asset_name": order.asset.name,
        "site": order.asset.site.name,
        "priority": order.priority,
        "status": order.status,
        "due_at": order.due_at,
        "created_at": order.created_at,
        "closed_at": order.closed_at,
        "technician": order.technician.name if order.technician else None,
        "technician_id": order.technician_id,
        "hours": order.hours,
    }


def _detail(order: WorkOrder) -> WorkOrderDetail:
    return WorkOrderDetail(
        **_summary(order),
        model=order.asset.model,
        skills=order.skills,
        steps=order.steps,
        parts=order.parts,
        log=[LogOut.model_validate(entry) for entry in order.log],
        found=order.found,
        report=order.report,
        reopened=order.reopened,
        incident=incidents.describe(order.incident) if order.incident else None,
    )


def _find(order_id: int, db: Db) -> WorkOrder:
    order = db.scalar(
        select(WorkOrder).where(WorkOrder.id == order_id).with_for_update(of=WorkOrder)
    )
    if order is None:
        raise HTTPException(404, "No such work order")
    return order


Order = Annotated[WorkOrder, Depends(_find)]


def _mine(order: Order, user: CurrentUser) -> WorkOrder:
    """The order, if this user may work on it: the assigned technician or a planner."""
    if user.role != "planner" and order.technician_id != user.id:
        raise HTTPException(403, "This work order is assigned to someone else")
    return order


Mine = Annotated[WorkOrder, Depends(_mine)]


@router.get("")
def list_orders(
    db: Db, user: CurrentUser, mine: bool = False, closed: bool = False
) -> list[WorkOrderOut]:
    done = WorkOrder.status.in_(("closed", "cancelled"))
    query = select(WorkOrder).where(done if closed else ~done)
    if mine:
        query = query.where(WorkOrder.technician_id == user.id)
    if closed:
        query = query.order_by(WorkOrder.created_at.desc()).limit(50)
    else:
        started = case((WorkOrder.status == "started", 0), else_=1)
        query = query.order_by(started, WorkOrder.priority, WorkOrder.due_at)
    return [WorkOrderOut(**_summary(order)) for order in db.scalars(query)]


@router.post("", status_code=201)
def create(body: WorkOrderIn, db: Db, user: Planner) -> WorkOrderDetail:
    asset = db.get(Asset, body.asset_id)
    if asset is None:
        raise HTTPException(422, "No such machine")
    if unknown := set(body.skills) - set(SKILLS):
        raise HTTPException(422, f"No such skill: {', '.join(sorted(unknown))}")
    created = now()
    order = WorkOrder(
        asset_id=asset.id,
        title=body.title,
        priority=body.priority,
        status="planned",
        skills=body.skills,
        steps=[{"text": t, "done": False} for t in [safety_step(asset.model), *body.steps]],
        parts=[],
        hours=body.hours,
        created_at=created,
        due_at=created + timedelta(hours=dispatch.DUE_HOURS[body.priority]),
    )
    db.add(order)
    db.flush()
    dispatch.note(order, user.name, "Created by hand")
    db.commit()
    db.refresh(order)
    return _detail(order)


@router.get("/{order_id}")
def get_order(order: Order, _: CurrentUser) -> WorkOrderDetail:
    return _detail(order)


@router.get("/{order_id}/candidates")
def get_candidates(order: Order, db: Db, _: Planner) -> list[CandidateOut]:
    sites = {site.id: site.name for site in db.scalars(select(Site))}
    return [
        CandidateOut(
            id=c.technician.id,
            name=c.technician.name,
            site=sites[c.technician.site_id],
            on_shift=c.technician.on_shift,
            skills=c.technician.skills,
            missing_skills=c.missing_skills,
            travel_minutes=c.travel_minutes,
            open_hours=c.open_hours,
            visits=c.visits,
        )
        for c in dispatch.candidates(db, order)
    ]


def _done(db: Db, order: WorkOrder) -> WorkOrderDetail:
    db.commit()
    return _detail(order)


@router.post("/{order_id}/assign")
def assign(order: Order, body: AssignIn, db: Db, user: Planner) -> WorkOrderDetail:
    technician = db.get(User, body.technician_id)
    if technician is None:
        raise HTTPException(422, "No such technician")
    dispatch.assign(db, order, technician, user.name)
    return _done(db, order)


@router.post("/{order_id}/start")
def start(order: Mine, db: Db, user: CurrentUser) -> WorkOrderDetail:
    dispatch.start(order, user.name)
    return _done(db, order)


@router.put("/{order_id}/steps/{index}")
def set_step(order: Mine, index: int, body: StepIn, db: Db) -> WorkOrderDetail:
    dispatch.tick(order, index, body.done)
    return _done(db, order)


@router.post("/{order_id}/notes")
def add_note(order: Mine, body: NoteIn, db: Db, user: CurrentUser) -> WorkOrderDetail:
    dispatch.note(order, user.name, body.text.strip())
    return _done(db, order)


@router.post("/{order_id}/finish")
def finish(order: Mine, body: FinishIn, db: Db, user: CurrentUser) -> WorkOrderDetail:
    section = get_section(body.found)
    known = section and section.is_fault and section.model == order.asset.model
    if body.found != "other" and not known:
        raise HTTPException(422, "Choose a fault from this machine's manual, or other")
    dispatch.finish(order, body.found, body.report.strip(), user.name)
    demo.repair(db, order.asset, body.found)
    return _done(db, order)
