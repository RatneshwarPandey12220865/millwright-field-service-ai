from datetime import UTC, date, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def new_id() -> str:
    return uuid4().hex


def now() -> datetime:
    return datetime.now(UTC)


class UtcDateTime(TypeDecorator):
    """SQLite drops the timezone; put UTC back when reading."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


class Site(Base):
    __tablename__ = "sites"

    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))  # planner or technician
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Technicians only
    skills: Mapped[list] = mapped_column(JSON, default=list)
    site_id: Mapped[str | None] = mapped_column(ForeignKey("sites.id"))
    on_shift: Mapped[bool] = mapped_column(Boolean, default=True)


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[str] = mapped_column(String(20), primary_key=True)  # the tag on the machine
    name: Mapped[str] = mapped_column(String(120))
    site_id: Mapped[str] = mapped_column(ForeignKey("sites.id"))
    model: Mapped[str] = mapped_column(String(40))  # key in the catalogue
    criticality: Mapped[int] = mapped_column(Integer)  # 1 stops production, 3 can wait
    installed_on: Mapped[date] = mapped_column(Date)
    # The detector ignores readings from before the last repair.
    repaired_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    site: Mapped[Site] = relationship(lazy="joined")
    sensors: Mapped[list["Sensor"]] = relationship(
        order_by="Sensor.position", back_populates="asset"
    )


class Sensor(Base):
    __tablename__ = "sensors"
    __table_args__ = (UniqueConstraint("asset_id", "kind"),)

    id: Mapped[str] = mapped_column(String(60), primary_key=True)  # P-101.vibration
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(30))
    position: Mapped[int] = mapped_column(Integer)
    # What is normal: value = intercept + slope * load. Learned from the machine's own history.
    intercept: Mapped[float | None] = mapped_column(Float)
    slope: Mapped[float | None] = mapped_column(Float)
    noise: Mapped[float | None] = mapped_column(Float)  # scatter from one reading to the next
    wander: Mapped[float | None] = mapped_column(Float)  # slow scatter, for example the weather
    learned_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    # Latest assessment
    value: Mapped[float | None] = mapped_column(Float)
    expected: Mapped[float | None] = mapped_column(Float)
    score: Mapped[float | None] = mapped_column(Float)
    state: Mapped[str] = mapped_column(String(10), default="ok")  # ok, drift or limit
    seen_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    # A dismissed deviation stays quiet until the sensor has been normal again.
    muted: Mapped[bool] = mapped_column(Boolean, default=False)

    asset: Mapped[Asset] = relationship(back_populates="sensors")


class Reading(Base):
    __tablename__ = "readings"

    sensor_id: Mapped[str] = mapped_column(
        ForeignKey("sensors.id", ondelete="CASCADE"), primary_key=True
    )
    at: Mapped[datetime] = mapped_column(UtcDateTime, primary_key=True, index=True)
    value: Mapped[float] = mapped_column(Float)


class Rollup(Base):
    """Five minutes of one sensor. Kept for good, while raw readings are deleted."""

    __tablename__ = "rollups"

    sensor_id: Mapped[str] = mapped_column(
        ForeignKey("sensors.id", ondelete="CASCADE"), primary_key=True
    )
    at: Mapped[datetime] = mapped_column(UtcDateTime, primary_key=True)
    count: Mapped[int] = mapped_column(Integer)
    total: Mapped[float] = mapped_column(Float)
    squares: Mapped[float] = mapped_column(Float)
    low: Mapped[float] = mapped_column(Float)
    high: Mapped[float] = mapped_column(Float)


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), index=True)
    # open, dismissed, resolved
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    limit_breached: Mapped[bool] = mapped_column(Boolean, default=False)
    symptoms: Mapped[list] = mapped_column(JSON, default=list)
    opened_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    changed_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    dismiss_reason: Mapped[str | None] = mapped_column(Text)
    # Diagnosis
    diagnosis: Mapped[dict | None] = mapped_column(JSON)
    diagnosed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    claimed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(String(60))
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)

    asset: Mapped[Asset] = relationship(lazy="joined")
    work_order: Mapped["WorkOrder | None"] = relationship(back_populates="incident")


class WorkOrder(Base):
    __tablename__ = "work_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), index=True)
    incident_id: Mapped[str | None] = mapped_column(ForeignKey("incidents.id"), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    priority: Mapped[int] = mapped_column(Integer)  # 1 is most urgent, 4 least
    # planned, assigned, started, checking, closed, cancelled
    status: Mapped[str] = mapped_column(String(20), default="planned", index=True)
    skills: Mapped[list] = mapped_column(JSON, default=list)
    steps: Mapped[list] = mapped_column(JSON, default=list)
    parts: Mapped[list] = mapped_column(JSON, default=list)
    hours: Mapped[float] = mapped_column(Float, default=1.0)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    due_at: Mapped[datetime] = mapped_column(UtcDateTime)
    technician_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    assigned_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    done_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    closed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    # What the technician found: a fault from the manual, or "other"
    found: Mapped[str | None] = mapped_column(String(80))
    report: Mapped[str | None] = mapped_column(Text)
    reopened: Mapped[int] = mapped_column(Integer, default=0)

    asset: Mapped[Asset] = relationship(lazy="joined")
    technician: Mapped[User | None] = relationship(lazy="joined")
    incident: Mapped[Incident | None] = relationship(back_populates="work_order")
    log: Mapped[list["LogEntry"]] = relationship(order_by="LogEntry.at", lazy="selectin")


class LogEntry(Base):
    __tablename__ = "work_log"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    work_order_id: Mapped[int] = mapped_column(
        ForeignKey("work_orders.id", ondelete="CASCADE"), index=True
    )
    at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    author: Mapped[str] = mapped_column(String(120))
    text: Mapped[str] = mapped_column(Text)


class Fault(Base):
    """A fault acted out by the simulator. Demo only."""

    __tablename__ = "simulated_faults"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(40))
    started_at: Mapped[datetime] = mapped_column(UtcDateTime, default=now)
    ramp_seconds: Mapped[int] = mapped_column(Integer, default=90)
    ended_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
