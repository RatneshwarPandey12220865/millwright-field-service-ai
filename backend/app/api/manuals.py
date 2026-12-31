from fastapi import APIRouter, HTTPException

from app.catalog import TYPES
from app.deps import CurrentUser
from app.library import search, sections
from app.schemas import SectionOut

router = APIRouter(prefix="/api/manuals", tags=["manuals"])


@router.get("")
def list_manuals(_: CurrentUser) -> list[dict]:
    return [{"model": key, "name": machine.name} for key, machine in TYPES.items()]


@router.get("/search")
def find(q: str, _: CurrentUser, model: str | None = None) -> list[SectionOut]:
    if model is not None and model not in TYPES:
        raise HTTPException(404, "No such manual")
    return [SectionOut.model_validate(section) for section, _ in search(q, model, limit=8)]


@router.get("/{model}")
def read(model: str, _: CurrentUser) -> list[SectionOut]:
    if model not in TYPES:
        raise HTTPException(404, "No such manual")
    return [SectionOut.model_validate(section) for section in sections(model)]
