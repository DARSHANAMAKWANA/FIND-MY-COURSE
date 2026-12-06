"""Base interface and result types for modular provider adapters."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from models import Course, FilterCriteria


@dataclass
class AdapterResult:
    """Result returned by a single provider adapter execution."""

    provider_id: str
    provider_name: str
    courses: list[Course] = field(default_factory=list)
    status: str = "ok"  # "ok", "error", "timeout", "unconfigured"
    message: str | None = None
    mode: str = "live"  # "live" or "sample"


class ProviderAdapter(ABC):
    """Common interface every course provider adapter must implement."""

    provider_id: str
    provider_name: str
    base_url: str

    @abstractmethod
    def mode(self) -> str:
        """Return 'live' when using an external API or 'sample' for controlled sample data."""

    @abstractmethod
    def search(self, criteria: FilterCriteria) -> AdapterResult:
        """Fetch and normalize courses matching the search criteria."""

    @abstractmethod
    def parse_response(self, raw: Any) -> list[Course]:
        """Convert raw provider response into normalized Course instances."""

    @abstractmethod
    def is_available(self) -> bool:
        """Check whether the provider integration is currently reachable/configured."""
