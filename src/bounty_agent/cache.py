"""Small bounded in-process TTL cache for public upstream responses."""

from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from functools import wraps
from math import isfinite
from threading import RLock
from time import monotonic
from typing import Any, Callable, ParamSpec, Protocol, TypeVar, cast


P = ParamSpec("P")
R = TypeVar("R")


class CachedFunction(Protocol[P, R]):
    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R: ...

    def cache_clear(self) -> None: ...


def ttl_cache(
    *,
    ttl_seconds: float,
    max_entries: int = 128,
) -> Callable[[Callable[P, R]], CachedFunction[P, R]]:
    """Cache successful calls by arguments, with expiry and bounded LRU eviction."""
    if not isfinite(ttl_seconds) or ttl_seconds <= 0:
        raise ValueError("ttl_seconds must be a positive finite number")
    if isinstance(max_entries, bool) or max_entries <= 0:
        raise ValueError("max_entries must be positive")

    def decorate(function: Callable[P, R]) -> Callable[P, R]:
        entries: OrderedDict[tuple[Any, ...], tuple[float, R]] = OrderedDict()
        lock = RLock()

        @wraps(function)
        def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
            key = (
                tuple((type(value), value) for value in args),
                tuple((name, type(value), value) for name, value in sorted(kwargs.items())),
            )
            try:
                hash(key)
            except TypeError:
                return function(*args, **kwargs)

            now = monotonic()
            with lock:
                entry = entries.get(key)
                if entry is not None:
                    expires_at, value = entry
                    if now < expires_at:
                        entries.move_to_end(key)
                        return deepcopy(value)
                    del entries[key]

            value = function(*args, **kwargs)
            with lock:
                entries[key] = (monotonic() + ttl_seconds, deepcopy(value))
                entries.move_to_end(key)
                while len(entries) > max_entries:
                    entries.popitem(last=False)
            return value

        def cache_clear() -> None:
            with lock:
                entries.clear()

        setattr(wrapped, "cache_clear", cache_clear)
        return cast(CachedFunction[P, R], wrapped)

    return decorate
