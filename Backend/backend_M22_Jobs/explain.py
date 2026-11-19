"""Fit analysis: "how your profile compares".

`build_analysis` is pure code (no I/O, no logging); the model only words the summary and
sees nothing but that analysis. The output carries skill names, whole-percent rates and
the student's own figures: never an id, a cohort size or the cohort median.
"""

from __future__ import annotations

import json
import logging
import re

from . import cohort as cohort_mod
from . import fit, llm
from .cohort import CohortRates

log = logging.getLogger(__name__)

MAX_GAPS = 5

NOT_SHARED_NOTE = (
    "You chose not to share your profile for this job, so there's no comparison "
    "with other applicants."
)
USED_NOTE = "Based on anonymous results from applicants who shared their profile."

CLOSER = (
    "We can't see the company's actual criteria or how interviews went, "
    "so this is a comparison, not a reason."
)

#: A model reply matching this is thrown away (it would state or imply a reason).
BANNED = re.compile(
    r"\b(rejected|shortlisted|selected|hired)\s+(because|due\s+to)\b"
    r"|\b(why|reason)\b[^.]{0,40}\b(rejected|rejection|shortlisted|selected)\b"
    r"|\bthe\s+reason\s+you\b",
    re.IGNORECASE,
)

_NEXT_STEP_TEXT = {
    "practise": "practise it (a mock interview or skill check)",
    "rewrite": "make it visible on your resume",
    "learn": "build it with some focused study",
}


def _unit(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if value != value:  # NaN
        return None
    return min(1.0, max(0.0, float(value)))


def _names(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [v for v in value if isinstance(v, str) and v.strip()]


def _compatibility(match: dict, cohort: CohortRates | None) -> int | None:
    # A student with no resume has no real evidence figure; never turn that into 0.
    if match.get("resume_status") == "no_resume":
        return None
    own = _unit(match.get("must_have_evidence"))
    if own is None:
        return None
    if cohort is None:
        return round(100 * own)
    median = cohort.median_must_have
    if median <= 0:
        return 100
    return round(100 * min(1.0, own / median))


def _next_step(label: str, coverage: dict | None) -> str:
    coverage = coverage if isinstance(coverage, dict) else {}
    if label in _names(coverage.get("covered")):
        return "rewrite"
    if label in _names(coverage.get("weak")) or label in _names(coverage.get("not_measured")):
        return "practise"
    return "learn"


def build_analysis(
    student_match: dict,
    coverage: dict | None,
    cohort: CohortRates | None,
    consented: bool = True,
) -> dict:
    """`consented` only picks which sentence explains a missing comparison."""
    match = student_match if isinstance(student_match, dict) else {}
    # Not a skill: criteria_to_text's "Eligible branches: ..." line, which M02 reads as one.
    labels = [
        label
        for label in dict.fromkeys(_names(match.get("unevidenced")))
        if not fit.is_branch_label(label)
    ]
    if cohort is not None:
        # sorted() is stable: labels without a rate keep their original order, after the rest.
        labels.sort(key=lambda label: -cohort.rates.get(label, -1))
    gaps = [
        {
            "label": label,
            "shortlisted_rate": cohort.rates.get(label) if cohort is not None else None,
            "next_step": _next_step(label, coverage),
        }
        for label in labels[:MAX_GAPS]
    ]
    if cohort is not None:
        note = USED_NOTE
    elif not consented:
        note = NOT_SHARED_NOTE
    else:
        note = cohort_mod.suppression_note(0)
    return {
        "compatibility": _compatibility(match, cohort),
        "gaps": gaps,
        "cohort_used": cohort is not None,
        "note": note,
    }


_SYSTEM = (
    "You write a short, kind, plain-language summary for a student of how their profile "
    "compares with a job. Write 3 to 4 sentences. Use only the facts in the JSON you are "
    "given. Never say or imply why the student was not shortlisted; describe the "
    "comparison and the suggested next steps only. Do not use the phrases 'rejected "
    "because', 'why you were rejected' or 'the reason you'. Reply with the summary text only."
)


def _template(analysis: dict) -> str:
    parts: list[str] = []
    score = analysis.get("compatibility")
    if score is not None and analysis.get("cohort_used"):
        parts.append(
            f"Your profile matches about {score}% of what shortlisted applicants who shared "
            "their profile typically showed for this job."
        )
    elif score is not None:
        parts.append(f"Your resume shows evidence for about {score}% of the must-have skills.")
    else:
        parts.append(
            "We couldn't measure how much of this job's must-have skills your resume shows."
        )
    gaps = analysis.get("gaps") or []
    if gaps:
        bits = []
        for gap in gaps[:3]:
            text = gap["label"]
            if gap.get("shortlisted_rate") is not None:
                text += f" ({gap['shortlisted_rate']}% of shortlisted applicants showed it)"
            bits.append(text)
        parts.append("The skills worth a look first are " + ", ".join(bits) + ".")
        first = gaps[0]
        step = _NEXT_STEP_TEXT[first["next_step"]]
        parts.append(f"For {first['label']}, the next step is to {step}.")
    else:
        parts.append("We found no must-have skills missing from your resume.")
    if analysis.get("note"):
        parts.append(analysis["note"])
    return " ".join([*parts, CLOSER])


def _model_text(analysis: dict) -> str | None:
    try:
        reply = llm.get_llm().complete(
            system=_SYSTEM, user=json.dumps(analysis, sort_keys=True), max_tokens=1000
        )
    except Exception as exc:  # noqa: BLE001 - any failure means the template
        log.warning("summary model failed: %s", type(exc).__name__)
        return None
    text = reply.strip() if isinstance(reply, str) else ""
    if not text or BANNED.search(text):
        return None
    return text


def write_summary(analysis: dict) -> str:
    """Model-worded when a key is configured, a fixed template otherwise. Always ends
    with the sentence saying what we cannot know."""
    text = _model_text(analysis)
    if text is None:
        return _template(analysis)
    if not text.endswith(CLOSER):
        text = f"{text} {CLOSER}"
    return text
