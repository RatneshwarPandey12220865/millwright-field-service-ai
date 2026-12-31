from datetime import timedelta

from sqlalchemy import func, select

from app import worker
from app.models import Incident, Reading, Rollup, Sensor, WorkOrder, now
from app.monitoring import Sample, dismiss, ingest, prune, refresh_baselines


def incidents(db):
    return db.scalars(
        select(Incident).order_by(Incident.opened_at), execution_options={"populate_existing": True}
    ).all()


def test_sending_a_batch_twice_changes_nothing(db, machine):
    batch = machine.batch(20)
    assert ingest(db, batch)["stored"] == 100
    before = db.execute(select(func.sum(Rollup.count), func.sum(Rollup.total))).one()
    again = ingest(db, batch)
    assert (again["stored"], again["repeated"]) == (0, 100)
    assert db.execute(select(func.sum(Rollup.count), func.sum(Rollup.total))).one() == before


def test_late_and_split_batches_give_the_same_averages(db, machine):
    batch = machine.batch(30)
    ingest(db, batch[1::2])
    ingest(db, batch[0::2])
    vibration = [s.value for s in batch if s.sensor == "P-1.vibration"]
    rows = db.scalars(select(Rollup).where(Rollup.sensor_id == "P-1.vibration")).all()
    assert sum(row.count for row in rows) == 30
    assert abs(sum(row.total for row in rows) - sum(vibration)) < 1e-9
    assert min(row.low for row in rows) == min(vibration)


def test_strange_readings_are_reported_and_left_out(db, machine):
    result = ingest(
        db,
        [
            Sample("P-9.vibration", now(), 1.0),
            Sample("P-1.vibration", now() + timedelta(days=1), 1.0),
            Sample("P-1.vibration", now() - timedelta(days=30), 1.0),
        ],
    )
    assert result["unknown_sensors"] == ["P-9.vibration"]
    assert result["outside_time_window"] == 2
    assert db.scalar(select(func.count()).select_from(Reading)) == 0


def test_healthy_machine_stays_quiet(db, machine):
    for _ in range(5):
        machine.run(db)
    assert incidents(db) == []


def test_symptoms_of_one_machine_collect_in_one_incident(db, machine):
    machine.run(db)
    machine.run(db, 10, bearing_wear=0.08)
    first = {item["name"] for item in incidents(db)[0].symptoms}
    machine.run(db, 40, bearing_wear=0.5)
    machine.run(db, 40, bearing_wear=1.0)
    found = incidents(db)
    assert len(found) == 1
    names = {item["name"] for item in found[0].symptoms}
    assert first < names
    assert {"Vibration", "Bearing temperature"} <= names
    assert found[0].limit_breached


def test_dismissed_drift_stays_quiet_until_it_has_been_normal(db, machine):
    machine.run(db, cavitation=0.3)
    dismiss(db, incidents(db)[0], "Filter change in progress")
    db.commit()
    machine.run(db, cavitation=0.3)
    assert len(incidents(db)) == 1
    machine.run(db)  # back to normal
    machine.run(db, cavitation=0.3)
    assert [i.status for i in incidents(db)] == ["dismissed", "open"]


def test_dismissed_drift_that_reaches_the_limit_is_reported_again(db, machine):
    machine.run(db, cavitation=0.3)
    dismiss(db, incidents(db)[0], "Not important")
    db.commit()
    machine.run(db, cavitation=1.0)
    assert [i.status for i in incidents(db)] == ["dismissed", "open"]


def test_a_new_symptom_changes_the_diagnosis_while_nobody_works_on_it(db, machine):
    machine.run(db)
    machine.run(db, 12, bearing_wear=0.1)
    assert worker.diagnose_next()
    machine.run(db, 40, bearing_wear=1.0)
    assert worker.diagnose_next()
    assert not worker.diagnose_next()
    order = db.scalar(select(WorkOrder), execution_options={"populate_existing": True})
    assert order.title == "Bearing wear"
    assert order.priority == 1


def test_machines_with_a_problem_are_not_learned_again(db, machine):
    machine.run(db, bearing_wear=0.5)
    for sensor in db.scalars(select(Sensor)):
        sensor.learned_at = now() - timedelta(days=3)
    db.commit()
    assert refresh_baselines(db) == 0


def test_old_raw_readings_are_deleted_and_averages_stay(db, machine):
    machine.run(db)
    for reading in db.scalars(select(Reading)).all():
        reading.at -= timedelta(days=2)
    db.commit()
    assert prune(db) == 200
    assert db.scalar(select(func.sum(Rollup.count))) == 200
