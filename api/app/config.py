"""Runtime configuration loaded from environment variables.

No configuration value has a secret default. Settings are immutable and read once;
tests replace them through ``set_settings``.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Mapping


class ConfigurationError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


def _require(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise ConfigurationError(f"Missing required environment variable {name}")
    return value


def _int(env: Mapping[str, str], name: str, default: int, minimum: int = 1) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:  # pragma: no cover - defensive
        raise ConfigurationError(f"{name} must be an integer") from exc
    if value < minimum:
        raise ConfigurationError(f"{name} must be >= {minimum}")
    return value


@dataclass(frozen=True)
class Settings:
    database_url: str
    max_upload_bytes: int
    session_ttl_minutes: int
    cors_origins: tuple[str, ...]
    login_max_failures_per_minute: int
    # Populated only when the environment carries a dedicated test database.
    database_test_url: str | None = None
    # Bootstrap-only values; the running API never needs them.
    demo_passwords: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if env is None else env
        cors = tuple(
            origin.strip()
            for origin in _require(env, "CORS_ORIGINS").split(",")
            if origin.strip()
        )
        if not cors:
            raise ConfigurationError("CORS_ORIGINS must contain at least one origin")
        demo = {
            role: env[name]
            for role, name in (
                ("data_engineer", "DEMO_ENGINEER_PASSWORD"),
                ("analyst", "DEMO_ANALYST_PASSWORD"),
                ("reviewer_admin", "DEMO_REVIEWER_PASSWORD"),
            )
            if env.get(name)
        }
        return cls(
            database_url=_require(env, "DATABASE_URL"),
            database_test_url=env.get("TEST_DATABASE_URL") or None,
            max_upload_bytes=_int(env, "MAX_UPLOAD_BYTES", 5 * 1024 * 1024),
            session_ttl_minutes=_int(env, "SESSION_TTL_MINUTES", 60),
            cors_origins=cors,
            login_max_failures_per_minute=_int(env, "LOGIN_MAX_FAILURES_PER_MINUTE", 5),
            demo_passwords=demo,
        )


_settings: Settings | None = None


def set_settings(settings: Settings) -> None:
    global _settings
    _settings = settings


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings.from_env()
    return _settings
