"""Base provider abstractions, retry/backoff with jitter, circuit breaker, and disk caching."""

from __future__ import annotations

import hashlib
import json
import logging
import random
import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import requests

from clear_air.config import get_settings
from clear_air.schemas import Observation, ProviderHealth, Station

logger = logging.getLogger(__name__)


class DiskCache:
    """Simple JSON file cache with TTL to reduce unnecessary external API requests."""

    def __init__(self, cache_dir: Optional[Path] = None, default_ttl_seconds: int = 600):
        settings = get_settings()
        self.cache_dir = cache_dir or settings.resolve_path(settings.cache_dir)
        self.default_ttl = default_ttl_seconds
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _key_path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
        return self.cache_dir / f"{digest}.json"

    def get(self, key: str, ttl_seconds: Optional[int] = None) -> Optional[Any]:
        path = self._key_path(key)
        if not path.exists():
            return None
        ttl = ttl_seconds if ttl_seconds is not None else self.default_ttl
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            cached_at = payload.get("cached_at", 0)
            if time.time() - cached_at > ttl:
                return None
            return payload.get("data")
        except Exception as exc:
            logger.debug("Cache read failed for %s: %s", key, exc)
            return None

    def set(self, key: str, data: Any) -> None:
        path = self._key_path(key)
        try:
            payload = {"cached_at": time.time(), "data": data}
            path.write_text(json.dumps(payload), encoding="utf-8")
        except Exception as exc:
            logger.debug("Cache write failed for %s: %s", key, exc)


class CircuitBreaker:
    """Per-provider circuit breaker to avoid repeatedly blocking on a down upstream API."""

    def __init__(self, failure_threshold: int = 3, cooldown_seconds: float = 120.0):
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self._failures: Dict[str, int] = {}
        self._opened_at: Dict[str, float] = {}

    def is_open(self, provider_name: str) -> bool:
        opened = self._opened_at.get(provider_name)
        if opened is None:
            return False
        if time.time() - opened >= self.cooldown_seconds:
            # Half-open: allow one trial request
            self._opened_at.pop(provider_name, None)
            self._failures[provider_name] = max(0, self.failure_threshold - 1)
            return False
        return True

    def remaining_cooldown(self, provider_name: str) -> float:
        opened = self._opened_at.get(provider_name)
        if opened is None:
            return 0.0
        return max(0.0, round(self.cooldown_seconds - (time.time() - opened), 1))

    def record_success(self, provider_name: str) -> None:
        self._failures[provider_name] = 0
        self._opened_at.pop(provider_name, None)

    def record_failure(self, provider_name: str) -> None:
        count = self._failures.get(provider_name, 0) + 1
        self._failures[provider_name] = count
        if count >= self.failure_threshold:
            self._opened_at[provider_name] = time.time()
            logger.warning(
                "Circuit breaker OPEN for provider '%s' for %.0fs after %d consecutive failures.",
                provider_name,
                self.cooldown_seconds,
                count,
            )


_GLOBAL_CIRCUIT_BREAKER = CircuitBreaker()


def get_circuit_breaker() -> CircuitBreaker:
    return _GLOBAL_CIRCUIT_BREAKER


def sanitize_params(params: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Strip sensitive credential parameters before logging."""
    if not params:
        return {}
    secret_keys = {"api-key", "api_key", "apikey", "key", "token", "authorization"}
    return {k: ("***" if k.lower() in secret_keys else v) for k, v in params.items()}


def request_with_retry(
    url: str,
    *,
    method: str = "GET",
    headers: Optional[Dict[str, str]] = None,
    params: Optional[Dict[str, Any]] = None,
    data: Optional[Any] = None,
    timeout: Union[float, Tuple[float, float]] = 15.0,
    max_retries: int = 3,
    backoff_base: float = 1.0,
) -> requests.Response:
    """Execute HTTP request with exponential backoff + jitter for transient errors and 429s.

    Never retries 400, 401, 403, or 404. Never logs API keys.
    """
    last_exc: Optional[Exception] = None
    safe_p = sanitize_params(params)

    for attempt in range(max_retries):
        t0 = time.perf_counter()
        try:
            resp = requests.request(
                method=method,
                url=url,
                headers=headers,
                params=params,
                data=data,
                timeout=timeout,
            )
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

            # Non-retryable client/auth errors: fail immediately
            if resp.status_code in (400, 401, 403, 404):
                logger.warning(
                    "HTTP %s (non-retryable) from %s params=%s in %.1fms",
                    resp.status_code, url, safe_p, elapsed_ms,
                )
                resp.raise_for_status()

            if resp.status_code == 429:
                if attempt < max_retries - 1:
                    retry_after = resp.headers.get("Retry-After")
                    base_wait = float(retry_after) if retry_after and retry_after.isdigit() else backoff_base * (2 ** attempt)
                    wait_s = min(base_wait + random.uniform(0.1, 0.75), 10.0)
                    logger.warning("HTTP 429 rate-limited from %s params=%s; waiting %.2fs", url, safe_p, wait_s)
                    time.sleep(wait_s)
                    continue
                resp.raise_for_status()

            if resp.status_code >= 500:
                if attempt < max_retries - 1:
                    wait_s = backoff_base * (2 ** attempt) + random.uniform(0.1, 0.75)
                    logger.warning("HTTP %s from %s params=%s; retrying in %.2fs", resp.status_code, url, safe_p, wait_s)
                    time.sleep(wait_s)
                    continue
                resp.raise_for_status()

            logger.info("HTTP %s from %s params=%s in %.1fms", resp.status_code, url, safe_p, elapsed_ms)
            resp.raise_for_status()
            return resp
        except requests.HTTPError:
            raise
        except (requests.ConnectTimeout, requests.ReadTimeout, requests.ConnectionError, requests.RequestException) as exc:
            last_exc = exc
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            if attempt < max_retries - 1:
                wait_s = backoff_base * (2 ** attempt) + random.uniform(0.1, 0.75)
                logger.warning(
                    "Network error (%s) for %s params=%s after %.1fms; retry %d/%d in %.2fs",
                    type(exc).__name__, url, safe_p, elapsed_ms, attempt + 1, max_retries, wait_s,
                )
                time.sleep(wait_s)
            else:
                logger.error(
                    "Request failed (%s) for %s params=%s after %d attempts (last %.1fms)",
                    type(exc).__name__, url, safe_p, max_retries, elapsed_ms,
                )
                raise
    if last_exc:
        raise last_exc
    raise RuntimeError(f"Request failed after {max_retries} attempts: {url}")


class AirQualityProvider(ABC):
    """Abstract base class for air-quality data providers."""

    name: str = "base"

    @abstractmethod
    def fetch_observations(
        self,
        latitude: float,
        longitude: float,
        radius_km: float = 25.0,
        city: Optional[str] = None,
    ) -> Tuple[List[Station], List[Observation], ProviderHealth]:
        """Fetch nearby monitoring stations and their latest observations."""
        raise NotImplementedError


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
