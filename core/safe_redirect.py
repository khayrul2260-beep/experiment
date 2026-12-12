"""Safe redirect back to the referring page (no open redirects)."""
from urllib.parse import urlparse


def safe_referer(request, fallback):
    """Return the HTTP Referer only if it is same-host http(s) (or a local
    path); otherwise return `fallback` (a URL name or path)."""
    ref = request.META.get("HTTP_REFERER") or ""
    if not ref:
        return fallback
    parsed = urlparse(ref)
    if parsed.scheme in ("http", "https") and parsed.netloc == request.get_host():
        return ref
    if not parsed.netloc and parsed.path.startswith("/"):
        return ref
    return fallback
