"""Controlled sample adapter representing university/open-courseware listings (edX sample)."""

from typing import Any

from adapters.base import AdapterResult, ProviderAdapter
from adapters.sample_catalog import search_sample_dataset
from models import Course, FilterCriteria
from normalizer import DataNormalizer


class EdxSampleAdapter(ProviderAdapter):
    """Sample dataset adapter for edX / open-courseware comparisons."""

    provider_id = "edx_sample"
    provider_name = "edX (Sample Catalog)"
    base_url = "https://www.edx.org"

    def __init__(
        self,
        enable_sample_fallback: bool = True,
        normalizer: DataNormalizer | None = None,
    ) -> None:
        self.enable_sample_fallback = enable_sample_fallback
        self.normalizer = normalizer or DataNormalizer()

    def mode(self) -> str:
        return "sample"

    def is_available(self) -> bool:
        return self.enable_sample_fallback

    def search(self, criteria: FilterCriteria) -> AdapterResult:
        if not self.enable_sample_fallback:
            return AdapterResult(
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                status="unconfigured",
                message="Sample fallback is disabled.",
                mode="sample",
            )
        raw_items = search_sample_dataset(self.provider_id, criteria.keyword)
        return AdapterResult(
            provider_id=self.provider_id,
            provider_name=self.provider_name,
            courses=self.parse_response(raw_items),
            status="ok",
            message="Using controlled open-courseware sample dataset.",
            mode="sample",
        )

    def parse_response(self, raw: Any) -> list[Course]:
        if not isinstance(raw, list):
            return []
        return [
            self.normalizer.normalize(
                item,
                provider_id=self.provider_id,
                provider_name=self.provider_name,
                source_mode="sample",
            )
            for item in raw
            if isinstance(item, dict)
        ]
