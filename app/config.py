"""Runtime configuration for the opportunity close service.

Every deployment value is read from the environment. The module ships no
fallback values for the database URL, the reopen window or the CRM mode: a
missing variable must fail loudly instead of silently pointing the service at
the wrong database.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

ENV_DATABASE_URL = "OPPCLOSE_DATABASE_URL"
ENV_HOLD_WINDOW_DAYS = "OPPCLOSE_HOLD_WINDOW_DAYS"
ENV_CRM_MODE = "OPPCLOSE_CRM_MODE"
ENV_CRM_BASE_URL = "OPPCLOSE_CRM_BASE_URL"

CRM_MODE_STUB = "stub"


class ConfigError(RuntimeError):
    """Raised when a required environment variable is missing or malformed."""


@dataclass(frozen=True)
class AppConfig:
    """Configuration resolved from the process environment."""

    database_url: str
    hold_window_days: int
    crm_mode: str
    crm_base_url: str

    @classmethod
    def from_env(cls) -> "AppConfig":
        database_url = os.environ.get(ENV_DATABASE_URL, "").strip()
        if not database_url:
            raise ConfigError(ENV_DATABASE_URL + " is required; configuration is read from the environment only")
        raw_days = os.environ.get(ENV_HOLD_WINDOW_DAYS, "").strip()
        if not raw_days:
            raise ConfigError(ENV_HOLD_WINDOW_DAYS + " is required; the reopen window is a deployment input")
        try:
            hold_window_days = int(raw_days)
        except ValueError as exc:
            raise ConfigError(ENV_HOLD_WINDOW_DAYS + " must be an integer number of days") from exc
        if hold_window_days <= 0:
            raise ConfigError(ENV_HOLD_WINDOW_DAYS + " must be a positive number of days")
        crm_mode = os.environ.get(ENV_CRM_MODE, "").strip()
        if not crm_mode:
            raise ConfigError(ENV_CRM_MODE + " is required; use stub until S2-CRM publishes its client")
        if crm_mode != CRM_MODE_STUB:
            raise ConfigError(ENV_CRM_MODE + " only supports the value " + CRM_MODE_STUB + " in this delivery")
        crm_base_url = os.environ.get(ENV_CRM_BASE_URL, "").strip()
        return cls(
            database_url=database_url,
            hold_window_days=hold_window_days,
            crm_mode=crm_mode,
            crm_base_url=crm_base_url,
        )


@lru_cache(maxsize=1)
def get_settings() -> AppConfig:
    """Return the process wide configuration, parsed once per process."""
    return AppConfig.from_env()
