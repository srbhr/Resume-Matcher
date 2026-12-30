"""Read only the selected PDF members, never extract an untrusted archive."""

import csv
import io
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import ZipFile

from resume_matcher import InputError, parse_bytes
from resume_matcher.matching import evidence_lines
from resume_matcher.parsing.documents import MAX_BYTES

from .classify import signature
from .common import sample, source


def jobs(path, n):
    counts = Counter()
    records, seen = {}, set()
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        if not {"job_id", "title", "description"} <= set(rows.fieldnames or []):
            raise ValueError("Expected job_id, title and description")
        for row in rows:
            counts["raw_jobs"] += 1
            key, title, body = [
                (row[k] or "").strip() for k in ("job_id", "title", "description")
            ]
            if not key or not title or not body:
                counts["missing_fields"] += 1
                continue
            if key in records:
                counts["duplicate_id"] += 1
                continue
            text = title + "\n" + body
            digest = signature(text)
            if digest in seen:
                counts["duplicate_content"] += 1
                continue
            seen.add(digest)
            records[key] = text
    if len(records) < n:
        raise ValueError("Too few jobs")
    counts["retained_jobs"] = len(records)
    return {key: records[key] for key in sample(records, n)}, counts


def annotations(z, ids):
    path, meta = source("annotations.zip")
    with ZipFile(path) as tags:
        files = [n for n in tags.namelist() if n.endswith(".json")]
        direct = ids.intersection(Path(f).stem for f in files)
        known = {
            signature(json.loads(tags.read(f))["annotations"][0][0]) for f in files
        }
    with z.open("Resume/Resume.csv") as stream:
        rows = csv.DictReader(
            io.TextIOWrapper(stream, encoding="utf-8-sig", newline="")
        )
        matches = {r["ID"] for r in rows if signature(r["Resume_str"]) in known}
    meta.update(
        files=len(files), id_matches=len(direct), exact_text_matches=len(ids & matches)
    )
    return meta


def resumes(path, n):
    with ZipFile(path) as z:
        files = [f for f in z.infolist() if f.filename.lower().endswith(".pdf")]
        lookup = {Path(f.filename).stem: f for f in files}
        if len(lookup) != len(files):
            raise ValueError("Duplicate PDF ID")
        try:
            meta = annotations(z, set(lookup))
        except (OSError, KeyError, ValueError):
            meta = {"skipped": "annotation data unavailable or incompatible"}
        counts = Counter(raw_pdfs=len(files))

        def parse(key):
            member = lookup[key]
            try:
                if member.file_size > MAX_BYTES:
                    return None
                doc = parse_bytes(z.read(member), ".pdf")
                if evidence_lines(doc):
                    return doc
            except InputError:
                return None
            return None

        result, seen = {}, set()
        order = sample(lookup, len(lookup))
        with ThreadPoolExecutor(4) as pool:
            offset = 0
            while len(result) < n and offset < len(order):
                keys = order[offset : offset + n - len(result)]
                offset += len(keys)
                for key, doc in zip(keys, pool.map(parse, keys), strict=True):
                    if not doc:
                        counts["invalid_pdf"] += 1
                    elif (sig := signature(doc.body)) in seen:
                        counts["duplicate_resume"] += 1
                    else:
                        result[key] = doc
                        seen.add(sig)
    counts["attempted_pdfs"] = offset
    return result, counts, meta
