from datetime import timedelta

import pytest
from sqlalchemy import select

from app import worker
from app.agent import graph
from app.agent.model import Case, Evidence, ModelUnavailable, Usage
from app.agent.offline import OfflineDiagnoser
from app.models import Incident, WorkOrder, now


def symptom(name, direction, limit=False):
    values = {"value": 5, "expected": 2, "unit": "mm/s"}
    return {"kind": name, "name": name, "direction": direction, "limit": limit, **values}


BEARING = Case(
    "P-1 Test machine",
    "cp40",
    [symptom("Vibration", "rises"), symptom("Bearing temperature", "rises")],
    ["Discharge pressure", "Motor current"],
)


class Scripted(OfflineDiagnoser):
    """Gives the offline answer after changing it, once per call."""

    def __init__(self, *changes):
        self.changes, self.feedback = list(changes), []

    def diagnose(self, case, sections, feedback):
        self.feedback.append(feedback)
        diagnosis, _ = super().diagnose(case, sections, [])
        change = self.changes.pop(0) if self.changes else {}
        return diagnosis.model_copy(update=change), Usage("scripted", 0.01)


def test_names_the_fault_with_quotes_from_the_manual():
    outcome = graph.diagnose(BEARING, OfflineDiagnoser())
    assert outcome.diagnosis.fault == "cp40#bearing-wear"
    assert Evidence(section="cp40#bearing-wear", quote="Vibration rises") in (
        outcome.diagnosis.evidence
    )


def test_readings_that_fit_nothing_are_not_forced_into_a_fault():
    case = Case("P-1", "cp40", [symptom("Discharge pressure", "rises")], ["Vibration"])
    diagnosis = graph.diagnose(case, OfflineDiagnoser()).diagnosis
    assert diagnosis.fault is None
    assert diagnosis.steps


@pytest.mark.parametrize(
    ("change", "objection"),
    [
        ({"fault": "cp40#gremlins"}, "is not one of the fault sections"),
        ({"evidence": []}, "quotes no evidence"),
        ({"evidence": [Evidence(section="cp40#cavitation", quote="Paint peels")]}, "is not in"),
        ({"parts": ["Bearing set CP40-BRG-9"]}, "is not a part from the manual"),
        ({"skills": ["wizardry"]}, "is not a known skill"),
    ],
)
def test_an_invented_detail_is_sent_back_once(change, objection):
    diagnoser = Scripted(change)
    outcome = graph.diagnose(BEARING, diagnoser)
    assert objection in diagnoser.feedback[1][0]
    assert outcome.diagnosis.fault == "cp40#bearing-wear"
    assert outcome.cost_usd == pytest.approx(0.02)

    with pytest.raises(ModelUnavailable, match="did not pass the check"):
        graph.diagnose(BEARING, Scripted(change, change))


def test_the_incident_gets_a_work_order_even_when_the_model_fails(db, machine, monkeypatch):
    def fail(_case):
        raise ModelUnavailable("offline")

    monkeypatch.setattr(worker, "diagnose", fail)
    machine.run(db, bearing_wear=0.5)
    for _ in range(worker.ATTEMPTS):
        assert db.scalar(select(WorkOrder)) is None
        assert worker.diagnose_next()
        assert not worker.diagnose_next()  # the next attempt waits
        db.expire_all()
        incident = db.scalar(select(Incident))
        if incident.claimed_at:
            incident.claimed_at = now() - timedelta(minutes=5)
            db.commit()
    order = db.scalar(select(WorkOrder))
    assert order.title == "Unexplained readings, inspect the machine"
    assert not worker.diagnose_next()


def test_two_workers_never_take_the_same_incident(db, machine):
    machine.run(db, bearing_wear=0.5)
    assert worker._claim(db) is not None
    assert worker._claim(db) is None
