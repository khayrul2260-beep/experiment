"""Tiny cache-based rate limiter for sensitive public endpoints."""
from django.core.cache import cache


def rate_limited(key, limit, window_seconds):
    """Returns True if over limit. Counts this attempt."""
    cache_key = f"rl:{key}"
    try:
        count = cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, 1, timeout=window_seconds)
        count = 1
    return count > limit


def reset_rate_limit(key):
    cache.delete(f"rl:{key}")
