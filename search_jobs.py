"""Find related jobs for one or more resumes with an optional in-memory Qdrant index."""

import argparse
import json
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from scripts.documents import SUPPORTED, Document, from_file
from scripts.matching import assess, criteria
from scripts.metrics import Embeddings, percent
from scripts.similarity.get_score import DIMENSIONS

COLLECTION = "jobs"


@dataclass(frozen=True)
class Match:
    resume_index: int
    job_index: int
    similarity: float
    coverage: float | None


def search(resumes: list[Document], jobs: list[Document], limit: int) -> list[Match]:
    """Embed once. Only numeric IDs and mean-pooled vectors enter Qdrant."""
    if limit < 1 or not resumes or not jobs:
        raise ValueError("Provide resumes, jobs and a positive result limit.")
    try:
        from qdrant_client import QdrantClient, models
    except ModuleNotFoundError as exc:
        raise RuntimeError("Run this command with uv run --extra search.") from exc

    model = Embeddings(doc.text for doc in [*jobs, *resumes])

    def pooled(doc: Document) -> list[float]:
        return model[doc.text].mean(axis=0).tolist()

    matches = []
    requirements = [criteria(job.body) for job in jobs]
    with closing(QdrantClient(":memory:")) as client:
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=models.VectorParams(
                size=DIMENSIONS, distance=models.Distance.COSINE
            ),
        )
        client.upsert(
            collection_name=COLLECTION,
            points=[
                models.PointStruct(id=i, vector=pooled(job))
                for i, job in enumerate(jobs)
            ],
        )
        for index, resume in enumerate(resumes):
            hits = client.query_points(
                collection_name=COLLECTION,
                query=pooled(resume),
                limit=min(limit, len(jobs)),
                with_payload=False,
            )
            for point in hits.points:
                job_index = int(point.id)
                coverage = assess(resume, requirements[job_index]).score
                matches.append(Match(index, job_index, percent(point.score), coverage))
    return matches


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "jobs", type=Path, help="Folder containing PDF, DOCX or text jobs"
    )
    parser.add_argument(
        "resumes", type=Path, nargs="+", help="One or more resume paths"
    )
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument(
        "--ocr", action="store_true", help="Use local OCR for scanned PDF pages."
    )
    args = parser.parse_args()
    try:
        paths = sorted(
            path
            for path in args.jobs.iterdir()
            if path.is_file() and path.suffix.lower() in SUPPORTED
        )
        matches = search(
            [from_file(path, ocr=args.ocr) for path in args.resumes],
            [from_file(path, ocr=args.ocr) for path in paths],
            args.limit,
        )
    except OSError:
        parser.error("Choose a readable folder of job descriptions.")
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            [
                {
                    "resume": hit.resume_index + 1,
                    "job": paths[hit.job_index].name,
                    "similarity": hit.similarity,
                    "coverage": hit.coverage,
                }
                for hit in matches
            ],
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
