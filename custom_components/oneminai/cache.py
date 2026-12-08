"""Small in-memory cache: per-entry TTL + LRU eviction.

Free of Home Assistant imports so it can be unit tested on its own.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable


class TTLCache[K, V]:
    """Bounded cache whose entries expire after a time to live.

    * ``ttl`` is the default lifetime in seconds; ``set`` can override it per entry.
    * ``sliding=True`` restarts the lifetime of an entry every time it is read
      (an "inactivity" timeout, used for conversations).
    * When the cache is full, the least recently used entry is evicted, and only
      when a *new* key is added (re-setting or reading an existing key never
      evicts anything).
    """

    def __init__(
        self,
        max_size: int,
        ttl: float,
        *,
        sliding: bool = False,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_size < 1:
            raise ValueError("max_size must be at least 1")
        self._max_size = max_size
        self._ttl = ttl
        self._sliding = sliding
        self._clock = clock
        # key -> (value, expires_at, ttl); ordered from least to most recently used.
        self._data: OrderedDict[K, tuple[V, float, float]] = OrderedDict()

    def __len__(self) -> int:
        self._purge(self._clock())
        return len(self._data)

    def __contains__(self, key: object) -> bool:
        return self.get(key) is not None  # type: ignore[arg-type]

    def get(self, key: K, default: V | None = None) -> V | None:
        """Return the live value for ``key`` or ``default`` (expired entries are dropped)."""
        item = self._data.get(key)
        if item is None:
            return default
        value, expires_at, ttl = item
        now = self._clock()
        if now >= expires_at:
            del self._data[key]
            return default
        if self._sliding:
            self._data[key] = (value, now + ttl, ttl)
        self._data.move_to_end(key)
        return value

    def set(self, key: K, value: V, ttl: float | None = None) -> None:
        """Store ``value``; ``ttl`` overrides the default lifetime for this entry."""
        now = self._clock()
        entry_ttl = self._ttl if ttl is None else ttl
        if key in self._data:
            del self._data[key]  # replaced: it goes back to the most recent slot
        else:
            self._purge(now)  # only when growing
        self._data[key] = (value, now + entry_ttl, entry_ttl)
        while len(self._data) > self._max_size:
            self._data.popitem(last=False)

    def pop(self, key: K) -> None:
        """Remove ``key`` if present."""
        self._data.pop(key, None)

    def clear(self) -> None:
        """Remove everything."""
        self._data.clear()

    def _purge(self, now: float) -> None:
        """Drop every expired entry (n is small: max a few dozen)."""
        for key in [k for k, (_, exp, _) in self._data.items() if now >= exp]:
            del self._data[key]
