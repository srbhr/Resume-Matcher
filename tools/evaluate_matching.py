"""Rank synthetic pairs by evidence. Both sides go through the real matcher."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

from resume_matcher.comparison import compare
from resume_matcher.parsing.documents import Document

CASES = Path(__file__).resolve().parents[1] / "tests/fixtures/skill_pairs.json"


@dataclass(frozen=True)
class Pair:
    id: str
    job: str
    stronger: str
    weaker: str


class Evaluation(TypedDict):
    pairs: dict[str, dict[str, list[float | None]]]
    summary: dict[str, dict[str, int]]


def read_cases(path: Path) -> list[Pair]:
    return [Pair(**row) for row in json.loads(path.read_text(encoding="utf-8"))]


def order(stronger: float | None, weaker: float | None) -> str:
    if stronger is None or weaker is None:
        return "unavailable"
    if stronger == weaker:
        return "tie"
    return "win" if stronger > weaker else "loss"


def _scores(resume: str, job: Document) -> dict[str, float | None]:
    result = compare(Document(resume), job, [])
    return {
        "classic": result.classic,
        "keywords": result.current.keyword_coverage,
        "tf_idf": result.current.tf_idf,
        "full_text": result.current.full_document,
        "skills": result.assessment.score,
    }


def evaluate(cases: list[Pair]) -> Evaluation:
    pairs = {}
    summary: dict[str, dict[str, int]] = {}
    for case in cases:
        job = Document(case.job)
        stronger = _scores(case.stronger, job)
        weaker = _scores(case.weaker, job)
        pairs[case.id] = {}
        for name, score in stronger.items():
            pairs[case.id][name] = [score, weaker[name]]
            counts = summary.setdefault(
                name, dict.fromkeys(("win", "tie", "loss", "unavailable"), 0)
            )
            counts[order(score, weaker[name])] += 1
    return {"pairs": pairs, "summary": summary}


if __name__ == "__main__":
    print(json.dumps(evaluate(read_cases(CASES)), indent=2))
