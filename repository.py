"""SQLite repository for courses, provider metadata, search logs, and response caching."""

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from models import Course


class CourseRepository:
    """Manages SQLite persistence matching the database ER schema."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        """Create Course, Provider, SearchLog, and CacheEntry tables if missing."""
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS Provider (
                    provider_id TEXT PRIMARY KEY,
                    provider_name TEXT NOT NULL,
                    base_url TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_status TEXT NOT NULL DEFAULT 'Not checked',
                    mode TEXT NOT NULL DEFAULT 'sample'
                );

                CREATE TABLE IF NOT EXISTS Course (
                    course_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    description TEXT,
                    provider_id TEXT NOT NULL,
                    course_url TEXT NOT NULL,
                    price REAL,
                    currency TEXT,
                    is_free INTEGER,
                    duration TEXT,
                    duration_hours REAL,
                    level TEXT,
                    certificate_status INTEGER,
                    last_checked TEXT NOT NULL,
                    source_mode TEXT NOT NULL DEFAULT 'live',
                    FOREIGN KEY (provider_id) REFERENCES Provider(provider_id),
                    UNIQUE (provider_id, course_url)
                );

                CREATE TABLE IF NOT EXISTS SearchLog (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    keyword TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    result_count INTEGER NOT NULL,
                    status TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS CacheEntry (
                    cache_key TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                );
                """
            )

    def upsert_provider(
        self,
        provider_id: str,
        provider_name: str,
        base_url: str,
        mode: str,
        default_enabled: bool = True,
    ) -> None:
        """Register or update a provider configuration without overwriting user toggle."""
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT provider_id FROM Provider WHERE provider_id = ?",
                (provider_id,),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE Provider
                    SET provider_name = ?, base_url = ?, mode = ?
                    WHERE provider_id = ?
                    """,
                    (provider_name, base_url, mode, provider_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO Provider (provider_id, provider_name, base_url, enabled, last_status, mode)
                    VALUES (?, ?, ?, ?, 'Ready', ?)
                    """,
                    (provider_id, provider_name, base_url, 1 if default_enabled else 0, mode),
                )

    def get_providers(self) -> list[dict[str, Any]]:
        """Return all configured providers and their current status."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT provider_id, provider_name, base_url, enabled, last_status, mode FROM Provider ORDER BY provider_name"
            ).fetchall()
        return [
            {
                "provider_id": row["provider_id"],
                "provider_name": row["provider_name"],
                "base_url": row["base_url"],
                "enabled": bool(row["enabled"]),
                "last_status": row["last_status"],
                "mode": row["mode"],
            }
            for row in rows
        ]

    def is_provider_enabled(self, provider_id: str) -> bool:
        """Check whether a provider is enabled in configuration."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT enabled FROM Provider WHERE provider_id = ?",
                (provider_id,),
            ).fetchone()
        return bool(row["enabled"]) if row else True

    def set_provider_enabled(self, provider_id: str, enabled: bool) -> bool:
        """Enable or disable a provider."""
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE Provider SET enabled = ? WHERE provider_id = ?",
                (1 if enabled else 0, provider_id),
            )
            return cur.rowcount > 0

    def update_provider_status(self, provider_id: str, status: str) -> None:
        """Record the latest integration status for a provider."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE Provider SET last_status = ? WHERE provider_id = ?",
                (status, provider_id),
            )

    def save_courses(self, courses: list[Course]) -> None:
        """Persist normalized course records with duplicate detection on (provider_id, course_url)."""
        if not courses:
            return
        with self._connect() as conn:
            for c in courses:
                cert_val = (
                    None
                    if c.certificate_available is None
                    else (1 if c.certificate_available else 0)
                )
                free_val = None if c.is_free is None else (1 if c.is_free else 0)
                conn.execute(
                    """
                    INSERT INTO Course (
                        course_id, title, description, provider_id, course_url,
                        price, currency, is_free, duration, duration_hours,
                        level, certificate_status, last_checked, source_mode
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(provider_id, course_url) DO UPDATE SET
                        title = excluded.title,
                        description = excluded.description,
                        price = excluded.price,
                        currency = excluded.currency,
                        is_free = excluded.is_free,
                        duration = excluded.duration,
                        duration_hours = excluded.duration_hours,
                        level = excluded.level,
                        certificate_status = excluded.certificate_status,
                        last_checked = excluded.last_checked,
                        source_mode = excluded.source_mode
                    """,
                    (
                        c.course_id,
                        c.title,
                        c.description,
                        c.provider_id,
                        c.course_url,
                        c.price_amount,
                        c.currency,
                        free_val,
                        c.duration,
                        c.duration_hours,
                        c.level,
                        cert_val,
                        c.last_checked,
                        c.source_mode,
                    ),
                )

    def get_course_by_id(self, course_id: str) -> Course | None:
        """Retrieve a stored course by ID."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT c.*, p.provider_name
                FROM Course c
                JOIN Provider p ON c.provider_id = p.provider_id
                WHERE c.course_id = ?
                """,
                (course_id,),
            ).fetchone()
        if not row:
            return None
        return Course(
            course_id=row["course_id"],
            title=row["title"],
            description=row["description"] or "",
            provider=row["provider_name"],
            provider_id=row["provider_id"],
            course_url=row["course_url"],
            price_amount=row["price"],
            currency=row["currency"],
            is_free=None if row["is_free"] is None else bool(row["is_free"]),
            duration=row["duration"],
            duration_hours=row["duration_hours"],
            level=row["level"],
            certificate_available=(
                None
                if row["certificate_status"] is None
                else bool(row["certificate_status"])
            ),
            last_checked=row["last_checked"],
            source_mode=row["source_mode"],
        )

    def find_cached(self, cache_key: str) -> dict[str, Any] | None:
        """Return cached payload if present and not expired."""
        now = datetime.now(timezone.utc)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload, expires_at FROM CacheEntry WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if not row:
                return None
            expires_at = datetime.fromisoformat(row["expires_at"])
            if expires_at <= now:
                conn.execute("DELETE FROM CacheEntry WHERE cache_key = ?", (cache_key,))
                return None
        return json.loads(row["payload"])

    def save_cached(self, cache_key: str, payload: dict[str, Any], ttl_seconds: int) -> None:
        """Store a temporary response payload in CacheEntry."""
        if ttl_seconds <= 0:
            return
        now = datetime.now(timezone.utc)
        expires = now + timedelta(seconds=ttl_seconds)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO CacheEntry (cache_key, payload, created_at, expires_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload = excluded.payload,
                    created_at = excluded.created_at,
                    expires_at = excluded.expires_at
                """,
                (
                    cache_key,
                    json.dumps(payload),
                    now.isoformat(timespec="seconds"),
                    expires.isoformat(timespec="seconds"),
                ),
            )

    def purge_expired(self) -> int:
        """Delete expired cache entries and return number of removed rows."""
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM CacheEntry WHERE expires_at <= ?", (now,))
            return cur.rowcount

    def log_search(self, keyword: str, result_count: int, status: str) -> None:
        """Record aggregate search metadata without storing personal data."""
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO SearchLog (keyword, timestamp, result_count, status)
                VALUES (?, ?, ?, ?)
                """,
                (keyword, now, result_count, status),
            )

    def get_recent_logs(self, limit: int = 15) -> list[dict[str, Any]]:
        """Fetch recent search logs for diagnostics."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT log_id, keyword, timestamp, result_count, status FROM SearchLog ORDER BY log_id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
