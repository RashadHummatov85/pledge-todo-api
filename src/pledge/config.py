"""Service configuration, read from environment variables only."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

MIN_PEPPER_LENGTH = 16


class ConfigError(RuntimeError):
    """Raised when the environment does not describe a valid configuration."""


def _int(env: Mapping[str, str], name: str, default: int, minimum: int = 1) -> int:
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc
    if value < minimum:
        raise ConfigError(f"{name} must be >= {minimum}, got {value}")
    return value


def _float(env: Mapping[str, str], name: str, default: float) -> float:
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from exc
    if value <= 0:
        raise ConfigError(f"{name} must be > 0, got {value}")
    return value


@dataclass(frozen=True)
class Settings:
    """All runtime settings of the service."""

    key_pepper: str
    db_path: str = "./data/pledge.db"
    port: int = 8000
    rate_limit_per_minute: int = 120
    register_limit_per_hour: int = 10
    request_timeout_seconds: float = 5.0
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        """Build settings from environment variables (``PLEDGE_*``).

        ``PLEDGE_KEY_PEPPER`` is required: it is the server-side secret used to
        hash API keys, so it must never be committed to the repository.
        """
        env = os.environ if env is None else env
        pepper = env.get("PLEDGE_KEY_PEPPER", "")
        if len(pepper) < MIN_PEPPER_LENGTH:
            raise ConfigError(
                f"PLEDGE_KEY_PEPPER must be set to a random secret of at least "
                f"{MIN_PEPPER_LENGTH} characters"
            )
        log_level = env.get("PLEDGE_LOG_LEVEL", "INFO").upper()
        if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
            raise ConfigError(f"PLEDGE_LOG_LEVEL is invalid: {log_level!r}")
        return cls(
            key_pepper=pepper,
            db_path=env.get("PLEDGE_DB_PATH") or "./data/pledge.db",
            port=_int(env, "PLEDGE_PORT", 8000),
            rate_limit_per_minute=_int(env, "PLEDGE_RATE_LIMIT_PER_MINUTE", 120),
            register_limit_per_hour=_int(env, "PLEDGE_REGISTER_LIMIT_PER_HOUR", 10),
            request_timeout_seconds=_float(env, "PLEDGE_REQUEST_TIMEOUT_SECONDS", 5.0),
            log_level=log_level,
        )
