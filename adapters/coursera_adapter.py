"""Coursera provider adapter with official API support and controlled sample fallback."""

from typing import Any

import requests

from adapters.base import AdapterResult, ProviderAdapter
from adapters.sample_catalog import search_sample_dataset
from models import Course, FilterCriteria
from normalizer import DataNormalizer


class CourseraAdapter(ProviderAdapter):
    """Adapter for Coursera courses."""

    provider_id = "coursera"
    provider_name = "Coursera"

    def __init__(
        self,
        api_key: str = "",
        base_url: str = "https://api.coursera.org/api/courses.v1",
        timeout: float = 6.0,
        enable_sample_fallback: bool = True,
        normalizer: DataNormalizer | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url
        self.timeout = timeout
        self.enable_sample_fallback = enable_sample_fallback
        self.normalizer = normalizer or DataNormalizer()

    def mode(self) -> str:
        return "live" if bool(self.api_key) else "sample"

    def is_available(self) -> bool:
        if not self.api_key:
            return self.enable_sample_fallback
        try:
            resp = requests.get(
                self.base_url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                params={"q": "search", "query": "python", "limit": 1},
                timeout=min(self.timeout, 4.0),
            )
            return resp.status_code == 200
        except requests.RequestException:
            return False

    def search(self, criteria: FilterCriteria) -> AdapterResult:
        if not self.api_key:
            if not self.enable_sample_fallback:
                return AdapterResult(
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    status="unconfigured",
                    message="Coursera API key is not configured.",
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
                message="Using controlled sample dataset (no Coursera API key configured).",
                mode="sample",
            )

        try:
            resp = requests.get(
                self.base_url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                params={
                    "q": "search",
                    "query": criteria.keyword,
                    "fields": "name,slug,description,workload,primaryLanguages",
                    "limit": 20,
                },
                timeout=self.timeout,
            )
            if resp.status_code in (401, 403):
                return AdapterResult(
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    status="error",
                    message="Coursera API authentication failed.",
                    mode="live",
                )
            if resp.status_code == 429:
                return AdapterResult(
                    provider_id=self.provider_id,
                    provider_name=self.provider_name,
                    status="error",
                    message="Coursera API rate limit exceeded.",
                    mode="live",
                )
            resp.raise_for_status()
            payload = resp.json()
        except requests.Timeout:
            return AdapterResult(
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                status="timeout",
                message="Coursera API request timed out.",
                mode="live",
            )
        except (requests.RequestException, ValueError):
            return AdapterResult(
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                status="error",
                message="Coursera API could not be reached or returned invalid data.",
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
        elements = raw.get("elements") or []
        courses: list[Course] = []
        for el in elements:
            if not isinstance(el, dict):
                continue
            slug = el.get("slug") or el.get("id")
            if not slug or not el.get("name"):
                continue
            raw_course = {
                "id": el.get("id") or slug,
                "title": el.get("name"),
                "description": el.get("description") or "",
                "url": f"https://www.coursera.org/learn/{slug}",
                "duration": el.get("workload"),
                "level": el.get("level"),
                "is_free": el.get("is_free"),
                "price_amount": el.get("price_amount"),
                "currency": el.get("currency"),
                "certificate_available": el.get("certificate_available"),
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
