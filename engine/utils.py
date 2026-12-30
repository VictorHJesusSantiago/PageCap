"""Shared utility helpers for the extraction engine."""
from __future__ import annotations

import time
from pathlib import Path
from urllib.parse import urlparse, urlunparse


def unique_filename(name: str, seen: set[str]) -> str:
    """Return `name` if unseen, otherwise append _1, _2, … until unique."""
    if name not in seen:
        return name
    stem = Path(name).stem
    suffix = Path(name).suffix
    i = 1
    while f"{stem}_{i}{suffix}" in seen:
        i += 1
    return f"{stem}_{i}{suffix}"


def safe_referer(url: str) -> str:
    """Return a referrer without credentials, query parameters or fragments."""
    parsed = urlparse(url)
    host = parsed.hostname
    if not host:
        return ""
    try:
        port = parsed.port
    except ValueError:
        return ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    netloc = f"{host}:{port}" if port is not None else host
    return urlunparse((parsed.scheme, netloc, parsed.path, "", "", ""))


def build_cookie_header(cookies: list[dict], url: str | None = None) -> str:
    """Serialise cookies applicable to `url` into an HTTP Cookie header.

    Cookie domains, paths, secure-only flags and expiry are checked before a
    cookie is forwarded. Omitting `url` preserves the legacy helper behaviour;
    download code must always pass the actual destination URL.
    """
    parsed = urlparse(url) if url else None
    host = (parsed.hostname or "").rstrip(".").lower() if parsed else ""
    request_path = (parsed.path or "/") if parsed else "/"
    is_secure = parsed.scheme.lower() == "https" if parsed else False
    now = time.time()

    def matches(cookie: dict) -> bool:
        if not parsed:
            return True
        raw_domain = str(cookie.get("domain", "")).strip().lower().rstrip(".")
        if not host or not raw_domain:
            return False
        domain_cookie = raw_domain.startswith(".")
        domain = raw_domain.lstrip(".")
        try:
            host_ascii = host.encode("idna").decode("ascii")
            domain_ascii = domain.encode("idna").decode("ascii")
        except UnicodeError:
            return False
        if host_ascii != domain_ascii and not (
            domain_cookie and host_ascii.endswith("." + domain_ascii)
        ):
            return False

        cookie_path = str(cookie.get("path") or "/")
        if not cookie_path.startswith("/"):
            cookie_path = "/"
        if not (
            request_path == cookie_path
            or request_path.startswith(cookie_path.rstrip("/") + "/")
            or cookie_path.endswith("/") and request_path.startswith(cookie_path)
        ):
            return False
        if cookie.get("secure") and not is_secure:
            return False
        try:
            expires = float(cookie.get("expires", -1))
            if expires >= 0 and expires <= now:
                return False
        except (TypeError, ValueError):
            return False
        return True

    pairs = []
    for c in cookies:
        if not matches(c):
            continue
        name  = str(c.get("name",  "")).replace("\r", "").replace("\n", "")
        value = str(c.get("value", "")).replace("\r", "").replace("\n", "")
        pairs.append(f"{name}={value}")
    return "; ".join(pairs)
