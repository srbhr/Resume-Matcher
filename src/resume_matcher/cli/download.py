"""Download the pinned Qdrant copy of Classic's model and tokenizer once."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from resume_matcher.similarity.model import CHECKSUMS, MODEL_DIR, REVISION, checked_file


def install(name: str) -> None:
    target = MODEL_DIR / name
    if target.exists():
        try:
            checked_file(target)
            return
        except RuntimeError:
            pass  # Replace a damaged file only after verifying its replacement.
    url = f"https://huggingface.co/Qdrant/fast-bge-base-en/resolve/{REVISION}/{name}"
    with TemporaryDirectory(dir=MODEL_DIR) as tmp:
        candidate = Path(tmp) / name
        with urlopen(url, timeout=90) as response, candidate.open("wb") as output:
            while chunk := response.read(1 << 20):
                output.write(chunk)
                if output.tell() > 450_000_000:
                    raise ValueError("Model download exceeded the size limit.")
        checked_file(candidate).replace(target)


def main(argv: list[str]) -> None:
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    MODEL_DIR.mkdir(exist_ok=True, parents=True)
    for name in CHECKSUMS:
        install(name)
        print(f"Verified {name}")
