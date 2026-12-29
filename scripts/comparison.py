"""Compare the original and current parsers with the same embedding model."""

from dataclasses import dataclass

from .documents import Document
from .metrics import (
    Embeddings,
    SkillEvidence,
    keyword_coverage,
    nearest_lines,
    numbered_lines,
    tfidf_similarity,
    validate_skills,
)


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


def compare(resume: Document, job: Document, skills: list[str]) -> Comparison:
    validate_skills(skills)
    left, right = resume.reference or resume, job.reference or job
    reference = [" ".join(doc.terms) for doc in (left, right)]
    live = [" ".join(doc.terms) for doc in (resume, job)]
    lines = numbered_lines(resume.text) if skills else {}
    lexical = tfidf_similarity(resume.text, job.text)
    texts = [
        left.text,
        right.text,
        resume.text,
        job.text,
        *reference,
        *live,
        *lines.values(),
        *skills,
    ]
    model = Embeddings(text for text in texts if text.strip())
    return Comparison(
        classic=model.first_window(*reference) if all(reference) else None,
        keyword_coverage=keyword_coverage(left.terms, right.terms)
        if right.terms
        else None,
        tf_idf=tfidf_similarity(left.text, right.text),
        full_text=model.first_window(left.text, right.text),
        skills=nearest_lines(lines, skills, model),
        classic_inputs={
            key: "archived" if doc.reference else "current"
            for key, doc in (("resume", resume), ("job", job))
        },
        current=Current(
            noun_similarity=model.first_window(*live) if all(live) else None,
            keyword_coverage=keyword_coverage(resume.terms, job.terms)
            if job.terms
            else None,
            tf_idf=lexical,
            full_document=model.full_document(resume.text, job.text),
            resume_windows=len(model[resume.text]),
            job_windows=len(model[job.text]),
        ),
    )
