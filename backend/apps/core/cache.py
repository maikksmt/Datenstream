"""Redis ist entbehrlich: Cachefehler werden protokolliert, nicht an Nutzer gereicht."""

import logging

from django.core.cache.backends.redis import RedisCache
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class ResilientRedisCache(RedisCache):
    def _safe(self, name, default, *args, **kwargs):
        try:
            return getattr(super(), name)(*args, **kwargs)
        except (RedisError, OSError) as exc:
            logger.warning("Cache nicht verfügbar (%s): %s", name, type(exc).__name__)
            return default

    def add(self, *args, **kwargs):
        return self._safe("add", False, *args, **kwargs)

    def get(self, key, default=None, version=None):
        return self._safe("get", default, key, default, version)

    def set(self, *args, **kwargs):
        return self._safe("set", None, *args, **kwargs)

    def delete(self, *args, **kwargs):
        return self._safe("delete", False, *args, **kwargs)
