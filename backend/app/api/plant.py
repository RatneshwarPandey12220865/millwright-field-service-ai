"""Readings in, machines and their history out."""

from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import monitoring
from app.catalog import TYPES
from app.deps import CurrentUser, Db, gateway
from app.models import Asset, Incident, WorkOrder, now
from app.monitoring import Sample, baseline_of
from app.schemas import AssetOut, BatchIn, IngestOut, SensorOut, SeriesOut

router = APIRouter(prefix="/api", tags=["plant"])
OFFLINE_AFTER = timedelta(minutes=3)
RANK = {"ok": 0, "drift": 1, "limit": 2}


@router.post("/readings", status_code=202, dependencies=[Depends(gateway)])
def receive(body: BatchIn, db: Db) -> IngestOut:
    samples = [Sample(item.sensor, item.at, item.value) for item in body.readings]
    return IngestOut(**monitoring.ingest(db, samples))


def describe(asset: Asset, incident_id: str | None, order_id: int | None) -> AssetOut:
    machine = TYPES[asset.model]
    load = next((s.value for s in asset.sensors if s.kind == "load"), None)
    sensors = []
    for sensor in asset.sensors:
        channel, baseline = machine.channel(sensor.kind), baseline_of(sensor)
        normal = (None, None)
        if baseline and load is not None:
            margin = 3 * (baseline.noise**2 + baseline.wander**2) ** 0.5
            middle = baseline.expected(load)
            normal = (middle - margin, middle + margin)
        sensors.append(
            SensorOut(
                kind=sensor.kind,
                name=channel.name,
                unit=channel.unit,
                decimals=channel.decimals,
                value=sensor.value,
                state=sensor.state,
                low=channel.low,
                high=channel.high,
                normal_low=normal[0],
                normal_high=normal[1],
                seen_at=sensor.seen_at,
            )
        )
    latest = max((s.seen_at for s in asset.sensors if s.seen_at), default=None)
    return AssetOut(
        id=asset.id,
        name=asset.name,
        site=asset.site.name,
        model=asset.model,
        model_name=machine.name,
        criticality=asset.criticality,
        online=latest is not None and latest > now() - OFFLINE_AFTER,
        state=max((s.state for s in asset.sensors), key=RANK.__getitem__, default="ok"),
        incident_id=incident_id,
        work_order_id=order_id,
        sensors=sensors,
    )


def _open_work(db, asset_ids: list[str]) -> dict[str, tuple[str, int | None]]:
    rows = db.execute(
        select(Incident.asset_id, Incident.id, WorkOrder.id)
        .outerjoin(WorkOrder, WorkOrder.incident_id == Incident.id)
        .where(Incident.status == "open", Incident.asset_id.in_(asset_ids))
    )
    return {asset_id: (incident_id, order_id) for asset_id, incident_id, order_id in rows}


@router.get("/assets")
def list_assets(db: Db, _: CurrentUser) -> list[AssetOut]:
    query = select(Asset).options(selectinload(Asset.sensors)).order_by(Asset.site_id, Asset.id)
    assets = db.scalars(query).all()
    work = _open_work(db, [asset.id for asset in assets])
    return [describe(asset, *work.get(asset.id, (None, None))) for asset in assets]


def _asset(db, asset_id: str) -> Asset:
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(404, "No such machine")
    return asset


@router.get("/assets/{asset_id}")
def get_asset(asset_id: str, db: Db, _: CurrentUser) -> AssetOut:
    asset = _asset(db, asset_id)
    return describe(asset, *_open_work(db, [asset_id]).get(asset_id, (None, None)))


@router.get("/assets/{asset_id}/history")
def get_history(
    asset_id: str, db: Db, _: CurrentUser, hours: Literal["6", "24", "72", "336"] = "24"
) -> list[SeriesOut]:
    return monitoring.history(db, _asset(db, asset_id), int(hours))
