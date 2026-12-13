"""The only file that talks to the internet: one cached GET with a timeout."""

import hashlib
import time
from typing import Any, TypedDict

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import ServiceUnavailable

# One shared session keeps the connection open, which saves a TLS handshake per request.
session = requests.Session()


class Call(TypedDict):
    """One real network call, reported back to the user."""

    service: str
    ms: float


def get_json(
    service: str, url: str, params: dict, calls: list[Call], accept: tuple[int, ...] = (200,)
) -> Any:
    """Fetch JSON, from our cache if we can. Real network calls are appended to `calls`.

    `accept` lists the HTTP statuses whose body is a real answer.
    """
    key = hashlib.sha256(f"{url}?{sorted(params.items())}".encode()).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return cached

    started = time.perf_counter()
    try:
        status, data = fetch(service, url, params)
    finally:
        calls.append({"service": service, "ms": round((time.perf_counter() - started) * 1000, 1)})

    if status not in accept:
        raise ServiceUnavailable(f"The {service} service answered {status}. Try again.")
    if status == 200:
        cache.set(key, data, settings.CACHE_SECONDS)
    return data


def fetch(service: str, url: str, params: dict) -> tuple[int, Any]:
    headers = {"User-Agent": settings.HTTP_USER_AGENT}
    try:
        response = session.get(
            url, params=params, headers=headers, timeout=settings.HTTP_TIMEOUT_SECONDS
        )
        return response.status_code, response.json()
    except requests.Timeout as error:
        raise ServiceUnavailable(f"The {service} service took too long. Try again.") from error
    except requests.RequestException as error:  # also covers a body that is not JSON
        raise ServiceUnavailable(f"The {service} service failed. Try again.") from error
