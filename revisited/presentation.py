"""Resolve excerpt positions for the local view, separate from the exported scores."""

from dataclasses import dataclass, field

from resume_matcher.comparison import Comparison
from resume_matcher.matching import Evidence
from resume_matcher.parsing.documents import Document, Line


@dataclass(frozen=True)
class Row:
    skill: str
    status: str
    label: str
    priority: str
    reason: str
    job_position: str
    job_excerpt: str
    resume_position: str
    resume_excerpt: str


@dataclass(frozen=True)
class Metric:
    name: str
    original: str
    current: str
    note: str


@dataclass
class View:
    score: str = ""
    classic: str = ""
    count: str = ""
    required: str = ""
    preferred: str = ""
    rows: list[Row] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    metrics: list[Metric] = field(default_factory=list)
    basis: str = ""
    windows: str = ""
    warnings: list[str] = field(default_factory=list)
    resume: str = ""
    job: str = ""


def _fmt(number: float | None) -> str:
    return "—" if number is None else f"{number:.2f}"


def _position(line: Line) -> str:
    prefix = f"Page {line.page} · " if line.page else ""
    return f"{prefix}Line {line.number}"


def _row(item: Evidence, resume: dict[int, Line], job: dict[int, Line]) -> Row:
    source = resume.get(item.resume_line or 0)
    request = job.get(item.job_line or 0)
    labels = {
        "exact": ("Found", f"Direct mention of {item.matched_option}."),
        "alias": (
            "Equivalent",
            f"An accepted spelling of {item.matched_option} appears here.",
        ),
        "missing": (
            "Missing",
            "No direct mention or recognized equivalent. Add an example only if you have that experience.",
        ),
        "review": (
            "Check wording",
            "This mention may refer to a goal, another team or a lack of experience. It earned no credit.",
        ),
        "related": (
            "Related",
            f"Semantic similarity of {_fmt(item.similarity)}. Check the connection yourself. This line earned no credit.",
        ),
    }
    label, reason = labels[item.status]
    return Row(
        skill=item.skill,
        status=item.status,
        label=label,
        priority=item.priority.title(),
        reason=reason,
        job_position=_position(request) if request else "Custom criterion",
        job_excerpt=request.text if request else item.skill,
        resume_position=f"{item.context} · {_position(source)}" if source else "",
        resume_excerpt=source.text if source else "",
    )


def _transcript(doc: Document) -> str:
    rows = []
    previous = ""
    for line in doc.lines:
        group = f"{line.page or ''} {line.section} {line.source}".strip()
        if previous != group:
            rows.append(f"\n{group.upper()}")
            previous = group
        rows.append(f"{line.number:>3}   {line.text}")
    return "\n".join(rows).strip("\n")


def _count(items: list[Evidence]) -> str:
    if not items:
        return "No skills detected"
    matched = sum(bool(row.matched_option) for row in items)
    noun = "skill" if len(items) == 1 else "skills"
    return f"{matched} of {len(items)} {noun} found"


def _basis(report: Comparison) -> str:
    archived = [
        name for name, mode in report.classic_inputs.items() if mode == "archived"
    ]
    return (
        (
            "Classic uses the original extracted "
            + " and ".join(archived)
            + " inputs. Current uses freshly parsed text."
        )
        if archived
        else "Both columns use the current parser. Classic applies the original formula."
    )


def _metrics(report: Comparison) -> list[Metric]:
    current = report.current
    return [
        Metric(
            "Noun similarity",
            _fmt(report.classic),
            _fmt(current.noun_similarity),
            "BGE cosine on ordered nouns, including repeats.",
        ),
        Metric(
            "Keyword coverage",
            _fmt(report.keyword_coverage),
            _fmt(current.keyword_coverage),
            "Share of distinct job nouns in the resume.",
        ),
        Metric(
            "TF-IDF",
            _fmt(report.tf_idf),
            _fmt(current.tf_idf),
            "Word overlap adjusted for frequency in these two documents.",
        ),
        Metric(
            "Full text",
            _fmt(report.full_text),
            _fmt(current.full_document),
            "First 512 tokens versus all windows of the document.",
        ),
    ]


def present(report: Comparison, resume: Document, job: Document) -> View:
    current = report.current
    assessment = report.assessment
    left = {line.number: line for line in resume.lines}
    right = {line.number: line for line in job.lines}
    return View(
        score=_fmt(assessment.score),
        classic=_fmt(report.classic),
        count=_count(assessment.items),
        required=_fmt(assessment.required) if assessment.required is not None else "",
        preferred=_fmt(assessment.preferred)
        if assessment.preferred is not None
        else "",
        rows=[_row(item, left, right) for item in assessment.items],
        checks=[
            f"{check.topic} · {_position(right[check.job_line])} — {right[check.job_line].text}"
            for check in report.checks
            if check.job_line in right
        ],
        metrics=_metrics(report),
        basis=_basis(report),
        windows=f"Windows processed · Resume {current.resume_windows} · Job {current.job_windows}",
        warnings=[
            f"{name.title()} · {note}"
            for name, info in report.parsing.items()
            for note in info.warnings
        ],
        resume=_transcript(resume),
        job=_transcript(job),
    )
