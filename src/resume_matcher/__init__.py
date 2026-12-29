"""Parse a resume once and compare it against a job on this device."""

from .errors import InferenceError, InputError
from .matcher import ResumeMatcher
from .matching import Assessment, Criterion, Evidence, manual_criteria
from .parsing.documents import Document, Line, ParseInfo
from .parsing.documents import from_bytes as parse_bytes
from .parsing.documents import from_file as parse_file

__all__ = [
    "Assessment",
    "Criterion",
    "Document",
    "Evidence",
    "InferenceError",
    "InputError",
    "Line",
    "ParseInfo",
    "ResumeMatcher",
    "manual_criteria",
    "parse_bytes",
    "parse_file",
]
