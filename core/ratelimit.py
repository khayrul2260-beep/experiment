"""Cache-based rate limiter for sensitive public endpoints.

Production cache must be shared across workers (Redis via REDIS_URL, or the
database cache — see config/settings.py). LocMem is per-process and only
suitable for local development. All helpers fail safe: if the cache backend
is unavailable they log and treat the caller as not-limited rather than
crashing the request.
"""
import logging

from django.core.cache import cache

logger = logging.getLogger(__name__)


def _key(key):
    return f"rl:{key}"


def peek_count(key):
    """Current counter without incrementing (0 if unavailable)."""
    try:
        return int(cache.get(_key(key), 0) or 0)
    except Exception:
        logger.warning("rate-limiter cache unavailable (peek)", exc_info=True)
        return 0


def is_rate_limited(key, limit):
    """True when the failed-attempt counter has reached `limit`. Does not count."""
    return peek_count(key) >= limit


def record_failure(key, window_seconds):
    """Increment the failed-attempt counter and return the new count."""
    ckey = _key(key)
    try:
        try:
            return int(cache.incr(ckey))
        except ValueError:
            cache.set(ckey, 1, timeout=window_seconds)
            return 1
    except Exception:
        logger.warning("rate-limiter cache unavailable (record)", exc_info=True)
        return 0


def rate_limited(key, limit, window_seconds):
    """Legacy helper: counts this attempt, returns True if over limit."""
    count = record_failure(key, window_seconds)
    return count > limit


def reset_rate_limit(key):
    try:
        cache.delete(_key(key))
    except Exception:
        logger.debug("rate-limiter cache unavailable (reset)", exc_info=True)
