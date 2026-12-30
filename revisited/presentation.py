"""Build compact rankings and expand only the pair being reviewed."""

from dataclasses import dataclass, field

from resume_matcher import Document, ResumeMatcher
from resume_matcher.matching import REQUIRED_WEIGHT, evidence_lines
from resume_matcher.metrics import WORDS
from resume_matcher.ranking import SKILL_WEIGHT, Rank

# Keep punctuated technical tokens. Literal overlap is independent of skill credit.
_COMMON_WORDS = """
a an and are as at be been being but by can could do for from had has have
he her here his how i if in into is it its me more must my need no not of on
one or our out over she should so than that the their them then these they this
through to up us use used using was we were what when which who will with work
would you your required requirements preferred skills experience years job
description resume responsibilities qualifications including
"""
_STOP = frozenset(_COMMON_WORDS.split())


def keywords(text: str) -> set[str]:
    return {
        word
        for hit in WORDS.finditer(text)
        if (word := hit.group().casefold()) not in _STOP and not word.isnumeric()
    }


@dataclass(frozen=True)
class Span:
    text: str
    matched: bool


def highlight(text: str, common: set[str]) -> list[Span]:
    spans = []
    start = 0
    for hit in WORDS.finditer(text):
        if hit.group().casefold() in common:
            if hit.start() > start:
                spans.append(Span(text[start : hit.start()], False))
            spans.append(Span(hit.group(), True))
            start = hit.end()
    if start < len(text):
        spans.append(Span(text[start:], False))
    return spans


@dataclass(frozen=True)
class Row:
    position: int
    resume: int
    name: str
    weighted: str
    similarity: str
    coverage: str
    overlap: int


@dataclass
class Detail:
    name: str = ""
    position: int = 0
    resume: int = 0
    score: str = ""
    reason: str = ""
    breakdown: str = ""
    found: str = ""
    missing: str = ""
    review: str = ""
    overlap: int = 0
    job_text: list[Span] = field(default_factory=list)
    resume_text: list[Span] = field(default_factory=list)


def evidence(doc: Document) -> str:
    return "\n".join(text for text, _ in evidence_lines(doc).values())


@dataclass
class Report:
    job: int
    matcher: ResumeMatcher
    ranks: list[Rank]
    rows: list[Row]

    @classmethod
    def build(
        cls, job: int, description: Document, resumes: list[Document], names: list[str]
    ):
        matcher = ResumeMatcher(description)
        ranks = matcher.rank(resumes)
        wanted = keywords(description.body)
        rows = []
        for i, r in enumerate(ranks, 1):
            words = keywords(evidence(resumes[r.resume - 1]))
            rows.append(
                Row(
                    i,
                    r.resume,
                    names[r.resume - 1],
                    f"{r.score:.2f}",
                    f"{r.similarity:.2f}",
                    "—" if r.coverage is None else f"{r.coverage:.2f}%",
                    len(wanted & words),
                )
            )
        return cls(job, matcher, ranks, rows)

    def export(self):
        return {
            "job": self.job,
            "ranking": [
                {
                    "position": row.position,
                    "resume": r.resume,
                    "score": r.score,
                    "similarity": r.similarity,
                    "coverage": r.coverage,
                    "keyword_overlap": row.overlap,
                }
                for row, r in zip(self.rows, self.ranks, strict=True)
            ],
        }

    def detail(self, position: int, resumes: list[Document]) -> Detail:
        row = self.rows[position - 1]
        rank = self.ranks[position - 1]
        doc = resumes[row.resume - 1]
        job = self.matcher.job.body
        text = evidence(doc)
        common = keywords(job) & keywords(text)
        assessment = self.matcher.match(doc)

        def summary(*statuses):
            return ", ".join(
                f"{item.skill} ({item.priority})"
                for item in assessment.items
                if item.status in statuses
            )

        if rank.coverage is None:
            breakdown = "No scored skills in this job. The weighted score equals full-job similarity."
        else:
            breakdown = (
                f"{SKILL_WEIGHT:.0%} × {rank.coverage:.2f} skill coverage + "
                f"{1-SKILL_WEIGHT:.0%} × {rank.similarity:.2f} similarity."
            )
            if assessment.required is not None and assessment.preferred is not None:
                breakdown += f" Required skills carry {REQUIRED_WEIGHT:.0%} of coverage, preferred skills {1-REQUIRED_WEIGHT:.0%}."
        reason = ""
        if len(self.ranks) > 1:
            other = self.ranks[1] if position == 1 else self.ranks[0]
            gap = abs(rank.score - other.score)
            if not gap:
                reason = f"Tied with resume {other.resume}. File order breaks the tie."
            else:
                direction = "ahead of" if position == 1 else "behind"
                reason = f"{gap:.2f} points {direction} resume {other.resume}."
                if rank.coverage is not None:
                    skills = SKILL_WEIGHT * (rank.coverage - other.coverage)
                    similarity = (1 - SKILL_WEIGHT) * (
                        rank.similarity - other.similarity
                    )
                    reason += f" Skills account for {skills:+.1f} points and similarity for {similarity:+.1f}."
        return Detail(
            row.name,
            position,
            row.resume,
            row.weighted,
            reason,
            breakdown,
            summary("exact", "alias"),
            summary("missing"),
            summary("review"),
            len(common),
            highlight(job, common),
            highlight(text, common),
        )
