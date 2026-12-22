"""Short-lived, request-local authorization shared by all transports and workers."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Callable


class AccessRevoked(Exception):
    """The cached permissions no longer allow this operation."""


_access: ContextVar[Callable[[], bool] | None] = ContextVar('request_access', default=None)


def check_access() -> None:
    permitted = _access.get()
    if permitted is not None:
        try:
            if permitted() is True:
                return
        except Exception:
            # Incomplete or invalid cache state must not expand a grant.
            pass
        raise AccessRevoked()


@contextmanager
def request_access(permitted: Callable[[], bool]):
    # Child tasks copy the context. Expire their grant when this turn exits.
    active = True
    outer = _access.get()
    token = _access.set(lambda: active and (outer is None or outer() is True) and permitted())
    try:
        check_access()
        yield
        check_access()
    finally:
        active = False
        _access.reset(token)
