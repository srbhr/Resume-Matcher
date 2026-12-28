"""Compare scoring methods on one trusted resume PDF and one job PDF."""

import argparse
import json
from pathlib import Path
from typing import TypedDict

from pypdf import PdfReader
from pypdf.errors import PyPdfError
from qdrant_client import QdrantClient
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from scripts.parsers import ParseResume
from scripts.similarity.get_score import MODEL_NAME, get_score


class SkillEvidence(TypedDict):
    skill: str
    line: int
    similarity: float


def keyword_coverage(resume: list[str], job: list[str]) -> float:
    required = {word.casefold() for word in job}
    if not required:
        raise ValueError("No job keywords to compare.")
    matches = required.intersection(word.casefold() for word in resume)
    return round(100 * len(matches) / len(required), 2)


def tfidf_similarity(resume: str, job: str) -> float:
    # Keep technical tokens such as C++, C#, .NET and Node.js distinct.
    vectorizer = TfidfVectorizer(token_pattern=r"(?u)\.?\w+(?:\.\w+)*(?:\+\+|#)?")
    vectors = vectorizer.fit_transform([resume, job])
    if any(vectors.getnnz(axis=1) == 0):
        raise ValueError("Both files need readable words for TF-IDF.")
    return round(float(cosine_similarity(vectors[0], vectors[1])[0, 0]) * 100, 2)


def skill_evidence(text: str, skills: list[str]) -> list[SkillEvidence]:
    """Return line numbers only so the report does not copy personal details."""
    if not skills:
        return []
    lines = {
        i: line.strip() for i, line in enumerate(text.splitlines(), 1) if line.strip()
    }
    if not lines or any(not skill.strip() for skill in skills):
        raise ValueError("Resume text and requested skills must be non-empty.")
    client = QdrantClient(":memory:")
    try:
        client.set_model(MODEL_NAME)
        client.add(
            collection_name="lines", documents=list(lines.values()), ids=list(lines)
        )
        results = []
        for skill in skills:
            hit = client.query(collection_name="lines", query_text=skill, limit=1)[0]
            results.append(
                SkillEvidence(
                    skill=skill, line=int(hit.id), similarity=round(hit.score * 100, 2)
                )
            )
        return results
    finally:
        client.close()


def read_text(path: Path) -> str:
    # Use the same page separator as Classic, but stop if a page cannot be read.
    try:
        with path.open("rb") as file:
            text = " ".join(page.extract_text() for page in PdfReader(file).pages)
    except (OSError, PyPdfError) as exc:
        raise ValueError("Could not read an input PDF. Check both files.") from exc
    if not text.strip():
        raise ValueError("An input PDF has no text layer.")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resume", type=Path)
    parser.add_argument("job", type=Path)
    parser.add_argument(
        "--skill",
        action="append",
        default=[],
        help="Repeat for each job skill to look up.",
    )
    args = parser.parse_args()
    try:
        resume = read_text(args.resume)
        job = read_text(args.job)
        # Match the original batch pipeline, which uses ParseResume on both sides.
        resume_terms = ParseResume(resume).key_words
        job_terms = ParseResume(job).key_words
        if not resume_terms or not job_terms:
            raise ValueError(
                "Both documents need extractable nouns for the Classic score."
            )
        report = {
            "classic": round(
                get_score(" ".join(resume_terms), " ".join(job_terms))[0].score * 100, 2
            ),
            "keyword_coverage": keyword_coverage(resume_terms, job_terms),
            "tf_idf": tfidf_similarity(resume, job),
            "full_text": round(get_score(resume, job)[0].score * 100, 2),
            "skills": skill_evidence(resume, args.skill),
        }
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
