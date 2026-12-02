"""Ambient database session binding for event subscribers.

The event bus calls its subscribers synchronously while the request that
published the event owns an open database session.  The session is handed
to the subscribers through a context variable, so the handlers stay free of
database plumbing and can be registered once per process instead of once
per request.
"""
from __future__ import annotations

import contextvars
from contextlib import contextmanager
from collections.abc import Iterator

from sqlalchemy.orm import Session

_current_session: contextvars.ContextVar = contextvars.ContextVar("oppclose_session", default=None)


@contextmanager
def session_scope(session: Session) -> Iterator[Session]:
    """Bind the session to the current context for the duration of a block."""
    token = _current_session.set(session)
    try:
        yield session
    finally:
        _current_session.reset(token)


def get_current_session() -> Session:
    """Return the session bound to the current context."""
    session = _current_session.get()
    if session is None:
        raise RuntimeError("no database session is bound to the current context")
    return session
