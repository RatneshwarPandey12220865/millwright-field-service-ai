"""What goes into a diagnosis and what has to come out, for any language model."""

import os
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Literal, Protocol

from pydantic import BaseModel, Field

from app.config import get_settings
from app.library import Section


@dataclass(frozen=True)
class Case:
    asset: str
    machine: str  # catalogue key
    symptoms: list[dict]  # name, direction, value, expected, unit, limit
    normal: list[str]  # names of the measurements that look normal
    past: list[str] = field(default_factory=list)  # earlier repairs on machines of this type


class Evidence(BaseModel):
    section: str = Field(description="Section ID, exactly as given")
    quote: str = Field(description="One sentence or list item copied word for word")


class RuledOut(BaseModel):
    section: str = Field(description="Section ID of another fault that was considered")
    reason: str = Field(description="One short sentence saying which reading speaks against it")


class Diagnosis(BaseModel):
    fault: str | None = Field(
        description="Section ID of the fault that fits best, or null if none explains the readings"
    )
    summary: str = Field(
        description="Two or three plain sentences for the technician: what is probably wrong and "
        "which readings point to it"
    )
    confidence: Literal["high", "medium", "low"]
    evidence: list[Evidence]
    ruled_out: list[RuledOut]
    steps: list[str] = Field(description="What to check and do, in order, without the lock-out")
    parts: list[str] = Field(description="Parts to bring, copied from the manual")
    skills: list[str]
    hours: float
    stop_machine: bool


@dataclass(frozen=True)
class Usage:
    model: str
    cost_usd: float = 0.0


class ModelUnavailable(RuntimeError):
    """No usable answer this time. Trying again later may help."""


class Diagnoser(Protocol):
    name: str

    def diagnose(
        self, case: Case, sections: list[Section], feedback: list[str]
    ) -> tuple[Diagnosis, Usage]: ...


def provider_name() -> str:
    settings = get_settings()
    if settings.llm_provider != "auto":
        return settings.llm_provider
    credential = os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")
    return "claude" if credential else "offline"


@lru_cache
def get_diagnoser() -> Diagnoser:
    if provider_name() == "claude":
        from app.agent.claude import ClaudeDiagnoser

        return ClaudeDiagnoser()
    from app.agent.offline import OfflineDiagnoser

    return OfflineDiagnoser()
