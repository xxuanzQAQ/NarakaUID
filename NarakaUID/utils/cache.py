from __future__ import annotations

import time
import asyncio
from typing import Generic, TypeVar, Callable, Awaitable
from weakref import WeakValueDictionary
from collections import OrderedDict

T = TypeVar("T")


class TTLCache(Generic[T]):
    def __init__(self, maxsize: int, ttl: float) -> None:
        self._maxsize = maxsize
        self._ttl = ttl
        self._data: OrderedDict[str, tuple[float, T]] = OrderedDict()
        self._locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    def _fresh(self, key: str, now: float) -> T | None:
        hit = self._data.get(key)
        if hit is None:
            return None
        if now - hit[0] >= self._ttl:
            del self._data[key]
            return None
        self._data.move_to_end(key)
        return hit[1]

    async def get(self, key: str, factory: Callable[[], Awaitable[T]]) -> T:
        value = self._fresh(key, time.monotonic())
        if value is not None:
            return value
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        async with lock:
            value = self._fresh(key, time.monotonic())
            if value is not None:
                return value
            result = await factory()
            self._data[key] = (time.monotonic(), result)
            while len(self._data) > self._maxsize:
                self._data.popitem(last=False)
            return result

    def clear(self) -> None:
        self._data.clear()
