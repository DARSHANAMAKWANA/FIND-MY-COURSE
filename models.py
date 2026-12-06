"""Domain models for Find My Course matching the system class diagram and schema."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


NOT_AVAILABLE = "Not available"
NOT_SPECIFIED = "Not specified"


@dataclass
class Course:
    """Normalized internal representation of an online course."""

    course_id: str
    title: str
    description: str
    provider: str
    provider_id: str
    course_url: str
    price_amount: float | None = None
    currency: str | None = None
    is_free: bool | None = None
    duration: str | None = None
    duration_hours: float | None = None
    level: str | None = None
    certificate_available: bool | None = None
    last_checked: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    source_mode: str = "live"

    def get_details(self) -> dict[str, Any]:
        """Return full normalized course details with safe fallback labels."""
        return self.to_dict()

    def get_course_url(self) -> str:
        """Return the direct link to the official course page."""
        return self.course_url

    def price_display(self) -> str:
        """Format price safely without inventing unavailable pricing."""
        if self.is_free is True:
            return "Free"
        if self.price_amount is not None:
            if self.price_amount == 0:
                return "Free"
            curr = self.currency or "USD"
            return f"{curr} {self.price_amount:.2f}"
        if self.is_free is False:
            return "Paid (price not specified)"
        return NOT_AVAILABLE

    def certificate_display(self) -> str:
        """Format certificate availability without guessing."""
        if self.certificate_available is True:
            return "Available"
        if self.certificate_available is False:
            return "Not included"
        return NOT_SPECIFIED

    def to_dict(self) -> dict[str, Any]:
        """Serialize course for JSON responses and template rendering."""
        return {
            "course_id": self.course_id,
            "title": self.title or NOT_SPECIFIED,
            "description": self.description or NOT_AVAILABLE,
            "provider": self.provider,
            "provider_id": self.provider_id,
            "course_url": self.course_url,
            "price_amount": self.price_amount,
            "currency": self.currency,
            "is_free": self.is_free,
            "price_display": self.price_display(),
            "duration": self.duration or NOT_SPECIFIED,
            "duration_hours": self.duration_hours,
            "level": self.level or NOT_SPECIFIED,
            "certificate_available": self.certificate_available,
            "certificate_display": self.certificate_display(),
            "last_checked": self.last_checked,
            "source_mode": self.source_mode,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Course":
        """Reconstruct a Course instance from cached JSON or database dict."""
        return cls(
            course_id=data["course_id"],
            title=data["title"],
            description=data.get("description") or NOT_AVAILABLE,
            provider=data["provider"],
            provider_id=data["provider_id"],
            course_url=data["course_url"],
            price_amount=data.get("price_amount"),
            currency=data.get("currency"),
            is_free=data.get("is_free"),
            duration=None if data.get("duration") == NOT_SPECIFIED else data.get("duration"),
            duration_hours=data.get("duration_hours"),
            level=None if data.get("level") == NOT_SPECIFIED else data.get("level"),
            certificate_available=data.get("certificate_available"),
            last_checked=data.get(
                "last_checked",
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            ),
            source_mode=data.get("source_mode", "live"),
        )


@dataclass
class FilterCriteria:
    """Validated user search query and filter criteria."""

    keyword: str = ""
    providers: list[str] = field(default_factory=list)
    price_type: str = "all"  # "all", "free", "paid"
    max_price: float | None = None
    level: str = "all"  # "all", "beginner", "intermediate", "advanced"
    duration_bucket: str = "all"  # "all", "short", "medium", "long"
    certificate: str = "all"  # "all", "yes", "no"
    sort_by: str = "relevance"  # "relevance", "price_asc", "price_desc", "duration_asc", "title_asc"

    VALID_PRICE_TYPES = {"all", "free", "paid"}
    VALID_LEVELS = {"all", "beginner", "intermediate", "advanced"}
    VALID_DURATIONS = {"all", "short", "medium", "long"}
    VALID_CERTIFICATES = {"all", "yes", "no"}
    VALID_SORTS = {"relevance", "price_asc", "price_desc", "duration_asc", "title_asc"}

    def validate(self) -> tuple[bool, str | None]:
        """Validate search keyword and filter selections."""
        cleaned = self.keyword.strip()
        if not cleaned:
            return False, "Please enter a course topic or keyword to search."
        if len(cleaned) > 120:
            return False, "Search keyword must be 120 characters or fewer."
        if self.price_type not in self.VALID_PRICE_TYPES:
            return False, "Invalid price filter selection."
        if self.max_price is not None and self.max_price < 0:
            return False, "Maximum price cannot be negative."
        if self.level not in self.VALID_LEVELS:
            return False, "Invalid course level selection."
        if self.duration_bucket not in self.VALID_DURATIONS:
            return False, "Invalid duration filter selection."
        if self.certificate not in self.VALID_CERTIFICATES:
            return False, "Invalid certificate filter selection."
        if self.sort_by not in self.VALID_SORTS:
            return False, "Invalid sort option."
        self.keyword = cleaned
        return True, None

    def matches(self, course: Course) -> bool:
        """Check whether a normalized course matches all active filters.

        Unknown fields never pass a strict filter requirement so results remain
        accurate and unverified fields are not guessed.
        """
        if self.providers and course.provider_id not in self.providers:
            return False

        if self.price_type == "free":
            if course.is_free is not True and course.price_amount != 0:
                return False
        elif self.price_type == "paid":
            if course.is_free is True:
                return False
            if course.is_free is None and (course.price_amount is None or course.price_amount <= 0):
                return False

        if self.max_price is not None:
            if course.is_free is True:
                pass
            elif course.price_amount is None or course.price_amount > self.max_price:
                return False

        if self.level != "all":
            if not course.level or course.level.lower() != self.level:
                return False

        if self.duration_bucket != "all":
            hours = course.duration_hours
            if hours is None:
                return False
            if self.duration_bucket == "short" and hours >= 5:
                return False
            if self.duration_bucket == "medium" and (hours < 5 or hours > 20):
                return False
            if self.duration_bucket == "long" and hours <= 20:
                return False

        if self.certificate == "yes" and course.certificate_available is not True:
            return False
        if self.certificate == "no" and course.certificate_available is not False:
            return False

        return True

    def cache_key(self) -> str:
        """Build a deterministic cache key for query + selected providers."""
        prov_part = ",".join(sorted(self.providers)) if self.providers else "all"
        return f"q={self.keyword.lower()}|p={prov_part}"
