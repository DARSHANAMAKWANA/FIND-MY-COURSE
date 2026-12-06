"""Data normalization utilities converting raw provider data to Course objects."""

import re
from datetime import datetime, timezone
from typing import Any

from models import Course


class DataNormalizer:
    """Maps heterogeneous provider payloads into the common Course schema."""

    LEVEL_MAP = {
        "beginner": "Beginner",
        "introductory": "Beginner",
        "intro": "Beginner",
        "foundation": "Beginner",
        "fundamentals": "Beginner",
        "all levels": "All Levels",
        "intermediate": "Intermediate",
        "advanced": "Advanced",
        "expert": "Advanced",
    }

    def normalize(
        self,
        raw: dict[str, Any],
        provider_id: str,
        provider_name: str,
        source_mode: str = "live",
    ) -> Course:
        """Convert a raw course dictionary into a normalized Course object."""
        raw_id = str(raw.get("id") or raw.get("course_id") or raw.get("uid") or "").strip()
        title = str(raw.get("title") or raw.get("name") or "").strip()
        course_url = str(raw.get("url") or raw.get("course_url") or "").strip()
        if not raw_id:
            raw_id = f"{provider_id}-{abs(hash(title or course_url))}"
        elif not raw_id.startswith(f"{provider_id}:"):
            raw_id = f"{provider_id}:{raw_id}"

        description = str(
            raw.get("description") or raw.get("summary") or raw.get("headline") or ""
        ).strip()
        if len(description) > 450:
            description = description[:447].rstrip() + "..."

        price_amount, currency, is_free = self.map_price(raw)
        duration_text, duration_hours = self.map_duration(
            raw.get("duration") or raw.get("duration_minutes") or raw.get("workload")
        )
        level = self.map_level(raw.get("level") or raw.get("difficulty"))
        certificate_available = self.map_certificate(raw.get("certificate_available"))

        return Course(
            course_id=raw_id,
            title=title or "Untitled Course",
            description=description,
            provider=provider_name,
            provider_id=provider_id,
            course_url=course_url,
            price_amount=price_amount,
            currency=currency,
            is_free=is_free,
            duration=duration_text,
            duration_hours=duration_hours,
            level=level,
            certificate_available=certificate_available,
            last_checked=raw.get("last_checked")
            or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            source_mode=source_mode,
        )

    def map_level(self, raw_level: Any) -> str | None:
        """Normalize provider difficulty labels without guessing missing values."""
        if raw_level is None:
            return None
        if isinstance(raw_level, list):
            raw_level = raw_level[0] if raw_level else None
        if raw_level is None:
            return None

        text = str(raw_level).strip()
        if not text:
            return None

        lowered = text.lower()
        for key, normalized in self.LEVEL_MAP.items():
            if key in lowered:
                return normalized
        return text.title()

    def map_duration(self, raw_duration: Any) -> tuple[str | None, float | None]:
        """Normalize duration text and extract approximate hours when parseable."""
        if raw_duration is None:
            return None, None

        if isinstance(raw_duration, (int, float)):
            minutes = float(raw_duration)
            if minutes <= 0:
                return None, None
            hours = round(minutes / 60.0, 1)
            if minutes < 60:
                return f"{int(round(minutes))} mins", hours
            return f"{hours:g} hours", hours

        text = str(raw_duration).strip()
        if not text:
            return None, None

        lowered = text.lower()
        hours_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h)\b", lowered)
        if hours_match:
            hours = float(hours_match.group(1))
            return text, round(hours, 1)

        mins_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:minutes?|mins?|m)\b", lowered)
        if mins_match:
            hours = round(float(mins_match.group(1)) / 60.0, 1)
            return text, hours

        weeks_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:weeks?|wks?)\b", lowered)
        if weeks_match:
            # Estimate ~4 hours/week only for numeric bucket approximation, keep original text
            hours = round(float(weeks_match.group(1)) * 4.0, 1)
            return text, hours

        return text, None

    def map_certificate(self, value: Any) -> bool | None:
        """Normalize certificate availability strictly from reliable source data."""
        if value is None:
            return None
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in {"true", "yes", "1", "available", "included"}:
            return True
        if text in {"false", "no", "0", "none", "not included"}:
            return False
        return None

    def map_price(self, raw: dict[str, Any]) -> tuple[float | None, str | None, bool | None]:
        """Extract price amount, currency, and free/paid indicator safely."""
        is_free_raw = raw.get("is_free")
        price_raw = raw.get("price_amount", raw.get("price"))
        currency = raw.get("currency")

        is_free: bool | None = None
        if isinstance(is_free_raw, bool):
            is_free = is_free_raw
        elif isinstance(is_free_raw, str):
            lowered = is_free_raw.strip().lower()
            if lowered in {"true", "free", "yes", "0"}:
                is_free = True
            elif lowered in {"false", "paid", "no"}:
                is_free = False

        price_amount: float | None = None
        if isinstance(price_raw, (int, float)):
            price_amount = float(price_raw)
        elif isinstance(price_raw, str):
            stripped = price_raw.strip()
            if stripped.lower() == "free":
                is_free = True
                price_amount = 0.0
            else:
                match = re.search(r"(\d+(?:\.\d+)?)", stripped.replace(",", ""))
                if match:
                    price_amount = float(match.group(1))
                    if not currency:
                        if "₹" in stripped or "inr" in stripped.lower():
                            currency = "INR"
                        elif "€" in stripped or "eur" in stripped.lower():
                            currency = "EUR"
                        elif "£" in stripped or "gbp" in stripped.lower():
                            currency = "GBP"
                        elif "$" in stripped or "usd" in stripped.lower():
                            currency = "USD"

        if price_amount is not None and is_free is None:
            is_free = price_amount == 0.0

        if is_free is True and price_amount is None:
            price_amount = 0.0

        return price_amount, currency, is_free
