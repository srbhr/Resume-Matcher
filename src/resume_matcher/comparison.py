"""Compare the original and current parsers with the same embedding model."""

from dataclasses import dataclass, replace

from .matching import (
    Assessment,
    Check,
    Criterion,
    assess,
    evidence_lines,
    inspect_job,
)
from .metrics import (
    Embeddings,
    SkillEvidence,
    keyword_coverage,
    nearest_lines,
    numbered_lines,
    tfidf_similarity,
)
from .parsing.documents import Document, ParseInfo, Reference
from .skills import validate_skills


@dataclass(frozen=True)
class Current:
    noun_similarity: float | None
    keyword_coverage: float | None
    tf_idf: float
    full_document: float
    resume_windows: int
    job_windows: int


@dataclass(frozen=True)
class Comparison:
    classic: float | None
    keyword_coverage: float | None
    tf_idf: float
    full_text: float
    skills: list[SkillEvidence]
    classic_inputs: dict[str, str]
    current: Current
    assessment: Assessment
    checks: list[Check]
    parsing: dict[str, ParseInfo]


# This is a prompt for inspection, not a qualification threshold.
RELATED_MIN = 86.0


def with_suggestions(
    assessment: Assessment, lines: dict[int, tuple[str, str]], model: Embeddings
) -> Assessment:
    missing = [row.skill for row in assessment.items if row.status == "missing"]
    matches = nearest_lines({i: text for i, (text, _) in lines.items()}, missing, model)
    by_skill = {
        hit["skill"]: hit for hit in matches if hit["similarity"] >= RELATED_MIN
    }
    items = []
    for row in assessment.items:
        if row.status == "missing" and (hit := by_skill.get(row.skill)):
            row = replace(
                row,
                status="related",
                resume_line=hit["line"],
                similarity=hit["similarity"],
                context=lines[hit["line"]][1],
            )
        items.append(row)
    return replace(assessment, items=items)


def _noun_scores(
    resume: Document | Reference,
    job: Document | Reference,
    texts: list[str],
    model: Embeddings,
) -> tuple[float | None, float | None]:
    """The two noun metrics have different minimum input requirements."""
    cosine = model.first_window(*texts) if all(texts) else None
    coverage = keyword_coverage(resume.terms, job.terms) if job.terms else None
    return cosine, coverage


def compare(
    resume: Document,
    job: Document,
    skills: list[str],
    overrides: list[Criterion] | None = None,
) -> Comparison:
    validate_skills(skills)
    left, right = resume.reference or resume, job.reference or job
    reference = [" ".join(doc.terms) for doc in (left, right)]
    live = [" ".join(doc.terms) for doc in (resume, job)]
    lines = numbered_lines(resume.text) if skills else {}
    lexical = tfidf_similarity(resume.text, job.text)
    requirements, manual_checks = inspect_job(job.body, overrides)
    assessment = assess(resume, requirements)
    missing = [row.skill for row in assessment.items if row.status == "missing"]
    passages = evidence_lines(resume) if missing else {}
    texts = [
        left.text,
        right.text,
        resume.text,
        job.text,
        *reference,
        *live,
        *lines.values(),
        *skills,
        *missing,
        *(text for text, _ in passages.values()),
    ]
    model = Embeddings(text for text in texts if text.strip())
    classic, coverage = _noun_scores(left, right, reference, model)
    noun_similarity, current_coverage = _noun_scores(resume, job, live, model)
    return Comparison(
        assessment=with_suggestions(assessment, passages, model),
        checks=manual_checks,
        parsing={"resume": resume.info, "job": job.info},
        classic=classic,
        keyword_coverage=coverage,
        tf_idf=tfidf_similarity(left.text, right.text),
        full_text=model.first_window(left.text, right.text),
        skills=nearest_lines(lines, skills, model),
        classic_inputs={
            key: "archived" if doc.reference else "current"
            for key, doc in (("resume", resume), ("job", job))
        },
        current=Current(
            noun_similarity=noun_similarity,
            keyword_coverage=current_coverage,
            tf_idf=lexical,
            full_document=model.full_document(resume.text, job.text),
            resume_windows=len(model[resume.text]),
            job_windows=len(model[job.text]),
        ),
    )
