"""Generate per-file keyword records only on explicit request."""

from scripts.documents import SUPPORTED

from .scripts.processor import DATA, FOLDERS, Processor


def run_first() -> None:
    for role, folder in FOLDERS.items():
        for path in sorted((DATA / folder).iterdir()):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED:
                continue
            if not Processor(path.name, role).process():
                raise ValueError(f"Unable to prepare a {role} document.")
