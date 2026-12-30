"""Local-only inputs, pinned public sources and aggregate run metadata."""

import hashlib
import json
import platform
import subprocess
from pathlib import Path
from random import Random
from urllib.request import urlopen

ROOT = Path(".cache/ats-evals")
SEED = 42
HUMAN = "7ee8f043c6e31ee94cb67f5e60b069901b533adf"
FIT = "08978e21714984bb417547d2c0f9b477f5298163"
ANN = "2bd34675d22f6ad49fb556db08312f1870e23a7d"
POSTINGS = "cb54240684b6ae7c847330765886b6d48e753e6b"
SOURCES = {
    "human.zip": (
        f"https://codeload.github.com/NataliaVanetik/vacancy-resume-matching-dataset/zip/{HUMAN}",
        HUMAN,
        "GPL-3.0 repository",
    ),
    "annotations.zip": (
        f"https://raw.githubusercontent.com/paulgreaney/ResumeParsing/{ANN}/ResumeParsingAnnotations.zip",
        ANN,
        "No clear license, local checks only",
    ),
    "postings.csv": (
        f"https://huggingface.co/datasets/datastax/linkedin_job_listings/resolve/{POSTINGS}/postings.csv",
        POSTINGS,
        "No declared license, local checks only",
    ),
    "Resume Dataset.zip": (
        "https://www.kaggle.com/datasets/snehaanbhawal/resume-dataset",
        None,
        "Kaggle lists CC0, supplied archive",
    ),
    **{
        f"{part}.csv": (
            f"https://huggingface.co/datasets/cnamuangtoun/resume-job-description-fit/resolve/{FIT}/{part}.csv",
            FIT,
            "No declared license or verified label provenance",
        )
        for part in ("train", "test")
    },
}


def write(name, obj):
    ROOT.mkdir(parents=True, exist_ok=True)
    path = ROOT / name
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def source(name, local=None):
    path = Path(local).expanduser() if local else ROOT / name
    url, revision, terms = SOURCES[name]
    if not path.exists() and local is None:
        ROOT.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        with urlopen(url, timeout=90) as response, tmp.open("wb") as output:
            while block := response.read(1 << 20):
                output.write(block)
                if output.tell() > 600_000_000:
                    raise ValueError("Unexpected dataset size")
        tmp.replace(path)
    return path, {
        "url": url,
        "revision": revision,
        "local_copy": bool(local),
        "sha256": digest(path),
        "terms": terms,
    }


def sample(ids, n):
    return Random(SEED).sample(sorted(ids), n)


def save(stage, sources, metrics, queries):
    from resume_matcher.similarity.model import MODEL_NAME, REVISION

    manifest = {
        "seed": SEED,
        "sources": sources,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "model": MODEL_NAME,
        "revision": REVISION,
        "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "counts": metrics["counts"],
    }
    write(stage + ".manifest.json", manifest)
    write(stage + ".queries.json", queries)
    write(stage + ".metrics.json", metrics)
    print(stage, metrics["counts"], flush=True)
