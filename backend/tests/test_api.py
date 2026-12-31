import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import worker
from app.api.demo import repair
from app.config import get_settings
from app.main import app
from app.models import Incident, User, WorkOrder
from app.security import hash_password

HASH = hash_password("secret-word")


@pytest.fixture
def sign_in(db, plant):
    for user in db.scalars(select(User)):
        user.password_hash = HASH
    db.commit()

    def sign_in(name):
        client = TestClient(app)
        body = {"email": f"{name}@plant.example", "password": "secret-word"}
        assert client.post("/api/auth/login", json=body).status_code == 200
        return client

    return sign_in


@pytest.fixture
def order(db, machine):
    machine.run(db)
    machine.run(db, bearing_wear=1.0)
    worker.diagnose_next()
    return db.scalar(select(WorkOrder.id))


def test_everything_needs_a_sign_in(plant):
    client = TestClient(app)
    for path in ("assets", "assets/P-1", "incidents", "work-orders", "manuals", "performance"):
        assert client.get(f"/api/{path}").status_code == 401


def test_readings_need_the_gateway_key(plant):
    client = TestClient(app)
    body = {"readings": [{"sensor": "P-1.load", "at": "2026-01-01T00:00:00Z", "value": 1}]}
    assert client.post("/api/readings", json=body).status_code == 401
    headers = {"x-ingest-key": get_settings().ingest_key}
    assert client.post("/api/readings", json=body, headers=headers).status_code == 202
    body["readings"][0]["at"] = "2026-01-01T00:00:00"  # no timezone, so no one knows when it was
    assert client.post("/api/readings", json=body, headers=headers).status_code == 422


def test_overview_shows_state_and_normal_range(sign_in, order):
    pump = sign_in("near").get("/api/assets").json()[0]
    vibration = next(s for s in pump["sensors"] if s["kind"] == "vibration")
    assert pump["state"] == vibration["state"] == "limit"
    assert vibration["normal_high"] < vibration["high"] < vibration["value"]
    assert pump["work_order_id"] == order


def test_history_has_the_expected_range(sign_in, order):
    series = sign_in("near").get("/api/assets/P-1/history?hours=6").json()
    points = next(s for s in series if s["kind"] == "vibration")["points"]
    assert points[0]["expected_low"] < points[0]["value"] < points[0]["expected_high"]
    assert points[-1]["value"] > points[-1]["expected_high"]


def test_candidates_are_ranked_and_untrained_people_are_refused(sign_in, order):
    noor = sign_in("noor")
    found = noor.get(f"/api/work-orders/{order}/candidates").json()
    assert [c["name"] for c in found] == ["Near", "Far", "Chills"]
    assert found[2]["missing_skills"] == ["mechanical", "vibration"]
    answer = noor.post(f"/api/work-orders/{order}/assign", json={"technician_id": "chills"})
    assert answer.status_code == 409
    assert "not trained" in answer.json()["detail"]


def test_only_planners_assign_and_only_the_assigned_person_works(sign_in, order):
    path = f"/api/work-orders/{order}"
    near, far, noor = sign_in("near"), sign_in("far"), sign_in("noor")
    assert near.post(f"{path}/assign", json={"technician_id": "near"}).status_code == 403
    noor.post(f"{path}/assign", json={"technician_id": "near"})
    assert far.post(f"{path}/start").status_code == 403
    assert near.post(f"{path}/start").json()["status"] == "started"
    assert [o["id"] for o in near.get("/api/work-orders?mine=true").json()] == [order]
    assert far.get("/api/work-orders?mine=true").json() == []


def do_repair(client, order):
    path, report = f"/api/work-orders/{order}", {"found": "cp40#bearing-wear", "report": "New ones"}
    client.post(f"{path}/start")
    blocked = client.post(f"{path}/finish", json=report)
    if blocked.status_code == 409:  # the lock-out step comes first
        assert "lock-out" in blocked.json()["detail"]
        client.put(f"{path}/steps/0", json={"done": True})
        blocked = client.post(f"{path}/finish", json=report)
    assert blocked.json()["status"] == "checking"


def test_a_repair_is_closed_by_the_readings(sign_in, order, db, machine):
    noor = sign_in("noor")
    noor.post(f"/api/work-orders/{order}/assign", json={"technician_id": "near"})
    do_repair(sign_in("near"), order)
    db.expire_all()
    machine.run(db, 10)
    assert noor.get(f"/api/work-orders/{order}").json()["status"] == "checking"
    machine.run(db, 30)
    done = noor.get(f"/api/work-orders/{order}").json()
    assert (done["status"], done["incident"]["status"]) == ("closed", "resolved")
    result = noor.get("/api/performance").json()
    assert result["diagnosis_right"] == {"count": 1, "of": 1}


def test_a_repair_that_did_not_help_comes_back(sign_in, order, db, machine):
    noor = sign_in("noor")
    noor.post(f"/api/work-orders/{order}/assign", json={"technician_id": "near"})
    do_repair(sign_in("near"), order)
    db.expire_all()
    machine.run(db, 40, bearing_wear=1.0)
    again = noor.get(f"/api/work-orders/{order}").json()
    assert (again["status"], again["reopened"]) == ("assigned", 1)
    assert "Sent back" in again["log"][-1]["text"]


def test_dismissing_needs_a_planner_and_no_alarm(sign_in, db, machine):
    machine.run(db, bearing_wear=1.0)
    incident = db.scalar(select(Incident.id))
    path, reason = f"/api/incidents/{incident}/dismiss", {"reason": "Test run"}
    assert sign_in("near").post(path, json=reason).status_code == 403
    assert sign_in("noor").post(path, json=reason).status_code == 409


def test_manual_search(sign_in, plant):
    found = sign_in("near").get("/api/manuals/search?q=oil in the air line").json()
    assert found[0]["id"] == "sc75#low-oil"


def test_simulated_fault_ends_only_when_the_right_one_is_repaired(sign_in, db, plant):
    noor, gateway = sign_in("noor"), {"x-ingest-key": get_settings().ingest_key}
    fault = {"asset_id": "P-1", "kind": "cavitation"}
    assert sign_in("near").post("/api/demo/faults", json=fault).status_code == 403
    assert noor.post("/api/demo/faults", json=fault).status_code == 201
    assert noor.post("/api/demo/faults", json=fault).status_code == 409
    for found, left in (("cp40#bearing-wear", ["cavitation"]), ("cp40#cavitation", [])):
        repair(db, plant, found)
        db.commit()
        machines = noor.get("/api/demo/machines", headers=gateway).json()
        assert list(machines[0]["faults"]) == left
