"""Automated tests aligned with Section 20 (Testing Strategy) of Find My Course."""

import time
from typing import Any

import pytest

from adapters.base import AdapterResult, ProviderAdapter
from app import create_app
from config import Config
from models import Course, FilterCriteria, NOT_AVAILABLE, NOT_SPECIFIED
from normalizer import DataNormalizer
from repository import CourseRepository


class HealthyMockAdapter(ProviderAdapter):
    """Mock provider returning deterministic courses including one with missing fields."""

    provider_id = "mock_healthy"
    provider_name = "Healthy Provider"
    base_url = "https://example.org/courses"

    def mode(self) -> str:
        return "sample"

    def is_available(self) -> bool:
        return True

    def parse_response(self, raw: Any) -> list[Course]:
        return []

    def search(self, criteria: FilterCriteria) -> AdapterResult:
        normalizer = DataNormalizer()
        courses = [
            normalizer.normalize(
                {
                    "id": "py-free-beg",
                    "title": "Python Basics for Students",
                    "description": "Learn Python variables, loops, and functions.",
                    "url": "https://example.org/python-basics",
                    "is_free": True,
                    "price_amount": 0,
                    "currency": "USD",
                    "duration": "4 hours",
                    "level": "Beginner",
                    "certificate_available": True,
                },
                self.provider_id,
                self.provider_name,
                source_mode="sample",
            ),
            normalizer.normalize(
                {
                    "id": "py-missing",
                    "title": "Python Data Structures",
                    "description": "Intermediate Python data structures.",
                    "url": "https://example.org/python-ds",
                    "is_free": False,
                    "price_amount": None,
                    "duration": None,
                    "level": None,
                    "certificate_available": None,
                },
                self.provider_id,
                self.provider_name,
                source_mode="sample",
            ),
        ]
        matched = [
            c
            for c in courses
            if criteria.keyword.lower() in f"{c.title} {c.description}".lower()
        ]
        return AdapterResult(
            provider_id=self.provider_id,
            provider_name=self.provider_name,
            courses=matched,
            status="ok",
            mode="sample",
        )


class FailingMockAdapter(ProviderAdapter):
    """Mock provider that simulates an unexpected adapter failure."""

    provider_id = "mock_failing"
    provider_name = "Failing Provider"
    base_url = "https://failing.example.org"

    def mode(self) -> str:
        return "live"

    def is_available(self) -> bool:
        return False

    def parse_response(self, raw: Any) -> list[Course]:
        return []

    def search(self, criteria: FilterCriteria) -> AdapterResult:
        raise RuntimeError("Simulated upstream failure")


class SlowTimeoutMockAdapter(ProviderAdapter):
    """Mock provider that simulates a slow response exceeding timeout."""

    provider_id = "mock_slow"
    provider_name = "Slow Provider"
    base_url = "https://slow.example.org"

    def mode(self) -> str:
        return "live"

    def is_available(self) -> bool:
        return False

    def parse_response(self, raw: Any) -> list[Course]:
        return []

    def search(self, criteria: FilterCriteria) -> AdapterResult:
        time.sleep(3.0)
        return AdapterResult(
            provider_id=self.provider_id,
            provider_name=self.provider_name,
            status="ok",
        )


@pytest.fixture()
def client(tmp_path):
    db_file = str(tmp_path / "test_fmc.db")
    cfg = Config(
        SECRET_KEY="test-secret-do-not-leak",
        DATABASE_PATH=db_file,
        CACHE_TTL_SECONDS=60,
        REQUEST_TIMEOUT_SECONDS=0.5,
        COURSERA_API_KEY="super-secret-coursera-key",
        UDEMY_CLIENT_SECRET="super-secret-udemy-key",
    )
    app = create_app(
        cfg=cfg,
        adapters=[HealthyMockAdapter(), FailingMockAdapter()],
    )
    app.config["TESTING"] = True
    return app.test_client()


def test_search_python_returns_results_despite_failing_provider(client):
    """Section 20: Search + Provider failure isolation."""
    resp = client.get("/api/search?q=Python")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert data["total"] == 2

    statuses = {s["provider_id"]: s for s in data["provider_statuses"]}
    assert statuses["mock_healthy"]["status"] == "ok"
    assert statuses["mock_failing"]["status"] == "error"


def test_empty_query_returns_validation_error(client):
    """Section 20: Empty query returns helpful validation message."""
    resp = client.get("/api/search?q=   ")
    assert resp.status_code == 400
    data = resp.get_json()
    assert data["ok"] is False
    assert "keyword" in data["error"].lower()


def test_filters_free_and_beginner(client):
    """Section 20: Filters only match courses meeting known filter values."""
    resp = client.get("/api/search?q=Python&price_type=free&level=beginner")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total"] == 1
    assert data["courses"][0]["title"] == "Python Basics for Students"


def test_missing_data_not_guessed(client):
    """Section 20: Missing duration/price/level/certificate shown as Not available/Not specified."""
    resp = client.get("/api/search?q=Data+Structures")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total"] == 1
    course = data["courses"][0]
    assert course["duration"] == NOT_SPECIFIED
    assert course["level"] == NOT_SPECIFIED
    assert course["certificate_display"] == NOT_SPECIFIED
    assert course["price_display"] == "Paid (price not specified)"
    assert course["course_url"] == "https://example.org/python-ds"


def test_timeout_handling(tmp_path):
    """Section 20: Slow provider timeout is handled cleanly without blocking healthy results."""
    cfg = Config(
        DATABASE_PATH=str(tmp_path / "timeout.db"),
        REQUEST_TIMEOUT_SECONDS=0.1,
    )
    app = create_app(
        cfg=cfg,
        adapters=[HealthyMockAdapter(), SlowTimeoutMockAdapter()],
    )
    app.config["TESTING"] = True
    test_client = app.test_client()

    resp = test_client.get("/api/search?q=Python")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total"] == 2
    statuses = {s["provider_id"]: s for s in data["provider_statuses"]}
    assert statuses["mock_slow"]["status"] == "timeout"


def test_credential_safety_no_secrets_in_responses(client):
    """Section 20: API secrets must never appear in HTML or API responses."""
    for path in ("/", "/admin", "/api/providers", "/api/search?q=Python"):
        resp = client.get(path)
        body = resp.get_data(as_text=True)
        assert "super-secret-coursera-key" not in body
        assert "super-secret-udemy-key" not in body
        assert "test-secret-do-not-leak" not in body


def test_provider_toggle_and_cache(client):
    """Administrator can disable a provider; repeated searches hit cache."""
    # First search populates cache
    first = client.get("/api/search?q=Python").get_json()
    assert first["cached"] is False

    # Second search uses cache
    second = client.get("/api/search?q=Python").get_json()
    assert second["cached"] is True

    # Disable healthy provider
    toggle_resp = client.post(
        "/api/providers/mock_healthy/toggle",
        json={"enabled": False},
    )
    assert toggle_resp.status_code == 200

    # New search with only failing provider enabled
    after_disable = client.get("/api/search?q=Python").get_json()
    assert after_disable["total"] == 0


def test_normalizer_maps_fields_consistently():
    normalizer = DataNormalizer()
    c = normalizer.normalize(
        {
            "id": "101",
            "title": "Intro to SQL",
            "url": "https://example.org/sql",
            "duration_minutes": 90,
            "level": "Introductory",
            "price": "$19.99",
            "certificate_available": "yes",
        },
        provider_id="demo",
        provider_name="Demo",
    )
    assert c.level == "Beginner"
    assert c.duration == "1.5 hours"
    assert c.duration_hours == 1.5
    assert c.price_amount == 19.99
    assert c.currency == "USD"
    assert c.is_free is False
    assert c.certificate_available is True


def test_repository_cache_purge(tmp_path):
    repo = CourseRepository(str(tmp_path / "repo.db"))
    repo.save_cached("expired_key", {"courses": []}, ttl_seconds=1)
    time.sleep(1.1)
    removed = repo.purge_expired()
    assert removed >= 1
    assert repo.find_cached("expired_key") is None
