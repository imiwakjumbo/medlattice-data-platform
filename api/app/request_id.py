"""Request correlation identifiers (NFR-09).

Each request carries an opaque ID that is echoed in the ``X-Request-ID`` response
header, in every error envelope and in audit events. Clients may supply their own
value; it is accepted only when it is short, URL-safe text.
"""
from __future__ import annotations

import contextvars
import re
import uuid

REQUEST_ID_HEADER = "X-Request-ID"
_CONTEXT: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="")
_VALID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def new_request_id(incoming: str | None = None) -> str:
    if incoming and _VALID.match(incoming):
        return incoming
    return uuid.uuid4().hex


def bind_request_id(request_id: str) -> None:
    _CONTEXT.set(request_id)


def current_request_id() -> str:
    return _CONTEXT.get()
