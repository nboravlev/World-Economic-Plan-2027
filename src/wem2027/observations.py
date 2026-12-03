"""Provenance-aware records for empirical and scenario input data."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from math import isfinite
from urllib.parse import urlsplit


class EvidenceClass(str, Enum):
    """How an input value was obtained."""

    OBSERVED = "observed"
    ESTIMATED = "estimated"
    SCENARIO_ASSUMPTION = "scenario_assumption"
    SYNTHETIC_DEMO = "synthetic_demo"


@dataclass(frozen=True)
class Observation:
    """One annual, geographically scoped input value with full provenance.

    Values are deliberately not restricted to non-negative numbers: some valid
    indicators (for example, net trade) can be negative. Variable-specific
    validation belongs in the relevant domain layer.
    """

    observation_id: str
    variable: str
    value: float
    unit: str
    region_id: str
    reference_year: int
    evidence_class: EvidenceClass
    source_id: str
    source_dataset: str
    source_url: str
    retrieved_at: str | None = None
    transformation: str = "none"
    uncertainty_note: str | None = None

    def __post_init__(self) -> None:
        required_text = (
            "observation_id",
            "variable",
            "unit",
            "region_id",
            "source_id",
            "source_dataset",
            "source_url",
            "transformation",
        )
        for field_name in required_text:
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")

        try:
            numeric_value = float(self.value)
        except (TypeError, ValueError) as exc:
            raise ValueError("value must be numeric") from exc
        if not isfinite(numeric_value):
            raise ValueError("value must be finite")
        object.__setattr__(self, "value", numeric_value)

        if isinstance(self.reference_year, bool) or not 1900 <= self.reference_year <= 2200:
            raise ValueError("reference_year must be between 1900 and 2200")

        try:
            evidence_class = EvidenceClass(self.evidence_class)
        except ValueError as exc:
            allowed = ", ".join(item.value for item in EvidenceClass)
            raise ValueError(f"evidence_class must be one of: {allowed}") from exc
        object.__setattr__(self, "evidence_class", evidence_class)

        parsed_url = urlsplit(self.source_url)
        if parsed_url.scheme != "https" or not parsed_url.netloc:
            raise ValueError("source_url must be an absolute HTTPS URL")

        if self.retrieved_at is not None:
            try:
                datetime.fromisoformat(self.retrieved_at.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError("retrieved_at must be an ISO 8601 datetime") from exc
