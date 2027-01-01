# Millwright

Predictive maintenance for a company with machines at several sites. Millwright learns how each
machine normally behaves, notices when one starts to drift, finds the cause in the equipment manual,
plans the repair, suggests who should go, and closes the job only when the sensors confirm that the
machine is healthy again.

![The plant overview: machines with a problem stand out, the others stay grey](docs/plant.png)

The interface follows ISA-101, the way modern control rooms are drawn. A machine that runs well is
grey. Colour, always together with a shape, appears only where a person has to look. The dark band
on each indicator is what that machine normally shows **at its current load**.

## Run it

With Docker:

```bash
docker compose up --build
```

Open http://localhost:3200. The demo company starts with two weeks of history, three machines in
trouble, and simulated gateways that keep sending readings.

1. Sign in as **Noor**, who plans the work. Open a healthy pump and choose "Simulate a fault".
2. Within two minutes its indicators leave their bands, the cause appears with quotes from the
   manual, and a work order is waiting. Assign the first suggestion.
3. Sign in as that technician (Joseph and Farah are on the login page, best on a phone-sized
   window). Start the work, tick off the lock-out step, and record what you found.
4. Record the wrong cause once: the readings stay abnormal and the job comes back to you.

Without Docker you need [uv](https://docs.astral.sh/uv/) and Node 22. This uses SQLite and runs the
diagnosis inside the API process. Use three terminals:

```bash
cd backend && uv sync
uv run python -m app.prestart    # create the schema
uv run python -m app.seed        # demo company, about 15 seconds
uv run uvicorn app.main:app --port 8300
```

```bash
cd backend && uv run python -m app.simulator
```

```bash
cd frontend && npm install && npm run dev -- --port 3200
```

## How well does it work?

Both parts are measured by code that is in the repository and runs in CI. **All of this is simulated
data.** The simulator knows about load, weather and noise, but a real plant is messier, so read the
numbers as a comparison of methods and not as a promise.

**Noticing faults**, 52 faults and 109 machine days without one:

| Method | Noticed before the alarm limit | Median head start | False alarms |
| --- | --- | --- | --- |
| Alarm limits only | 0% | none | 0 |
| Drift from a fixed average | 87% | 12.7 h | 0 |
| **Drift from the value expected at this load** | **100%** | **14.7 h** | **0** |

**Finding the cause**, 39 cases per stage, with the built-in rules and no language model:

| Stage | Right |
| --- | --- |
| Early, 30% developed | 90% |
| Half developed | 100% |
| Fully developed | 100% |

The early misses are gearbox faults that all begin with a single, shared symptom.

```bash
cd backend
uv run python -m app.evals.detection
uv run python -m app.evals.diagnosis
```

## Choosing the model

With no credential, a diagnosis comes from **offline rules** that compare the readings with the signs
listed in each manual. A language model can also use the free text of the manual and earlier repairs.

To use DeepSeek, create a key at [platform.deepseek.com](https://platform.deepseek.com/api_keys),
copy `.env.example` to `.env` and put the key in `DEEPSEEK_API_KEY`. Docker Compose and a local start
both read that file, and it is ignored by Git. The model is `deepseek-flash`; set
`MILLWRIGHT_DEEPSEEK_MODEL=deepseek-v4-pro` for the larger one.

Claude Opus 5.6 is the alternative: leave the DeepSeek key empty and set `ANTHROPIC_API_KEY` in the
environment. It needs 30-day data retention on the account, and a request that a safety classifier
declines is retried on a fallback model.

Costs are counted at DeepSeek's peak prices, so the real bill is the same or lower. Both paths are covered by tests that replace the server. Neither has been run against the live API in this repository. The numbers above are those of the offline rules.

## How it works

```mermaid
flowchart LR
    gateway[Gateways] -- readings --> api[FastAPI]
    api --> detect[Drift and<br/>alarm limits]
    detect --> incident[(Incident)]
    incident --> worker[Worker<br/>LangGraph agent]
    manual[Manuals] --> worker
    worker -- checked diagnosis --> order[Work order]
    order --> planner[Planner assigns]
    planner --> tech[Technician repairs]
    tech --> confirm{Readings<br/>normal again?}
    confirm -- yes --> closed[Closed]
    confirm -- no --> tech
```

Worth a look, with the reasons in [docs/architecture.md](docs/architecture.md):

- **Detection is statistics, not a language model.** It has to run for every reading, cost nothing
  and give the same answer twice.
- **No diagnosis without proof.** Code checks that each quote is really in the manual and that no
  part number was made up. What fails goes back once with the reasons, then to a person.
- **The repair is judged by the machine.** A job closes after 20 normal readings, not when someone
  presses a button.
- **The lock-out step comes from the manual**, is always first, and cannot be skipped.

![Trends of one pump: vibration leaves the expected range hours before the alarm limit](docs/machine.png)

## Tests

```bash
cd backend  && uv run pytest
cd frontend && npm test && npm run lint && npm run typecheck
python scripts/smoke.py          # against a running stack, two to three minutes
```

CI runs the backend tests on SQLite and PostgreSQL, fails when detection or diagnosis gets worse,
then starts the full stack in Docker and lets a pump fail, get diagnosed and get repaired.

## Layout

| Folder | Content |
| --- | --- |
| `backend/app/detection.py` | Learned baselines and drift detection |
| `backend/app/monitoring.py` | Ingest, incidents, confirming repairs |
| `backend/app/agent` | LangGraph graph, offline rules, DeepSeek, Claude |
| `backend/app/manuals` | The equipment manuals, one section per fault |
| `backend/app/dispatch.py` | Priorities, ranking technicians, work order states |
| `backend/app/evals` | The two measurements above |
| `backend/app/simulation.py` | How the demo machines behave and fail |
| `frontend` | Next.js interface |

## Before using it for real

Set `MILLWRIGHT_ENVIRONMENT=production`, `MILLWRIGHT_JWT_SECRET` and `MILLWRIGHT_INGEST_KEY`. That
also switches off the fault simulator. Two things are not built yet: a screen to manage accounts and
machines, and a separate key for every gateway. Machine types, limits and manuals live in
`catalog.py` and `manuals/`, and the ones here belong to invented manufacturers.
