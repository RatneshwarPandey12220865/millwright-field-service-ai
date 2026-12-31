"""Controls for the simulated machines. Not available in production."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.catalog import TYPES
from app.config import get_settings
from app.deps import Db, Planner, gateway
from app.models import Asset, Fault, now
from app.schemas import FaultIn


def _demo_only() -> None:
    if get_settings().environment == "production":
        raise HTTPException(404)


router = APIRouter(prefix="/api/demo", tags=["demo"], dependencies=[Depends(_demo_only)])


def repair(db: Session, asset: Asset, found: str) -> None:
    """End the simulated fault, but only if the technician found the right one. Otherwise the
    readings stay abnormal and the work order comes back."""
    db.execute(
        update(Fault)
        .where(
            Fault.asset_id == asset.id,
            Fault.ended_at.is_(None),
            Fault.kind == found.removeprefix(f"{asset.model}#"),
        )
        .values(ended_at=now())
    )


@router.get("/machines", dependencies=[Depends(gateway)])
def machines(db: Db) -> list[dict]:
    """What the simulator has to act out right now."""
    faults: dict[str, dict[str, float]] = {}
    for fault in db.scalars(select(Fault).where(Fault.ended_at.is_(None))):
        age = (now() - fault.started_at).total_seconds()
        faults.setdefault(fault.asset_id, {})[fault.kind] = min(1.0, age / fault.ramp_seconds)
    return [
        {"id": asset.id, "model": asset.model, "faults": faults.get(asset.id, {})}
        for asset in db.scalars(select(Asset).order_by(Asset.id))
    ]


@router.post("/faults", status_code=201)
def begin(body: FaultIn, db: Db, _: Planner) -> dict:
    asset = db.get(Asset, body.asset_id)
    if asset is None or body.kind not in TYPES[asset.model].faults:
        raise HTTPException(422, "No such machine or fault")
    running = select(Fault.id).where(Fault.asset_id == asset.id, Fault.ended_at.is_(None))
    if db.scalar(running):
        raise HTTPException(409, "This machine already has a simulated fault")
    db.add(Fault(asset_id=asset.id, kind=body.kind))
    db.commit()
    return {"asset_id": asset.id, "kind": body.kind}
