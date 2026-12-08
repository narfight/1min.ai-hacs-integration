"""TTLCache (pure, no Home Assistant): pytest tests/"""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "oneminai_cache",
    Path(__file__).parents[1] / "custom_components" / "oneminai" / "cache.py",
)
cache_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cache_mod)
TTLCache = cache_mod.TTLCache


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_entries_expire_after_ttl():
    clock = Clock()
    cache = TTLCache(10, 60, clock=clock)
    cache.set("a", 1)
    clock.now += 59
    assert cache.get("a") == 1
    clock.now += 1
    assert cache.get("a") is None
    assert len(cache) == 0


def test_reading_does_not_extend_life_unless_sliding():
    clock = Clock()
    fixed, sliding = TTLCache(10, 60, clock=clock), TTLCache(10, 60, sliding=True, clock=clock)
    for c in (fixed, sliding):
        c.set("a", 1)
    clock.now += 40
    assert fixed.get("a") == 1 and sliding.get("a") == 1
    clock.now += 40  # 80 s after set, 40 s after the last read
    assert fixed.get("a") is None
    assert sliding.get("a") == 1


def test_per_entry_ttl_overrides_default():
    clock = Clock()
    cache = TTLCache(10, 60, clock=clock)
    cache.set("short", 1, ttl=5)
    cache.set("long", 2)
    clock.now += 10
    assert cache.get("short") is None and cache.get("long") == 2


def test_least_recently_used_is_evicted_only_when_adding():
    cache = TTLCache(2, 60, clock=Clock())
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.get("a") == 1  # "b" is now the least recently used
    cache.set("a", 10)  # replacing never evicts
    assert len(cache) == 2 and cache.get("b") == 2
    cache.set("c", 3)  # "a" was read after "b": "a" goes first
    assert cache.get("a") is None and cache.get("b") == 2 and cache.get("c") == 3


def test_full_cache_reading_the_oldest_entry_keeps_it():
    # Regression: the old cleanup evicted before the lookup, so the entry about
    # to be reused could be the one thrown away.
    cache = TTLCache(2, 60, sliding=True, clock=Clock())
    cache.set("old", 1)
    cache.set("new", 2)
    assert cache.get("old") == 1
    assert len(cache) == 2


def test_expired_entries_are_purged_before_evicting_live_ones():
    clock = Clock()
    cache = TTLCache(2, 60, clock=clock)
    cache.set("dead", 1, ttl=1)
    cache.set("live", 2)
    clock.now += 5
    cache.set("new", 3)
    assert cache.get("live") == 2 and cache.get("new") == 3


def test_pop_and_clear():
    cache = TTLCache(3, 60, clock=Clock())
    cache.set("a", 1)
    cache.set("b", 2)
    cache.pop("a")
    cache.pop("missing")
    assert cache.get("a") is None and cache.get("b") == 2
    cache.clear()
    assert len(cache) == 0
