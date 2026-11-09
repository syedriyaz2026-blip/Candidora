import asyncio

from backend.cache import CacheBackend, CacheInvalidator, CacheManager, cached


class FakeCacheBackend(CacheBackend):
    def __init__(self):
        self.values = {}
        self.deleted = []
        self.set_calls = []

    async def get(self, key):
        return self.values.get(key)

    async def set(self, key, value, ttl=None):
        self.values[key] = value
        self.set_calls.append((key, value, ttl))
        return True

    async def delete(self, key):
        self.deleted.append(key)
        return self.values.pop(key, None) is not None

    async def get_keys(self, pattern="*"):
        prefix = pattern.removesuffix("*")
        return [key for key in self.values if key.startswith(prefix)]


def test_cached_uses_selected_backend(monkeypatch):
    import backend.cache as cache_module

    default_backend = FakeCacheBackend()
    selected_backend = FakeCacheBackend()
    manager = CacheManager()
    manager.register_backend("default", default_backend, default=True)
    manager.register_backend("selected", selected_backend)
    monkeypatch.setattr(cache_module, "cache_manager", manager)

    calls = []

    @cached(backend="selected", key_prefix="test:")
    async def calculate(value):
        calls.append(value)
        return value * 2

    async def run():
        assert await calculate(3) == 6
        assert await calculate(3) == 6

    asyncio.run(run())

    assert calls == [3]
    assert len(selected_backend.set_calls) == 1
    assert default_backend.set_calls == []


def test_cache_invalidator_uses_injected_manager():
    backend = FakeCacheBackend()
    backend.values.update({"user:42:profile": "x", "user:42:jobs": "y", "user:7:profile": "z"})
    manager = CacheManager()
    manager.register_backend("test", backend, default=True)

    async def run():
        await CacheInvalidator(manager).invalidate_user_cache("42")

    asyncio.run(run())

    assert backend.deleted == ["user:42:profile", "user:42:jobs"]
    assert set(backend.values) == {"user:7:profile"}
