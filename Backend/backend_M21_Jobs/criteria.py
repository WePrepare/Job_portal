"""Officer eligibility rules -> posting text, and a check that M02 read them.

M02 is the one eligibility matcher. M21 appends the officer's rules to the
posting as plain sentences M02's extractor understands, then `check_parse`
compares what M02 stored with what the officer typed, so a misread is reported
instead of silently evaluating students against different rules.

Officer keys: `min_cgpa`, `max_backlogs` (0 = no active backlogs), `batch`,
`branches`. M02's `EligibilityCriteria` names: `min_cgpa`,
`max_backlogs_active`, `year_of_passing` (list of years), `allowed_branches`.
"""

from __future__ import annotations

from typing import Any


def criteria_to_text(criteria: dict) -> str:
    """One sentence per rule that is set; "" when none is."""
    sentences: list[str] = []
    cgpa = criteria.get("min_cgpa")
    if cgpa is not None:
        sentences.append(f"Minimum {float(cgpa)} CGPA.")
    backlogs = criteria.get("max_backlogs")
    if backlogs is not None:
        if int(backlogs) == 0:
            sentences.append("No active backlogs.")
        else:
            sentences.append(f"At most {int(backlogs)} active backlogs.")
    batch = criteria.get("batch")
    if batch is not None:
        sentences.append(f"{int(batch)} batch.")
    branches = criteria.get("branches")
    if branches:
        sentences.append(f"Eligible branches: {', '.join(branches)}.")
    return " ".join(sentences)


def _years(value: Any) -> list[int]:
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return sorted(int(v) for v in value)
    return [int(value)]


def _branches(value: Any) -> list[str]:
    return sorted({str(b).strip().upper() for b in (value or []) if str(b).strip()})


def check_parse(criteria: dict, parsed_eligibility: dict) -> list[str]:
    """Mismatches between typed rules and M02's parse; [] when they agree.

    Only rules the officer set are checked. A set rule that M02 did not parse
    is a mismatch.
    """
    parsed = parsed_eligibility or {}
    problems: list[str] = []

    cgpa = criteria.get("min_cgpa")
    if cgpa is not None:
        got = parsed.get("min_cgpa")
        if got is None:
            problems.append(f"Minimum CGPA: you set {float(cgpa)}, M02 read nothing")
        elif float(got) != float(cgpa):
            problems.append(f"Minimum CGPA: you set {float(cgpa)}, parsed {float(got)}")

    backlogs = criteria.get("max_backlogs")
    if backlogs is not None:
        got = parsed.get("max_backlogs_active")
        if got is None:
            problems.append(f"Max active backlogs: you set {int(backlogs)}, M02 read nothing")
        elif int(got) != int(backlogs):
            problems.append(f"Max active backlogs: you set {int(backlogs)}, parsed {int(got)}")

    batch = criteria.get("batch")
    if batch is not None:
        got = _years(parsed.get("year_of_passing"))
        if not got:
            problems.append(f"Batch: you set {int(batch)}, M02 read nothing")
        elif got != [int(batch)]:
            problems.append(
                f"Batch: you set {int(batch)}, parsed {', '.join(str(y) for y in got)}"
            )

    branches = criteria.get("branches")
    if branches:
        got = _branches(parsed.get("allowed_branches"))
        want = _branches(branches)
        if not got:
            problems.append(f"Branches: you set {', '.join(want)}, M02 read nothing")
        elif got != want:
            problems.append(
                f"Branches: you set {', '.join(want)}, parsed {', '.join(got)}"
            )

    return problems
