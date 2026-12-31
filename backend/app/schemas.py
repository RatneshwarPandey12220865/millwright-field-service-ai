from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, EmailStr, Field, FiniteFloat


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class MeOut(BaseModel):
    id: str
    name: str
    email: str
    role: str


class ReadingIn(BaseModel):
    sensor: str = Field(max_length=60)
    at: AwareDatetime
    value: FiniteFloat


class BatchIn(BaseModel):
    readings: list[ReadingIn] = Field(min_length=1, max_length=5000)


class IngestOut(BaseModel):
    stored: int
    repeated: int
    unknown_sensors: list[str]
    outside_time_window: int


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SensorOut(BaseModel):
    kind: str
    name: str
    unit: str
    decimals: int
    value: float | None
    state: str
    low: float | None
    high: float | None
    # The range to expect at the current load, or null while there is too little history
    normal_low: float | None
    normal_high: float | None
    seen_at: datetime | None


class AssetOut(BaseModel):
    id: str
    name: str
    site: str
    model: str
    model_name: str
    criticality: int
    online: bool
    state: Literal["ok", "drift", "limit"]
    incident_id: str | None
    work_order_id: int | None
    sensors: list[SensorOut]


class Point(BaseModel):
    at: datetime
    value: float
    low: float
    high: float
    expected_low: float | None
    expected_high: float | None


class SeriesOut(BaseModel):
    kind: str
    points: list[Point]


class IncidentOut(BaseModel):
    id: str
    asset_id: str
    asset_name: str
    status: str
    limit_breached: bool
    symptoms: list[dict]
    opened_at: datetime
    closed_at: datetime | None
    dismiss_reason: str | None
    diagnosis: dict | None
    diagnosed_at: datetime | None
    error: str | None
    model: str | None
    work_order_id: int | None


class DismissIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class LogOut(Out):
    at: datetime
    author: str
    text: str


class WorkOrderOut(BaseModel):
    id: int
    title: str
    asset_id: str
    asset_name: str
    site: str
    priority: int
    status: str
    due_at: datetime
    created_at: datetime
    closed_at: datetime | None
    technician: str | None
    technician_id: str | None
    hours: float


class WorkOrderDetail(WorkOrderOut):
    model: str
    skills: list[str]
    steps: list[dict]
    parts: list[str]
    log: list[LogOut]
    found: str | None
    report: str | None
    reopened: int
    incident: IncidentOut | None


class CandidateOut(BaseModel):
    id: str
    name: str
    site: str
    on_shift: bool
    skills: list[str]
    missing_skills: list[str]
    travel_minutes: int
    open_hours: float
    visits: int


class WorkOrderIn(BaseModel):
    asset_id: str
    title: str = Field(min_length=3, max_length=200)
    priority: int = Field(ge=1, le=4)
    skills: list[str] = Field(min_length=1)
    hours: float = Field(gt=0, le=40)
    steps: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(max_length=20)


class AssignIn(BaseModel):
    technician_id: str


class StepIn(BaseModel):
    done: bool


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class FinishIn(BaseModel):
    found: str
    report: str = Field(min_length=3, max_length=2000)


class SectionOut(Out):
    id: str
    model: str
    key: str
    title: str
    text: str
    is_fault: bool


class FaultIn(BaseModel):
    asset_id: str
    kind: str
