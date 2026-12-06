"""Adapter for the official public Microsoft Learn Catalog API."""

from typing import Any

import requests

from adapters.base import AdapterResult, ProviderAdapter
from models import Course, FilterCriteria
from normalizer import DataNormalizer


class MicrosoftLearnAdapter(ProviderAdapter):
    """Queries the public Microsoft Learn Catalog API (no API key required)."""

    provider_id = "mslearn"
    provider_name = "Microsoft Learn"

    def __init__(
        self,
        base_url: str = "https://learn.microsoft.com/api/catalog/",
        timeout: float = 6.0,
        normalizer: DataNormalizer | None = None,
    ) -> None:
        self.base_url = base_url
        self.timeout = timeout
        self.normalizer = normalizer or DataNormalizer()

    def mode(self) -> str:
        return "live"

    def is_available(self) -> bool:
        try:
            resp = requests.get(
                self.base_url,
                params={"type": "modules", "locale": "en-us"},
                timeout=min(self.timeout, 4.0),
                stream=True,
            )
            resp.close()
            return resp.status_code == 200
        except requests.RequestException:
            return False

    def search(self, criteria: FilterCriteria) -> AdapterResult:
        try:
            resp = requests.get(
                self.base_url,
                params={"type": "learningPaths,modules", "locale": "en-us"},
                timeout=self.timeout,
            )
            if resp.status_code == 429:
                return AdapterResult(
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    status="error",
                    message="Microsoft Learn API rate limit reached. Please try again shortly.",
                    mode=self.mode(),
                )
            resp.raise_for_status()
            data = resp.json()
        except requests.Timeout:
            return AdapterResult(
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                status="timeout",
                message="Microsoft Learn API timed out.",
                mode=self.mode(),
            )
        except (requests.RequestException, ValueError) as exc:
            return AdapterResult(
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                status="error",
                message=f"Microsoft Learn unavailable ({type(exc).__name__}).",
                mode=self.mode(),
            )

        all_courses = self.parse_response(data)
        tokens = [t for t in criteria.keyword.lower().split() if t]
        filtered = [
            c
            for c in all_courses
            if all(tok in f"{c.title} {c.description}".lower() for tok in tokens)
        ]
        # Limit live catalog matches to keep response focused and readable
        return AdapterResult(
            provider_id=self.provider_id,
            provider_name=self.provider_name,
            courses=filtered[:25],
            status="ok",
            mode=self.mode(),
        )

    def parse_response(self, raw: Any) -> list[Course]:
        if not isinstance(raw, dict):
            return []

        items: list[dict[str, Any]] = []
        items.extend(raw.get("learningPaths") or [])
        items.extend(raw.get("modules") or [])

        courses: list[Course] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            title = item.get("title")
            url = item.get("url")
            if not title or not url:
                continue

            raw_course = {
                "id": item.get("uid") or url,
                "title": title,
                "description": item.get("summary") or "",
                "url": url,
                "is_free": True,
                "price_amount": 0.0,
                "currency": "USD",
                "duration_minutes": item.get("duration_in_minutes"),
                "level": item.get("levels"),
                # Microsoft Learn modules/paths do not issue formal paid certificates
                "certificate_available": None,
            }
            courses.append(
                self.normalizer.normalize(
                    raw_course,
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    source_mode="live",
                )
            )
        return courses
