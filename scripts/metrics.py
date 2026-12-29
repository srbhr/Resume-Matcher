"""Independent signals for a resume and a job. No score is a probability."""

import math
import re
from collections import Counter
from collections.abc import Iterable
from typing import TypedDict

import numpy as np

from .errors import InputError
from .similarity.get_score import Vectors, encode, windows

WORDS = re.compile(r"(?u)\.?\w+(?:\.\w+)*(?:\+\+|#)?")
MAX_LINES = 300
MAX_SKILLS = 40


def keyword_coverage(resume: list[str], job: list[str]) -> float:
    required = {word.casefold() for word in job}
    if not required:
        raise InputError("No job keywords to compare.")
    matches = required.intersection(word.casefold() for word in resume)
    return round(100 * len(matches) / len(required), 2)


def tfidf_similarity(resume: str, job: str) -> float:
    """Classic Revisited's two-document TF-IDF, with sklearn's smooth IDF."""
    left, right = (Counter(WORDS.findall(text.lower())) for text in (resume, job))
    if not left or not right:
        raise InputError("Both documents need readable words for TF-IDF.")
    # With two documents, shared words have IDF 1, unique ones 1 + ln(3/2).
    common = left.keys() & right.keys()
    rare = 1 + math.log(3 / 2)

    def norm(counts: Counter[str]) -> float:
        return math.sqrt(
            sum((n if key in common else n * rare) ** 2 for key, n in counts.items())
        )

    dot = sum(left[word] * right[word] for word in common)
    return round(100 * dot / (norm(left) * norm(right)), 2)


def percent(score: float) -> float:
    return round(100 * max(-1.0, min(1.0, float(score))), 2)


class Embeddings:
    """Batch all inputs once. Only this comparison holds its document vectors."""

    def __init__(self, texts: Iterable[str]) -> None:
        self._spans: dict[str, slice] = {}
        sequences = []
        for text in dict.fromkeys(texts):
            start = len(sequences)
            sequences.extend(windows(text))
            self._spans[text] = slice(start, len(sequences))
        self._lengths = np.array([len(seq) - 2 for seq in sequences])
        self._vectors = encode(sequences)

    def __getitem__(self, text: str) -> Vectors:
        return self._vectors[self._spans[text]]

    def first_window(self, a: str, b: str) -> float:
        return percent(self[a][0] @ self[b][0])

    def full_document(self, resume: str, job: str) -> float:
        """Weight each job window's best resume match by its token count."""
        best = (self[job] @ self[resume].T).max(axis=1)
        return percent(np.average(best, weights=self._lengths[self._spans[job]]))


class SkillEvidence(TypedDict):
    skill: str
    line: int
    similarity: float


def numbered_lines(text: str) -> dict[int, str]:
    lines = {
        i: line.strip() for i, line in enumerate(text.splitlines(), 1) if line.strip()
    }
    if len(lines) > MAX_LINES:
        raise InputError(f"Use at most {MAX_LINES} non-empty resume lines.")
    return lines


def nearest_lines(
    lines: dict[int, str], skills: list[str], model: Embeddings
) -> list[SkillEvidence]:
    if not skills or not lines:
        return []
    numbers = [i for i, text in lines.items() for _ in model[text]]
    passages = np.concatenate([model[text] for text in lines.values()])
    results = []
    for skill in skills:
        scores = passages @ model[skill][0]
        index = int(np.argmax(scores))
        results.append(
            SkillEvidence(
                skill=skill, line=numbers[index], similarity=percent(scores[index])
            )
        )
    return results


def validate_skills(skills: list[str]) -> None:
    if len(skills) > MAX_SKILLS or any(
        not word.strip() or len(word) > 100 for word in skills
    ):
        raise InputError(
            f"Use up to {MAX_SKILLS} non-empty skills of at most 100 characters each."
        )


def skill_evidence(text: str, skills: list[str]) -> list[SkillEvidence]:
    """Find the nearest lines without treating similarity as proven experience."""
    if not skills:
        return []
    validate_skills(skills)
    lines = numbered_lines(text)
    if not lines:
        raise InputError("Resume text must be non-empty.")
    return nearest_lines(lines, skills, Embeddings([*lines.values(), *skills]))
