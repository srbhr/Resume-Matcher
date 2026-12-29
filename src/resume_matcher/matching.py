"""Explainable job criteria and evidence. No personal attributes enter the score."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise

from .errors import InputError
from .parsing.documents import Document
from .skills import (
    ALIASES,
    MAX_LINES,
    MAX_SKILLS,
    Mention,
    mentions,
    normalize,
    validate_skills,
)

REQUIRED_WEIGHT = 0.80
REQUIRED = r"(?:minimum|basic|required|essential|mandatory|key|core|must[- ]have)s?(?: skills?| qualifications?| requirements?)?|requirements?|qualifications?|what you(?:'ll)? need|what we(?:'re| are) looking for|technical skills"
PREFERRED = r"(?:preferred|desirable|desired|optional|bonus|additional|nice[- ]to[- ]have)s?(?: skills?| qualifications?| requirements?| points?)?"
IGNORE = r"about (?:us|the company|our team)|benefits.*|perks.*|how to apply|equal opportunity.*|compensation.*|what we offer|our culture"
SECTIONS = {
    "required": re.compile(REQUIRED, re.IGNORECASE),
    "preferred": re.compile(PREFERRED, re.IGNORECASE),
    "ignored": re.compile(IGNORE, re.IGNORECASE),
    "listed": re.compile(
        r"responsibilities|what you'll do|job description|the role|about the role|your impact",
        re.IGNORECASE,
    ),
}
_NEEDED = re.compile(
    r"\b(must|requires?|required|mandatory|essential)\b", re.IGNORECASE
)
_BONUS = re.compile(
    r"\b(preferred|desirable|optional|bonus|nice[- ]to[- ]have|a plus|an asset)\b",
    re.IGNORECASE,
)
_NOT_NEEDED = re.compile(
    r"\b(not required|not necessary|no .{0,60}(?:needed|required)|no need for)\b",
    re.IGNORECASE,
)
_REVIEW = {
    "Experience": re.compile(
        r"\b(?:\d{1,2}(?:\s*[-–]\s*\d{1,2})?\+?|one|two|three|four|five|six|seven|eight|nine|ten)\s*(?:years?|yrs?)\b",
        re.IGNORECASE,
    ),
    "Education": re.compile(
        r"\b(degree|bachelor|master's|MBA|Ph\.?D\.?|diploma)\b", re.IGNORECASE
    ),
    "Certification": re.compile(
        r"\b(certified|certifications?|licenses?|licences?|licensure)\b", re.IGNORECASE
    ),
}


@dataclass(frozen=True)
class Criterion:
    options: tuple[str, ...]
    priority: str
    job_line: int | None


@dataclass(frozen=True)
class Check:
    topic: str
    job_line: int


_CHOICE = re.compile(
    r"\b(?:at least one|one of|any of|such as|for example|e\.g\.)", re.IGNORECASE
)


def _groups(text: str, hits: list[Mention]) -> list[tuple[str, ...]]:
    """A comma series ending in 'or' is one choice. 'A or B, C or D' is two."""
    if not hits:
        return []
    gaps = [
        text[left.end : right.start].casefold().strip(" ()")
        for left, right in pairwise(hits)
    ]
    # An enumerated example list is one criterion, not a demand for every example.
    if _CHOICE.search(text[: hits[0].start]) and not any(map(_is_or, gaps)):
        return [tuple(dict.fromkeys(hit.skill for hit in hits))]
    return _series(hits, gaps)


def _is_or(gap: str) -> bool:
    return gap.lstrip(", ") in {"or", "and/or"}


def _series(hits: list[Mention], gaps: list[str]) -> list[tuple[str, ...]]:
    groups = []
    start = 0
    while start < len(hits):
        end = start
        while end < len(gaps) and gaps[end] == ",":
            end += 1
        if end == len(gaps) or not _is_or(gaps[end]):
            groups.extend((hit.skill,) for hit in hits[start : end + 1])
            start = end + 1
            continue
        while end < len(gaps) and _is_or(gaps[end]):
            end += 1
        groups.append(tuple(dict.fromkeys(hit.skill for hit in hits[start : end + 1])))
        start = end + 1
    return groups


def _distinct(rows: list[Criterion]) -> list[Criterion]:
    """Never count a required skill again as a preferred one."""
    required = {
        option.casefold()
        for row in rows
        if row.priority == "required"
        for option in row.options
    }
    selected = {}
    for row in rows:
        key = frozenset(option.casefold() for option in row.options)
        if row.priority != "required" and key.issubset(required):
            continue
        selected.setdefault(key, row)
    if len(selected) > MAX_SKILLS:
        raise InputError(f"Select at most {MAX_SKILLS} criteria for this comparison.")
    return list(selected.values())


def _job_lines(job: str) -> Iterator[tuple[int, str]]:
    pending = ""
    first = 0
    for number, raw in enumerate(normalize(job).splitlines(), 1):
        line = re.sub(r"^\s*\d{1,2}\s+(?=[A-Z•])", "", raw).strip()
        if pending and not line.startswith(("•", "-", "*")):
            if pending.endswith("-"):
                pending = pending[:-1] + line
                continue
            if pending.endswith((",", " or", " and")):
                pending += " " + line
                continue
        if pending:
            yield first, pending.strip(" \t•*").removeprefix("- ")
        first, pending = number, line
    if pending:
        yield first, pending.strip(" \t•*").removeprefix("- ")


_CLAUSE = re.compile(
    r";|[.!?]\s+|•\s*|,\s*(?:but\s+|(?=(?:required|preferred|nice to have|optional):))",
    re.IGNORECASE,
)
_PRIORITY_BREAK = re.compile(
    r",\s*(?=[^,;.!?]{1,65}\b(?:preferred|required|optional|a plus|mandatory|essential|bonus|nice[- ]to[- ]have)\b)",
    re.IGNORECASE,
)


def _clauses(job: str) -> Iterator[tuple[int, str, str]]:
    """Keep a trailing priority on a list unless a previous one was explicit."""
    section = "listed"
    for number, line in _job_lines(job):
        for clause in _CLAUSE.split(line):
            heading, _, tail = clause.partition(":")
            for level, header in SECTIONS.items():
                if header.fullmatch(heading.strip()):
                    section = level
                    clause = tail.strip()
                    break
            if section == "ignored" or not clause.strip():
                continue
            for part in _priorities(clause, section):
                yield number, section, part


def _priorities(clause: str, section: str) -> Iterator[str]:
    start = 0
    for boundary in _PRIORITY_BREAK.finditer(clause):
        prefix = clause[start : boundary.start()]
        if section == "listed" and not (
            _BONUS.search(prefix) or _NEEDED.search(prefix)
        ):
            continue
        yield prefix
        start = boundary.end()
    yield clause[start:]


def _manual_checks(
    number: int, clause: str, priority: str, has_skills: bool
) -> dict[tuple[str, str | int], Check]:
    found: dict[tuple[str, str | int], Check] = {}
    for topic, regex in _REVIEW.items():
        if hit := regex.search(clause):
            found[topic, hit.group().casefold()] = Check(topic, number)
    if (
        not has_skills
        and not found
        and priority != "listed"
        and re.search(r"[a-z]", clause, re.IGNORECASE)
    ):
        found["other", number] = Check("Other requirement", number)

    return found


def inspect_job(
    job: str, overrides: list[Criterion] | None = None
) -> tuple[list[Criterion], list[Check]]:
    """Use the same section boundaries for scored skills and manual checks."""
    rows = []
    found = {}
    for number, section, clause in _clauses(job):
        if _NOT_NEEDED.search(clause):
            continue
        priority = section
        if _BONUS.search(clause):
            priority = "preferred"
        elif _NEEDED.search(clause):
            priority = "required"

        hits = list(mentions(clause))
        for options in _groups(clause, hits):
            rows.append(Criterion(options, priority, number))

        found.update(_manual_checks(number, clause, priority, bool(hits)))

    explicit = [row for row in rows if row.priority != "listed"]
    selected = _distinct(explicit or rows) if overrides is None else overrides
    return selected, sorted(found.values(), key=lambda check: check.job_line)


def criteria(job: str) -> list[Criterion]:
    return inspect_job(job)[0]


def checks(job: str) -> list[Check]:
    return inspect_job(job, [])[1]


def manual_criteria(required: list[str], preferred: list[str]) -> list[Criterion]:
    validate_skills(required + preferred)
    rows = []
    for priority, entries in (("required", required), ("preferred", preferred)):
        for entry in entries:
            options = []
            for term in re.split(
                r"\s+or(?:\s+|$)", normalize(entry), flags=re.IGNORECASE
            ):
                term = term.strip()
                if not term or "\n" in term:
                    raise InputError("Each alternative needs a skill on the same line.")
                options.append(ALIASES.get(term.casefold(), term))
            rows.append(Criterion(tuple(dict.fromkeys(options)), priority, None))
    return _distinct(rows)


@dataclass(frozen=True)
class Evidence:
    skill: str
    priority: str
    status: str
    job_line: int | None
    resume_line: int | None = None
    context: str | None = None
    matched_option: str | None = None
    similarity: float | None = None


@dataclass(frozen=True)
class Assessment:
    score: float | None
    required: float | None
    preferred: float | None
    items: list[Evidence]


_WEAK = re.compile(
    r"\b(?:no|never|not|without|lack(?:ing|s)?|unfamiliar with|new to|"
    r"(?:currently |still )?learning|willing to learn|plan(?:ning)? to learn|"
    r"interested in|hoping to learn|want to learn|looking to learn)\b",
    re.IGNORECASE,
)
_CONTACT = re.compile(
    r"(?<!\S)\S+@\S+|(?:https?://|www\.|(?:linkedin|github)\.com/)\S+", re.IGNORECASE
)


def _weak(text: str, hit: Mention) -> bool:
    before = re.split(
        r"[.!?;] |;|\bbut\b|\bhowever\b"
        r"|,\s*(?=(?:(?:extensive|strong|practical|hands-on) )?(?:experience|experienced|built|developed|used)\b)",
        text[max(0, hit.start - 80) : hit.start],
        flags=re.IGNORECASE,
    )[-1]
    after = text[hit.end : hit.end + 60]
    # Producing work for a team does not establish that team's expertise.
    if re.search(
        r"\b(?:for|to) (?:the |a |our )?$", before, re.IGNORECASE
    ) and re.match(r"\s+(?:team|department|lead|group)\b", after, re.IGNORECASE):
        return True
    return bool(
        _WEAK.search(
            re.sub(
                r"\b(?:(?:machine|deep) learning|not only)\b",
                "",
                before[-80:],
                flags=re.IGNORECASE,
            )
        )
        or re.match(
            r"\s*[:-]?\s*(?:none\b|no (?:experience|knowledge)|not (?:used|familiar))",
            after,
            re.IGNORECASE,
        )
    )


type EvidenceLines = dict[int, tuple[str, str]]


def evidence_lines(resume: Document | str) -> EvidenceLines:
    document = Document(resume) if isinstance(resume, str) else resume
    if len(document.lines) > MAX_LINES:
        raise InputError(f"Use at most {MAX_LINES} non-empty resume lines.")
    result = {}
    for line in document.lines:
        if line.source in {"header", "footer"} or line.section in {
            "Requirements",
            "References",
        }:
            continue
        content = normalize(line.content)
        if re.search(
            r"\b(looking for someone|seeking (?:a|an)|candidate must|you (?:will|must))\b",
            content,
            re.IGNORECASE,
        ):
            continue
        cleaned = _CONTACT.sub(" ", content).strip()
        if cleaned:
            result[line.number] = (cleaned, line.section)
    return result


def _best(matches: dict[str, list[Evidence]], row: Criterion) -> Evidence:
    skill = " or ".join(row.options)
    candidates = [match for option in row.options for match in matches.get(option, [])]
    if not candidates:
        return Evidence(skill, row.priority, "missing", row.job_line)
    best = max(
        candidates,
        key=lambda item: (
            item.status != "review",
            item.context in {"Experience", "Projects"},
            item.status == "exact",
        ),
    )
    return Evidence(
        skill,
        row.priority,
        best.status,
        row.job_line,
        best.resume_line,
        best.context,
        best.skill if best.status != "review" else None,
    )


def _matches(
    lines: EvidenceLines, requirements: list[Criterion]
) -> dict[str, list[Evidence]]:
    wanted = {term for row in requirements for term in row.options}
    custom = {
        word.casefold(): word for word in wanted if word.casefold() not in ALIASES
    }
    matches: dict[str, list[Evidence]] = {}
    for number, (line, context) in lines.items():
        for hit in mentions(line, custom):
            if hit.skill not in wanted:
                continue
            status = (
                "review" if _weak(line, hit) else ("alias" if hit.alias else "exact")
            )
            matches.setdefault(hit.skill, []).append(
                Evidence(hit.skill, "", status, None, number, context)
            )
    return matches


def assess(resume: Document | str, requirements: list[Criterion]) -> Assessment:
    """Score distinct, non-negated skill mentions. Related lines never earn points."""
    return assess_lines(evidence_lines(resume), requirements)


def assess_lines(lines: EvidenceLines, requirements: list[Criterion]) -> Assessment:
    matches = _matches(lines, requirements)
    items = [_best(matches, row) for row in requirements]

    def ratio(group: str) -> float | None:
        rows = [row for row in items if row.priority == group]
        if not rows:
            return None
        return sum(row.status in {"exact", "alias"} for row in rows) / len(rows)

    required, preferred = ratio("required"), ratio("preferred")
    if required is not None and preferred is not None:
        total = REQUIRED_WEIGHT * required + (1 - REQUIRED_WEIGHT) * preferred
    elif required is not None:
        total = required
    elif preferred is not None:
        total = preferred
    else:
        total = ratio("listed")

    def pct(value: float | None) -> float | None:
        return None if value is None else round(100 * value, 2)

    return Assessment(pct(total), pct(required), pct(preferred), items)
