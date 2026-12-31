from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import session
from app.models import User
from app.security import is_gateway, read_token

COOKIE = "millwright_session"


def get_db() -> Iterator[Session]:
    with session() as db:
        yield db


Db = Annotated[Session, Depends(get_db)]


def current_user(request: Request, db: Db) -> User:
    claims = read_token(request.cookies.get(COOKIE, ""))
    # Read on every request, so removing a user takes effect at once.
    user = db.get(User, claims["sub"]) if claims else None
    if user is None or not user.active:
        raise HTTPException(401, "Sign in to continue")
    return user


def planner(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "planner":
        raise HTTPException(403, "Only a planner can do this")
    return user


def gateway(x_ingest_key: Annotated[str, Header()] = "") -> None:
    if not is_gateway(x_ingest_key):
        raise HTTPException(401, "The ingest key is missing or wrong")


CurrentUser = Annotated[User, Depends(current_user)]
Planner = Annotated[User, Depends(planner)]
