"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    """Central configuration for Find My Course."""

    SECRET_KEY: str = os.environ.get("SECRET_KEY", "dev-find-my-course-key")
    DEBUG: bool = _as_bool(os.environ.get("FLASK_DEBUG"), default=False)
    DATABASE_PATH: str = os.environ.get(
        "DATABASE_PATH",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "find_my_course.db"),
    )
    CACHE_TTL_SECONDS: int = int(os.environ.get("CACHE_TTL_SECONDS", "300"))
    REQUEST_TIMEOUT_SECONDS: float = float(
        os.environ.get("REQUEST_TIMEOUT_SECONDS", "6")
    )
    ENABLE_SAMPLE_FALLBACK: bool = _as_bool(
        os.environ.get("ENABLE_SAMPLE_FALLBACK"), default=True
    )

    # Provider API settings (never expose secrets in templates or API responses)
    COURSERA_API_KEY: str = os.environ.get("COURSERA_API_KEY", "")
    COURSERA_BASE_URL: str = os.environ.get(
        "COURSERA_BASE_URL", "https://api.coursera.org/api/courses.v1"
    )

    UDEMY_CLIENT_ID: str = os.environ.get("UDEMY_CLIENT_ID", "")
    UDEMY_CLIENT_SECRET: str = os.environ.get("UDEMY_CLIENT_SECRET", "")
    UDEMY_BASE_URL: str = os.environ.get(
        "UDEMY_BASE_URL", "https://www.udemy.com/api-2.0/courses/"
    )

    MSLEARN_BASE_URL: str = os.environ.get(
        "MSLEARN_BASE_URL", "https://learn.microsoft.com/api/catalog/"
    )
