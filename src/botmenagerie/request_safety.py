"""Request-local authorization for the reader and its single tool exchange."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Callable


class AccessRevoked(Exception):
    """The cached permissions no longer allow this operation."""


_access: ContextVar[Callable[[], bool] | None] = ContextVar('link_access', default=None)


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
def link_access(permitted: Callable[[], bool]):
    # Child tasks copy the context. Expire their grant when this turn exits.
    active = True
    token = _access.set(lambda: active and permitted())
    try:
        check_access()
        yield
        check_access()
    finally:
        active = False
        _access.reset(token)
