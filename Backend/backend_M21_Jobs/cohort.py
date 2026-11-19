"""Cohort statistics with a privacy floor.

Pure functions: no database, no I/O, no logging. The result carries only
per-skill percentages and a median, never applicant identifiers or the cohort
size, and nothing is produced below `MIN_COHORT` scored applicants.
"""

from __future__ import annotations

import math
import statistics
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel, ConfigDict

#: Fewest scored applicants for which any comparison is shown.
MIN_COHORT = 5

#: A skill is listed only when at least this many scored applicants evidence it,
#: so a rate never points at one anonymous person.
MIN_SKILL_HOLDERS = 2

#: The median is reported to the nearest 1/MEDIAN_STEPS (0.05).
MEDIAN_STEPS = 20

_SUPPRESSION_NOTE = (
    "There aren't enough shortlisted applicants who shared their profile "
    "to show a comparison for this job."
)


class CohortRates(BaseModel):
    """Aggregate only. Deliberately has no identifiers and no cohort size."""

    model_config = ConfigDict(frozen=True)

    rates: dict[str, int]
    median_must_have: float


def _score(value: object) -> float | None:
    """A finite number in [0, 1]; anything else is treated as unscored."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except (OverflowError, ValueError, TypeError):
        return None
    return number if math.isfinite(number) and 0.0 <= number <= 1.0 else None


def _coarse(x: float) -> float:
    """Round to the nearest 0.05, half-up, without float drift."""
    steps = (Decimal(repr(x)) * MEDIAN_STEPS).to_integral_value(ROUND_HALF_UP)
    return float(steps / MEDIAN_STEPS)


def _labels(raw: object) -> set[str]:
    if not isinstance(raw, (list, tuple, set, frozenset)):
        return set()
    out = {item.strip() for item in raw if isinstance(item, str)}
    out.discard("")
    return out


def cohort_rates(applicants: list[dict]) -> CohortRates | None:
    """Whole-percent share of scored applicants evidencing each skill, plus the
    median must-have evidence; `None` when fewer than `MIN_COHORT` are scored."""
    scored: list[tuple[float, set[str]]] = []
    for applicant in applicants:
        score = _score(applicant.get("must_have_evidence"))
        if score is not None:
            scored.append((score, _labels(applicant.get("evidenced"))))
    n = len(scored)
    if n < MIN_COHORT:
        return None

    counts: dict[str, int] = {}
    for _, labels in scored:
        for label in labels:
            counts[label] = counts.get(label, 0) + 1

    # Integer half-up rounding of 100*count/n (avoids banker's rounding).
    rates = {label: (200 * c + n) // (2 * n) for label, c in counts.items()}
    return CohortRates(
        rates={k: v for k, v in rates.items() if counts[k] >= MIN_SKILL_HOLDERS and v > 0},
        median_must_have=_coarse(statistics.median(s for s, _ in scored)),
    )


def suppression_note(n_available: int) -> str:
    """Fixed sentence for a too-small cohort. The argument is accepted so the
    caller needs no special case, and is never reflected in the text."""
    return _SUPPRESSION_NOTE
