"""SearchController coordinating validation, parallel adapter calls, caching, filtering, and sorting."""

import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from typing import Any

from adapters.base import AdapterResult, ProviderAdapter
from models import Course, FilterCriteria
from repository import CourseRepository


class SearchController:
    """Coordinates the end-to-end course search and comparison workflow."""

    def __init__(
        self,
        adapters: list[ProviderAdapter],
        repository: CourseRepository,
        cache_ttl_seconds: int = 300,
        adapter_timeout_seconds: float = 8.0,
    ) -> None:
        self.adapters = {adapter.provider_id: adapter for adapter in adapters}
        self.repository = repository
        self.cache_ttl_seconds = cache_ttl_seconds
        self.adapter_timeout_seconds = adapter_timeout_seconds
        self._register_providers()

    def _register_providers(self) -> None:
        for adapter in self.adapters.values():
            self.repository.upsert_provider(
                provider_id=adapter.provider_id,
                provider_name=adapter.provider_name,
                base_url=adapter.base_url,
                mode=adapter.mode(),
            )

    def handle_search(self, criteria: FilterCriteria) -> dict[str, Any]:
        """Validate criteria, collect normalized results, apply filters & sorting."""
        is_valid, error_msg = criteria.validate()
        if not is_valid:
            return {
                "ok": False,
                "error": error_msg,
                "courses": [],
                "total": 0,
                "provider_statuses": [],
                "cached": False,
            }

        active_adapters = self._select_active_adapters(criteria.providers)
        if not active_adapters:
            return {
                "ok": False,
                "error": "No enabled providers match your selection. Enable at least one provider.",
                "courses": [],
                "total": 0,
                "provider_statuses": [],
                "cached": False,
            }

        active_ids = sorted(a.provider_id for a in active_adapters)
        cache_key = f"q={criteria.keyword.lower()}|p={','.join(active_ids)}"
        cached_payload = self.repository.find_cached(cache_key)
        used_cache = False

        if cached_payload is not None:
            raw_courses = [Course.from_dict(c) for c in cached_payload.get("courses", [])]
            provider_statuses = cached_payload.get("provider_statuses", [])
            used_cache = True
        else:
            raw_courses, provider_statuses = self.collect_results(active_adapters, criteria)
            if raw_courses:
                self.repository.save_courses(raw_courses)
                # Cache only when at least one provider responded successfully
                if any(ps["status"] == "ok" for ps in provider_statuses):
                    self.repository.save_cached(
                        cache_key,
                        {
                            "courses": [c.to_dict() for c in raw_courses],
                            "provider_statuses": provider_statuses,
                        },
                        self.cache_ttl_seconds,
                    )

        filtered = [c for c in raw_courses if criteria.matches(c)]
        sorted_courses = self._sort_courses(filtered, criteria.sort_by, criteria.keyword)

        status_summary = (
            "ok"
            if any(ps["status"] == "ok" for ps in provider_statuses)
            else "no_sources_available"
        )
        self.repository.log_search(criteria.keyword, len(sorted_courses), status_summary)

        return {
            "ok": True,
            "error": None,
            "courses": [c.to_dict() for c in sorted_courses],
            "total": len(sorted_courses),
            "unfiltered_total": len(raw_courses),
            "provider_statuses": provider_statuses,
            "cached": used_cache,
        }

    def _select_active_adapters(self, requested_providers: list[str]) -> list[ProviderAdapter]:
        selected: list[ProviderAdapter] = []
        for pid, adapter in self.adapters.items():
            if not self.repository.is_provider_enabled(pid):
                continue
            if requested_providers and pid not in requested_providers:
                continue
            selected.append(adapter)
        return selected

    def collect_results(
        self, adapters: list[ProviderAdapter], criteria: FilterCriteria
    ) -> tuple[list[Course], list[dict[str, Any]]]:
        """Run provider adapters in parallel (fork/join) while isolating failures."""
        collected: list[Course] = []
        statuses: list[dict[str, Any]] = []

        executor = ThreadPoolExecutor(max_workers=max(1, len(adapters)))
        try:
            future_map = {
                executor.submit(adapter.search, criteria): adapter
                for adapter in adapters
            }
            deadline = time.monotonic() + self.adapter_timeout_seconds

            for future, adapter in future_map.items():
                remaining = max(0.0, deadline - time.monotonic())
                try:
                    result: AdapterResult = future.result(timeout=remaining)
                except FuturesTimeout:
                    future.cancel()
                    result = AdapterResult(
                        provider_id=adapter.provider_id,
                        provider_name=adapter.provider_name,
                        status="timeout",
                        message=f"{adapter.provider_name} timed out.",
                        mode=adapter.mode(),
                    )
                except Exception as exc:  # Defensive isolation per NFR Reliability
                    result = AdapterResult(
                        provider_id=adapter.provider_id,
                        provider_name=adapter.provider_name,
                        status="error",
                        message=f"{adapter.provider_name} encountered an error ({type(exc).__name__}).",
                        mode=adapter.mode(),
                    )

                collected.extend(result.courses)
                status_text = (
                    f"OK ({len(result.courses)} found)"
                    if result.status == "ok"
                    else f"{result.status.upper()}: {result.message or 'Unavailable'}"
                )
                self.repository.update_provider_status(adapter.provider_id, status_text)
                statuses.append(
                    {
                        "provider_id": result.provider_id,
                        "provider_name": result.provider_name,
                        "status": result.status,
                        "count": len(result.courses),
                        "message": result.message,
                        "mode": result.mode,
                    }
                )
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

        return collected, statuses

    def _sort_courses(
        self, courses: list[Course], sort_by: str, keyword: str
    ) -> list[Course]:
        """Sort normalized courses safely when attributes may be missing."""
        if sort_by == "price_asc":
            return sorted(
                courses,
                key=lambda c: (
                    0 if c.is_free else (1 if c.price_amount is not None else 2),
                    c.price_amount if c.price_amount is not None else float("inf"),
                    c.title.lower(),
                ),
            )
        if sort_by == "price_desc":
            return sorted(
                courses,
                key=lambda c: (
                    0 if c.price_amount is not None else 1,
                    -(c.price_amount if c.price_amount is not None else -1.0),
                    c.title.lower(),
                ),
            )
        if sort_by == "duration_asc":
            return sorted(
                courses,
                key=lambda c: (
                    0 if c.duration_hours is not None else 1,
                    c.duration_hours if c.duration_hours is not None else float("inf"),
                    c.title.lower(),
                ),
            )
        if sort_by == "title_asc":
            return sorted(courses, key=lambda c: c.title.lower())

        # Default: relevance (title keyword match score + live/complete metadata tie-break)
        tokens = [t for t in keyword.lower().split() if t]

        def relevance_key(c: Course) -> tuple[int, int, int, str]:
            title_low = c.title.lower()
            exact = 1 if keyword.lower() in title_low else 0
            token_hits = sum(1 for t in tokens if t in title_low)
            completeness = sum(
                1
                for val in (c.duration, c.level, c.is_free, c.certificate_available)
                if val is not None
            )
            return (-exact, -token_hits, -completeness, title_low)

        return sorted(courses, key=relevance_key)

    def check_provider_health(self) -> list[dict[str, Any]]:
        """Run availability checks for every configured provider."""
        results: list[dict[str, Any]] = []
        for pid, adapter in self.adapters.items():
            available = False
            try:
                available = adapter.is_available()
            except Exception:
                available = False
            status_label = "Available" if available else "Unavailable"
            self.repository.update_provider_status(pid, status_label)
            results.append(
                {
                    "provider_id": pid,
                    "provider_name": adapter.provider_name,
                    "available": available,
                    "mode": adapter.mode(),
                }
            )
        return results
