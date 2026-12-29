"""Optional local ranking. The index stores vectors and ordinal IDs only."""

from contextlib import closing
from dataclasses import dataclass

import numpy as np

from .documents import Document
from .errors import InferenceError, InputError
from .matching import Criterion, assess, criteria, evidence_lines
from .metrics import Embeddings, percent
from .similarity.get_score import DIMENSIONS, text_windows
from .similarity.model import CHECKSUMS, MODEL_DIR, MODEL_NAME, checked_file

SKILL_WEIGHT = 0.70


@dataclass(frozen=True)
class Rank:
    resume: int
    coverage: float | None
    similarity: float
    score: float


def _vectors(texts: list[str], fastembed: bool) -> list[list[float]]:
    if not fastembed:
        model = Embeddings(texts)
        return [model[t].mean(axis=0).tolist() for t in texts]

    try:
        from fastembed import TextEmbedding
    except ImportError as exc:
        raise InferenceError(
            "FastEmbed needs Python 3.14 and uv sync --locked --extra fastembed."
        ) from exc

    for name in CHECKSUMS:
        checked_file(MODEL_DIR / name)
    chunks = [text_windows(t) for t in texts]
    encoder = TextEmbedding(
        MODEL_NAME,
        specific_model_path=str(MODEL_DIR),
        local_files_only=True,
        providers=["CPUExecutionProvider"],
        threads=4,
    )
    vectors = iter(
        encoder.embed([line for group in chunks for line in group], batch_size=8)
    )
    return [
        np.mean([next(vectors) for _ in group], axis=0).tolist() for group in chunks
    ]


def similarities(
    queries: list[str], documents: list[str], limit: int, *, fastembed: bool = False
) -> list[list[tuple[int, float]]]:
    if limit < 1 or not queries or not documents:
        raise InputError("Provide resumes, jobs and a positive result limit.")
    try:
        from qdrant_client import QdrantClient, models
    except ImportError as exc:
        raise InferenceError(
            "Enable local ranking with uv sync --locked --extra search."
        ) from exc

    vectors = _vectors(documents + queries, fastembed)
    results = []
    with closing(QdrantClient(":memory:")) as client:
        client.create_collection(
            "documents",
            vectors_config=models.VectorParams(
                size=DIMENSIONS, distance=models.Distance.COSINE
            ),
        )
        client.upsert(
            "documents",
            points=[
                models.PointStruct(id=i, vector=vector)
                for i, vector in enumerate(vectors[: len(documents)])
            ],
        )
        for query in vectors[len(documents) :]:
            hits = client.query_points(
                "documents",
                query=query,
                limit=min(limit, len(documents)),
                with_payload=False,
            )
            results.append([(int(p.id), percent(p.score)) for p in hits.points])
    return results


def rank_resumes(
    job: Document,
    resumes: list[Document],
    *,
    fastembed: bool = False,
    overrides: list[Criterion] | None = None,
) -> list[Rank]:
    """Score the whole pool before limiting. Break ties by original upload order."""
    if not resumes:
        raise InputError("Provide at least one resume.")
    requirements = criteria(job.body) if overrides is None else overrides
    texts = [
        "\n".join(dict.fromkeys(line for line, _ in evidence_lines(doc).values()))
        for doc in resumes
    ]
    usable = [i for i, text in enumerate(texts) if text]
    scores = [0.0] * len(resumes)
    if usable:
        (hits,) = similarities(
            [job.body], [texts[i] for i in usable], len(usable), fastembed=fastembed
        )
        for index, similarity in hits:
            scores[usable[index]] = max(0.0, similarity)
    rows = []
    for number, (resume, similarity) in enumerate(zip(resumes, scores), 1):
        coverage = assess(resume, requirements).score
        score = (
            similarity
            if coverage is None
            else (SKILL_WEIGHT * coverage + (1 - SKILL_WEIGHT) * similarity)
        )
        rows.append(Rank(number, coverage, similarity, round(score, 2)))
    return sorted(rows, key=lambda row: -row.score)
