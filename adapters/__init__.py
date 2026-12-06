"""Provider API adapters package."""

from adapters.base import AdapterResult, ProviderAdapter
from adapters.coursera_adapter import CourseraAdapter
from adapters.edx_sample_adapter import EdxSampleAdapter
from adapters.mslearn_adapter import MicrosoftLearnAdapter
from adapters.udemy_adapter import UdemyAdapter

__all__ = [
    "AdapterResult",
    "ProviderAdapter",
    "CourseraAdapter",
    "UdemyAdapter",
    "MicrosoftLearnAdapter",
    "EdxSampleAdapter",
]
