"""Udemy provider adapter with official API support and controlled sample fallback."""

from typing import Any

import requests

from adapters.base import AdapterResult, ProviderAdapter
from adapters.sample_catalog import search_sample_dataset
from models import Course, FilterCriteria
from normalizer import DataNormalizer


class UdemyAdapter(ProviderAdapter):
    """Adapter for Udemy courses."""

    provider_id = "udemy"
    provider_name = "Udemy"

    def __init__(
        self,
        client_id: str = "",
        client_secret: str = "",
        base_url: str = "https://www.udemy.com/api-2.0/courses/",
        timeout: float = 6.0,
        enable_sample_fallback: bool = True,
        normalizer: DataNormalizer | None = None,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.base_url = base_url
        self.timeout = timeout
        self.enable_sample_fallback = enable_sample_fallback
        self.normalizer = normalizer or DataNormalizer()

    def _has_credentials(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def mode(self) -> str:
        return "live" if self._has_credentials() else "sample"

    def is_available(self) -> bool:
        if not self._has_credentials():
            return self.enable_sample_fallback
        try:
            resp = requests.get(
                self.base_url,
                auth=(self.client_id, self.client_secret),
                params={"search": "python", "page_size": 1},
                timeout=min(self.timeout, 4.0),
            )
            return resp.status_code == 200
        except requests.RequestException:
            return False

    def search(self, criteria: FilterCriteria) -> AdapterResult:
        if not self._has_credentials():
            if not self.enable_sample_fallback:
                return AdapterResult(
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    status="unconfigured",
                    message="Udemy API credentials are not configured.",
                    mode="live",
                )
            sample_raw = search_sample_dataset(self.provider_id, criteria.keyword)
            courses = [
                self.normalizer.normalize(
                    item,
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    source_mode="sample",
                )
                for item in sample_raw
            ]
            return AdapterResult(
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                courses=courses,
                status="ok",
                message="Using controlled sample dataset (no Udemy API credentials configured).",
                mode="sample",
            )

        try:
            resp = requests.get(
                self.base_url,
                auth=(self.client_id, self.client_secret),
                params={"search": criteria.keyword, "page_size": 20},
                timeout=self.timeout,
            )
            if resp.status_code in (401, 403):
                return AdapterResult(
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    status="error",
                    message="Udemy API authentication failed.",
                    mode="live",
                )
            if resp.status_code == 429:
                return AdapterResult(
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    status="error",
                    message="Udemy API rate limit exceeded.",
                    mode="live",
                )
            resp.raise_for_status()
            payload = resp.json()
        except requests.Timeout:
            return AdapterResult(
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                status="timeout",
                message="Udemy API request timed out.",
                mode="live",
            )
        except (requests.RequestException, ValueError):
            return AdapterResult(
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                status="error",
                message="Udemy API could not be reached or returned invalid data.",
                mode="live",
            )

        return AdapterResult(
            provider_id=self.provider_id,
            provider_name=self.provider_name,
            courses=self.parse_response(payload),
            status="ok",
            mode="live",
        )

    def parse_response(self, raw: Any) -> list[Course]:
        if not isinstance(raw, dict):
            return []
        results = raw.get("results") or []
        courses: list[Course] = []
        for item in results:
            if not isinstance(item, dict) or not item.get("title"):
                continue
            rel_url = str(item.get("url") or "")
            full_url = (
                rel_url
                if rel_url.startswith("http")
                else f"https://www.udemy.com{rel_url}"
            )
            is_paid = item.get("is_paid")
            raw_course = {
                "id": item.get("id") or full_url,
                "title": item.get("title"),
                "description": item.get("headline") or "",
                "url": full_url,
                "price": item.get("price"),
                "is_free": None if is_paid is None else (not bool(is_paid)),
                "duration": item.get("content_info"),
                "level": item.get("instructional_level"),
                "certificate_available": True if is_paid else None,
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
