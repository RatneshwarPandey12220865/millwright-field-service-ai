import json
from pathlib import Path
from statistics import median

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.deps import CurrentUser, Db
from app.models import Incident, WorkOrder

router = APIRouter(prefix="/api/performance", tags=["performance"])
RESULTS = Path(__file__).parents[1] / "evals" / "results"


def _hours(start, end) -> float:
    return (end - start).total_seconds() / 3600


@router.get("")
def performance(db: Db, _: CurrentUser) -> dict:
    query = select(WorkOrder).where(WorkOrder.status == "closed")
    closed = db.scalars(query.options(joinedload(WorkOrder.incident))).all()
    incidents = db.scalars(select(Incident).where(Incident.status != "dismissed")).all()
    judged = [o for o in closed if o.incident and o.incident.diagnosis and o.found]
    agreed = [o for o in judged if o.incident.diagnosis["fault"] == o.found]
    timed = [o for o in closed if o.done_at]

    def share(part: int, whole: int) -> dict:
        return {"count": part, "of": whole}

    def evaluation(name: str) -> dict | None:
        file = RESULTS / f"{name}.json"
        return json.loads(file.read_text(encoding="utf-8")) if file.exists() else None

    return {
        "on_time": share(sum(o.done_at <= o.due_at for o in timed), len(timed)),
        "first_visit": share(sum(o.reopened == 0 for o in closed), len(closed)),
        "diagnosis_right": share(len(agreed), len(judged)),
        "before_limit": share(sum(not i.limit_breached for i in incidents), len(incidents)),
        "hours_to_repair": median([_hours(o.created_at, o.done_at) for o in timed] or [0]),
        "evaluations": {"detection": evaluation("detection"), "diagnosis": evaluation("diagnosis")},
    }
