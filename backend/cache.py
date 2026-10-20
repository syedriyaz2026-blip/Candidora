"""Advanced caching layer with Redis Cluster support."""

import json
import logging
import pickle
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta
from enum import Enum
from functools import wraps
from typing import Any, Callable, Dict, List, Optional, TypeVar, Union

import redis.asyncio as redis
from redis.asyncio.cluster import RedisCluster

from backend.config import settings

logger = logging.getLogger(__name__)

T = TypeVar('T')


class CacheStrategy(str, Enum):
    """Cache invalidation strategies."""
    LRU = "lru"
    LFU = "lfu"
    TTL = "ttl"
    WRITE_THROUGH = "write_through"
    WRITE_BEHIND = "write_behind"


@dataclass
class CacheConfig:
    """Cache configuration."""
    default_ttl: int = 300  # 5 minutes
    max_size: int = 10000
    strategy: CacheStrategy = CacheStrategy.LRU
    compress: bool = True
    serialize: bool = True


@dataclass
class CacheStats:
    """Cache statistics."""
    hits: int = 0
    misses: int = 0
    sets: int = 0
    deletes: int = 0
    errors: int = 0
    total_size: int = 0
    
    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0.0


class CacheBackend:
    """Abstract cache backend."""
    
    async def get(self, key: str) -> Optional[Any]:
        raise NotImplementedError
    
    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        raise NotImplementedError
    
    async def delete(self, key: str) -> bool:
        raise NotImplementedError
    
    async def exists(self, key: str) -> bool:
        raise NotImplementedError
    
    async def clear(self) -> bool:
        raise NotImplementedError
    
    async def get_many(self, keys: List[str]) -> Dict[str, Any]:
        raise NotImplementedError
    
    async def set_many(self, mapping: Dict[str, Any], ttl: Optional[int] = None) -> bool:
        raise NotImplementedError
    
    async def increment(self, key: str, amount: int = 1) -> int:
        raise NotImplementedError
    
    async def expire(self, key: str, ttl: int) -> bool:
        raise NotImplementedError
    
    async def get_stats(self) -> CacheStats:
        raise NotImplementedError


class RedisCache(CacheBackend):
    """Redis cache backend with cluster support."""
    
    def __init__(self, config: Optional[CacheConfig] = None):
        self.config = config or CacheConfig()
        self._client: Optional[Union[redis.Redis, RedisCluster]] = None
        self._stats = CacheStats()
        self._local_cache: Dict[str, Any] = {}
        self._local_cache_ttl: Dict[str, float] = {}
    
    async def connect(self):
        """Initialize Redis connection."""
        redis_url = settings().redis_url
        
        if redis_url.startswith("redis://") and "," in redis_url:
            # Cluster mode
            nodes = []
            for node in redis_url.replace("redis://", "").split(","):
                host, port = node.split(":")
                nodes.append({"host": host, "port": int(port)})
            
            self._client = RedisCluster(
                startup_nodes=nodes,
                decode_responses=False,
                max_connections=50,
                socket_timeout=5,
                socket_connect_timeout=5,
            )
        else:
            # Single node
            self._client = redis.from_url(
                redis_url,
                decode_responses=False,
                max_connections=50,
                socket_timeout=5,
                socket_connect_timeout=5,
            )
        
        # Test connection
        await self._client.ping()
        logger.info("Redis connection established")
    
    async def disconnect(self):
        """Close Redis connection."""
        if self._client:
            await self._client.close()
            self._client = None
    
    def _serialize(self, value: Any) -> bytes:
        """Serialize value for storage."""
        if self.config.serialize:
            return pickle.dumps(value)
        if isinstance(value, (str, bytes)):
            return value.encode() if isinstance(value, str) else value
        return json.dumps(value).encode()
    
    def _deserialize(self, data: bytes) -> Any:
        """Deserialize value from storage."""
        if self.config.serialize:
            return pickle.loads(data)
        try:
            return json.loads(data.decode())
        except Exception:
            return data.decode()
    
    async def get(self, key: str) -> Optional[Any]:
        try:
            # Check local cache first (L1 cache)
            if key in self._local_cache:
                if time.time() < self._local_cache_ttl.get(key, 0):
                    self._stats.hits += 1
                    return self._local_cache[key]
                else:
                    # Expired
                    del self._local_cache[key]
                    if key in self._local_cache_ttl:
                        del self._local_cache_ttl[key]
            
            # Fetch from Redis
            data = await self._client.get(key)
            if data is None:
                self._stats.misses += 1
                return None
            
            value = self._deserialize(data)
            
            # Store in local cache (L1)
            self._local_cache[key] = value
            self._local_cache_ttl[key] = time.time() + min(self.config.default_ttl, 60)
            self._stats.hits += 1
            
            return value
            
        except Exception as e:
            logger.error(f"Cache get error for key {key}: {e}")
            self._stats.errors += 1
            self._stats.misses += 1
            return None
    
    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        try:
            ttl = ttl or self.config.default_ttl
            data = self._serialize(value)
            
            await self._client.setex(key, ttl, data)
            
            # Update local cache
            self._local_cache[key] = value
            self._local_cache_ttl[key] = time.time() + min(ttl, 60)
            self._stats.sets += 1
            
            return True
        except Exception as e:
            logger.error(f"Cache set error for key {key}: {e}")
            self._stats.errors += 1
            return False
    
    async def delete(self, key: str) -> bool:
        try:
            result = await self._client.delete(key)
            self._local_cache.pop(key, None)
            self._local_cache_ttl.pop(key, None)
            self._stats.deletes += 1
            return result > 0
        except Exception as e:
            logger.error(f"Cache delete error for key {key}: {e}")
            self._stats.errors += 1
            return False
    
    async def exists(self, key: str) -> bool:
        try:
            return await self._client.exists(key) > 0
        except Exception:
            return False
    
    async def clear(self) -> bool:
        try:
            await self._client.flushdb()
            self._local_cache.clear()
            self._local_cache_ttl.clear()
            return True
        except Exception as e:
            logger.error(f"Cache clear error: {e}")
            return False
    
    async def get_many(self, keys: List[str]) -> Dict[str, Any]:
        try:
            if not keys:
                return {}
            
            # Check local cache first
            result = {}
            missing_keys = []
            
            for key in keys:
                if key in self._local_cache and time.time() < self._local_cache_ttl.get(key, 0):
                    result[key] = self._local_cache[key]
                else:
                    missing_keys.append(key)
            
            if missing_keys:
                pipe = self._client.mget(missing_keys)
                values = await pipe
                
                for key, data in zip(missing_keys, values):
                    if data is not None:
                        value = self._deserialize(data)
                        result[key] = value
                        self._local_cache[key] = value
                        self._local_cache_ttl[key] = time.time() + 60
            
            self._stats.hits += len(result)
            self._stats.misses += len(keys) - len(result)
            return result
            
        except Exception as e:
            logger.error(f"Cache get_many error: {e}")
            self._stats.errors += 1
            return {}
    
    async def set_many(self, mapping: Dict[str, Any], ttl: Optional[int] = None) -> bool:
        try:
            ttl = ttl or self.config.default_ttl
            pipe = self._client.pipeline()
            
            for key, value in mapping.items():
                data = self._serialize(value)
                pipe.setex(key, ttl, data)
                self._local_cache[key] = value
                self._local_cache_ttl[key] = time.time() + min(ttl, 60)
            
            await pipe.execute()
            self._stats.sets += len(mapping)
            return True
        except Exception as e:
            logger.error(f"Cache set_many error: {e}")
            self._stats.errors += 1
            return False
    
    async def increment(self, key: str, amount: int = 1) -> int:
        try:
            result = await self._client.incrby(key, amount)
            return result
        except Exception as e:
            logger.error(f"Cache increment error for key {key}: {e}")
            self._stats.errors += 1
            return 0
    
    async def expire(self, key: str, ttl: int) -> bool:
        try:
            result = await self._client.expire(key, ttl)
            return result
        except Exception:
            return False
    
    async def get_stats(self) -> CacheStats:
        return self._stats
    
    async def get_keys(self, pattern: str = "*") -> List[str]:
        """Get keys matching pattern."""
        try:
            keys = []
            async for key in self._client.scan_iter(match=pattern):
                keys.append(key.decode() if isinstance(key, bytes) else key)
            return keys
        except Exception:
            return []
    
    async def get_ttl(self, key: str) -> int:
        """Get remaining TTL for key."""
        try:
            return await self._client.ttl(key)
        except Exception:
            return -2


class CacheManager:
    """High-level cache manager with multiple backends and namespaces."""
    
    def __init__(self):
        self._backends: Dict[str, CacheBackend] = {}
        self._default_backend: Optional[str] = None
    
    def register_backend(self, name: str, backend: CacheBackend, default: bool = False):
        """Register a cache backend."""
        self._backends[name] = backend
        if default or self._default_backend is None:
            self._default_backend = name
    
    def get_backend(self, name: Optional[str] = None) -> CacheBackend:
        """Get a cache backend by name."""
        name = name or self._default_backend
        if name not in self._backends:
            raise ValueError(f"Cache backend '{name}' not found")
        return self._backends[name]
    
    async def connect_all(self):
        """Connect all registered backends."""
        for backend in self._backends.values():
            await backend.connect()
    
    async def disconnect_all(self):
        """Disconnect all backends."""
        for backend in self._backends.values():
            await backend.disconnect()
    
    def get(self, key: str, backend: Optional[str] = None) -> Optional[Any]:
        return self.get_backend(backend).get(key)
    
    async def get_async(self, key: str, backend: Optional[str] = None) -> Optional[Any]:
        return await self.get_backend(backend).get(key)
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None, backend: Optional[str] = None) -> bool:
        return self.get_backend(backend).set(key, value, ttl)
    
    async def set_async(self, key: str, value: Any, ttl: Optional[int] = None, backend: Optional[str] = None) -> bool:
        return await self.get_backend(backend).set(key, value, ttl)
    
    async def delete_async(self, key: str, backend: Optional[str] = None) -> bool:
        return await self.get_backend(backend).delete(key)
    
    async def get_stats(self, backend: Optional[str] = None) -> CacheStats:
        return await self.get_backend(backend).get_stats()


# Global cache manager instance
cache_manager = CacheManager()


# Decorator for caching function results
def cached(
    ttl: Optional[int] = None,
    key_prefix: str = "",
    backend: Optional[str] = None,
    key_builder: Optional[Callable[..., str]] = None,
):
    """Decorator to cache function results."""
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def async_wrapper(*args, **kwargs) -> T:
            cache = cache_manager.get_backend()
            
            # Build cache key
            if key_builder:
                cache_key = key_builder(*args, **kwargs)
            else:
                cache_key = f"{key_prefix}{func.__module__}.{func.__name__}:{hash(str(args) + str(sorted(kwargs.items())))}"
            
            # Try to get from cache
            cached = await cache.get_async(cache_key)
            if cached is not None:
                return cached
            
            # Call function
            result = await func(*args, **kwargs)
            
            # Store in cache
            await cache.set_async(cache_key, result, ttl)
            return result
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs) -> T:
            # For sync functions, we can't easily do async caching
            # This is a simplified version
            return func(*args, **kwargs)
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    
    return decorator


# Cache invalidation helpers
class CacheInvalidator:
    """Helper for cache invalidation patterns."""
    
    def __init__(self, cache_manager: CacheManager):
        self.cache = cache_manager
    
    async def invalidate_pattern(self, pattern: str, backend: Optional[str] = None):
        """Invalidate all keys matching pattern."""
        backend_obj = cache_manager.get_backend(backend)
        keys = await backend_obj.get_keys(pattern)
        for key in keys:
            await backend_obj.delete_async(key)
    
    async def invalidate_prefix(self, prefix: str, backend: Optional[str] = None):
        """Invalidate all keys with prefix."""
        await self.invalidate_pattern(f"{prefix}*", backend)
    
    async def invalidate_keys(self, keys: List[str], backend: Optional[str] = None):
        """Invalidate specific keys."""
        backend_obj = cache_manager.get_backend(backend)
        for key in keys:
            await backend_obj.delete_async(key)
    
    async def invalidate_user_cache(self, user_id: str, backend: Optional[str] = None):
        """Invalidate all cache entries for a user."""
        await self.invalidate_prefix(f"user:{user_id}:", backend)
    
    async def invalidate_job_cache(self, job_id: str, backend: Optional[str] = None):
        """Invalidate job-related cache."""
        await self.invalidate_keys([
            f"job:{job_id}",
            f"job:{job_id}:matches",
            f"job:{job_id}:applications",
        ], backend)
    
    async def invalidate_application_cache(self, application_id: str, backend: Optional[str] = None):
        """Invalidate application-related cache."""
        await self.invalidate_keys([
            f"application:{application_id}",
            f"application:{application_id}:events",
            f"application:{application_id}:interviews",
        ], backend)


# Initialize default Redis cache
async def init_cache():
    """Initialize cache manager with Redis backend."""
    config = CacheConfig(
        default_ttl=300,
        max_size=10000,
        strategy=CacheStrategy.LRU,
    )
    
    redis_cache = RedisCache(config)
    await redis_cache.connect()
    
    cache_manager.register_backend("redis", redis_cache, default=True)
    cache_manager.register_backend("default", redis_cache, default=True)
    
    return cache_manager


def get_cache() -> CacheManager:
    """Get the global cache manager."""
    return cache_manager


# Convenience functions
async def cache_get(key: str, backend: Optional[str] = None) -> Optional[Any]:
    return await cache_manager.get_async(key, backend)

async def cache_set(key: str, value: Any, ttl: Optional[int] = None, backend: Optional[str] = None) -> bool:
    return await cache_manager.set_async(key, value, ttl, backend)

async def cache_delete(key: str, backend: Optional[str] = None) -> bool:
    return await cache_manager.get_backend(backend).delete(key)

async def cache_invalidate_pattern(pattern: str, backend: Optional[str] = None):
    invalidator = CacheInvalidator(cache_manager)
    await invalidator.invalidate_pattern(pattern, backend)

async def cache_invalidate_user(user_id: str, backend: Optional[str] = None):
    invalidator = CacheInvalidator(cache_manager)
    await invalidator.invalidate_user_cache(user_id, backend)

async def cache_invalidate_job(job_id: str, backend: Optional[str] = None):
    invalidator = CacheInvalidator(cache_manager)
    await invalidator.invalidate_job_cache(job_id, backend)