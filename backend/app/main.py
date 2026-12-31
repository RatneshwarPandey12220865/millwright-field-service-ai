import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import worker
from app.agent.model import provider_name
from app.api import auth, demo, incidents, manuals, performance, plant, work
from app.config import get_settings
from app.deps import Db
from app.dispatch import NotPossible
from app.monitoring import last_reading

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    stop = threading.Event()
    if get_settings().diagnosis == "inline" and get_settings().environment != "test":
        threading.Thread(target=worker.run, args=(stop.is_set,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="Millwright", version="0.1.0", lifespan=lifespan)
for module in (auth, plant, incidents, work, manuals, performance, demo):
    app.include_router(module.router)


@app.exception_handler(NotPossible)
def not_possible(_request: Request, error: NotPossible) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=409)


@app.get("/api/health", tags=["health"])
def health(db: Db) -> dict:
    try:
        db.execute(text("SELECT 1"))
    except Exception as error:
        raise HTTPException(503, "The database is not reachable") from error
    return {
        "status": "ok",
        "model": provider_name(),
        "demo": get_settings().environment != "production",
        "last_reading": last_reading(db),
    }
