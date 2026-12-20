"""Resume improvement service using LLM."""

import copy
import json
import logging
import re
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Callable, Literal

from pydantic import BaseModel, ValidationError

from app.llm import (
    complete_json,
    get_llm_config,
    get_model_name,
    get_safe_max_tokens,
    warm_model_limits,
)
from app.prompts import (
    CRITICAL_TRUTHFULNESS_RULES,
    DEFAULT_IMPROVE_PROMPT_ID,
    DIFF_FIXED_ROWS_INSTRUCTION,
    DIFF_IMPROVE_PROMPT,
    DIFF_STRATEGY_INSTRUCTIONS,
    EXTRACT_KEYWORDS_PROMPT,
    IMPROVE_RESUME_PROMPTS,
    SKILL_TARGET_PLAN_PROMPT,
    get_language_name,
)
from app.prompts.templates import IMPROVE_SCHEMA_EXAMPLE
from app.schemas import ResumeData, ResumeDiffSummary, ResumeFieldDiff
from app.schemas.models import (
    SKILL_ROW_BREAK,
    DiffFieldType,
    Education,
    Experience,
    ImproveDiffResult,
    Project,
    ResumeChange,
    has_skill_row_layout,
    skill_names,
    skills_end_in_open_label,
)
from app.services.parser import has_meaningful_resume_content
from app.services.resume_preservation import pair_with_source
from app.services.text_match import keyword_in_text, normalize_skill_key

logger = logging.getLogger(__name__)

# LLM-011: Prompt injection patterns to sanitize
_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"disregard\s+(all\s+)?above",
    r"forget\s+(everything|all)",
    r"new\s+instructions?:",
    r"system\s*:",
    r"<\s*/?\s*system\s*>",
    r"\[\s*INST\s*\]",
    r"\[\s*/\s*INST\s*\]",
]


def _validate_string_list_field(
    result: dict[str, Any],
    field: str,
) -> list[str]:
    """Return a normalized required list of non-empty strings."""
    value = result.get(field)
    if not isinstance(value, list):
        raise ValueError(f"LLM response requires a '{field}' list")
    if any(not isinstance(item, str) or not item.strip() for item in value):
        raise ValueError(f"LLM response field '{field}' must contain text")
    return [item.strip() for item in value]


def _text_items(value: Any) -> list[str]:
    """The text in ``value`` as a list: a string is one item, anything else none."""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _validate_keyword_result(result: dict[str, Any]) -> dict[str, Any]:
    """Validate keyword fields consumed by tailoring while allowing sparse output."""
    validated = dict(result)
    for field in ("required_skills", "preferred_skills", "keywords"):
        validated[field] = _validate_string_list_field(result, field)
    if "key_responsibilities" in result:
        validated["key_responsibilities"] = _validate_string_list_field(
            result, "key_responsibilities"
        )
    # Stored with the job but read by no step of tailoring, so a shape the model
    # got wrong is tidied, never a reason to refuse the answer: a posting that
    # names no degree comes back as null or "", and refusing that three times
    # failed the whole request.
    for field in ("experience_requirements", "education_requirements"):
        if field in result:
            validated[field] = _text_items(result[field])
    return validated


def _validate_diff_result(result: dict[str, Any]) -> dict[str, Any]:
    """Validate an explicit diff result, including a legitimate empty list."""
    if "changes" not in result:
        raise ValueError("LLM diff response is missing 'changes'")
    return ImproveDiffResult.model_validate(result).model_dump()


def _validate_skill_plan_result(result: dict[str, Any]) -> dict[str, Any]:
    """Validate an explicit skill-target plan without coercing invalid leaves."""
    raw_targets = result.get("target_skills")
    if not isinstance(raw_targets, list):
        raise ValueError("LLM skill plan requires a 'target_skills' list")

    normalized: list[dict[str, str]] = []
    for target in raw_targets:
        if isinstance(target, str):
            skill = target.strip()
            reason = ""
        elif isinstance(target, dict):
            raw_skill = target.get("skill")
            raw_reason = target.get("reason", "")
            if not isinstance(raw_skill, str) or not isinstance(raw_reason, str):
                raise ValueError("Skill targets require text skill and reason fields")
            skill = raw_skill.strip()
            reason = raw_reason.strip()
        else:
            raise ValueError("Skill targets must be strings or objects")
        if not skill:
            raise ValueError("Skill targets cannot be blank")
        normalized.append({"skill": skill, "reason": reason})

    raw_notes = result.get("strategy_notes", "")
    if not isinstance(raw_notes, str):
        raise ValueError("Skill plan strategy_notes must be text")

    return {
        **result,
        "target_skills": normalized,
        "strategy_notes": raw_notes.strip(),
    }


def _validate_resume_result(result: dict[str, Any]) -> dict[str, Any]:
    """Validate schema and reject a structurally valid but empty resume."""
    validated = ResumeData.model_validate(result).model_dump()
    if not has_meaningful_resume_content(validated):
        raise ValueError("LLM returned an empty structured resume")
    return validated


@dataclass(frozen=True)
class DiffConfidence:
    added: str
    removed: str
    modified: str


def _sanitize_user_input(text: str) -> str:
    """LLM-011: Sanitize user input to prevent prompt injection.

    Removes or redacts common injection patterns that could manipulate LLM behavior.
    """
    sanitized = text
    for pattern in _INJECTION_PATTERNS:
        sanitized = re.sub(pattern, "[REDACTED]", sanitized, flags=re.IGNORECASE)
    return sanitized


# ---------------------------------------------------------------------------
# Diff-based improvement: path resolution, applier, verifier, LLM generator
# ---------------------------------------------------------------------------

_PATH_SEGMENT_RE = re.compile(r"([a-zA-Z_]+)(?:\[(\d+)\])?")

# Allowed path patterns — only these can be modified by diffs
_ALLOWED_PATH_PATTERNS = [
    re.compile(r"^summary$"),
    re.compile(r"^workExperience\[\d+\]\.description(\[\d+\])?$"),
    re.compile(r"^personalProjects\[\d+\]\.description(\[\d+\])?$"),
    # Education description is a single string (Education.description: str | None),
    # so only the scalar path is allowed — not a [j]-indexed bullet form.
    re.compile(r"^education\[\d+\]\.description$"),
    re.compile(r"^additional\.technicalSkills$"),
    re.compile(r"^additional\.languages$"),
    re.compile(r"^additional\.certificationsTraining$"),
    re.compile(r"^additional\.awards$"),
]

# Blocked path prefixes — always rejected
_BLOCKED_PATH_PREFIXES = frozenset(
    {
        "personalInfo",
        "customSections",
        "sectionMeta",
    }
)

# Blocked field names — rejected when they appear as the leaf of a path
_BLOCKED_FIELD_NAMES = frozenset(
    {
        "years",
        "company",
        "institution",
        "title",
        "degree",
        "name",
        "role",
        "github",
        "website",
        "location",
        "id",
    }
)

# Starting only where a digit run starts keeps a long unsuffixed run linear.
_METRIC_RE = re.compile(r"(?<!\d)\d+[%x]|\$\d+")


def _is_path_allowed(path: str) -> bool:
    """Check if a path is in the allowed whitelist."""
    return any(p.match(path) for p in _ALLOWED_PATH_PATTERNS)


def _is_path_blocked(path: str) -> bool:
    """Check if a path matches any blocked pattern."""
    for prefix in _BLOCKED_PATH_PREFIXES:
        if (
            path == prefix
            or path.startswith(prefix + ".")
            or path.startswith(prefix + "[")
        ):
            return True

    # Check if the leaf field is blocked
    segments = path.split(".")
    if segments:
        last_segment = segments[-1]
        field_name = re.sub(r"\[\d+\]$", "", last_segment)
        # "description" is the one allowed field that shares a name pattern
        if field_name in _BLOCKED_FIELD_NAMES and field_name != "description":
            return True

    if path.startswith("education"):
        # Education descriptions may be tailored; degree/institution/years stay
        # blocked (they are also caught by the blocked-leaf-name check above).
        if re.match(r"^education\[\d+\]\.description$", path):
            return False
        return True

    return False


def _resolve_path(data: dict[str, Any], path: str) -> tuple[Any, bool]:
    """Resolve a dot+bracket path to a value in the data dict.

    Returns:
        (value, success). On failure returns (None, False).
    """
    current: Any = data
    for segment_match in _PATH_SEGMENT_RE.finditer(path):
        key = segment_match.group(1)
        index_str = segment_match.group(2)

        if not isinstance(current, dict) or key not in current:
            return None, False
        current = current[key]

        if index_str is not None:
            index = int(index_str)
            if not isinstance(current, list) or index < 0 or index >= len(current):
                return None, False
            current = current[index]

    return current, True


def _set_at_path(data: dict[str, Any], path: str, value: Any) -> bool:
    """Set a value at the given path. Returns True on success."""
    segments = list(_PATH_SEGMENT_RE.finditer(path))
    if not segments:
        return False

    # Navigate to parent of the target
    current: Any = data
    for seg in segments[:-1]:
        key = seg.group(1)
        index_str = seg.group(2)

        if not isinstance(current, dict) or key not in current:
            return False
        current = current[key]

        if index_str is not None:
            index = int(index_str)
            if not isinstance(current, list) or index < 0 or index >= len(current):
                return False
            current = current[index]

    # Set on the final segment
    last = segments[-1]
    key = last.group(1)
    index_str = last.group(2)

    if index_str is not None:
        if not isinstance(current, dict) or key not in current:
            return False
        target = current[key]
        index = int(index_str)
        if not isinstance(target, list) or index < 0 or index >= len(target):
            return False
        target[index] = value
    else:
        if not isinstance(current, dict):
            return False
        current[key] = value

    return True


def _verify_original_matches(actual: Any, expected: str | list[str] | None) -> bool:
    """Verify that the original text from the diff matches the actual value.

    A replace must quote what it replaces: without ``original`` there is
    nothing to verify, so the change is rejected rather than applied blind.
    """
    if not isinstance(expected, str):
        return False  # a non-str original on a text action is malformed — reject
    if not isinstance(actual, str):
        return False
    return actual.strip().casefold() == expected.strip().casefold()


def is_fixed_row_append(
    change: ResumeChange, fixed_row_sections: tuple[str, ...]
) -> bool:
    """Whether ``change`` appends a row to a section whose bullet set is fixed."""
    section = change.path.split("[", 1)[0]
    return change.action == "append" and section in fixed_row_sections


_BULLET_LIST_PATH_RE = re.compile(
    r"^(?:workExperience|personalProjects)\[\d+\]\.description$"
)


def _bullet_order(source_rows: list[Any], proposed: list[Any]) -> list[int] | None:
    """Indices of ``source_rows`` in the order of ``proposed``, or None.

    ``proposed`` must be an exact permutation of the source bullets (compared
    case-insensitively); anything else is not a pure reorder.
    """
    if len(proposed) != len(source_rows) or not all(
        isinstance(item, str) for item in proposed
    ):
        return None
    remaining: dict[str, list[int]] = {}
    for index, row in enumerate(source_rows):
        if not isinstance(row, str):
            return None
        remaining.setdefault(row.strip().casefold(), []).append(index)
    order: list[int] = []
    for item in proposed:
        bucket = remaining.get(item.strip().casefold())
        if not bucket:
            return None
        order.append(bucket.pop(0))
    return order


def _apply_bullet_order(result: dict[str, Any], path: str, order: list[int]) -> bool:
    entry_path = path.rsplit(".", 1)[0]
    entry, resolved = _resolve_path(result, entry_path)
    if not resolved or not isinstance(entry, dict):
        return False
    rows = entry.get("description")
    if not isinstance(rows, list) or len(rows) != len(order):
        return False
    entry["description"] = [rows[i] for i in order]
    styles = entry.get("descriptionStyles")
    if isinstance(styles, list) and len(styles) == len(order):
        entry["descriptionStyles"] = [styles[i] for i in order]
    return True


def _names_unsupported_skill(
    change: ResumeChange, unsupported_skills: Sequence[str]
) -> bool:
    """Whether a rewrite's text names a job skill the resume names nowhere."""
    if not isinstance(change.value, str) or change.path.startswith("additional."):
        return False
    named = [
        skill for skill in unsupported_skills if keyword_in_text(skill, change.value)
    ]
    if named:
        logger.info(
            "Diff rejected (names a skill the resume lacks): path=%s skills=%s",
            change.path,
            named,
        )
    return bool(named)


def apply_diffs(
    original: dict[str, Any],
    changes: list[ResumeChange],
    allowed_skill_targets: Sequence[dict[str, Any] | str] | None = None,
    *,
    fixed_row_sections: tuple[str, ...] = (),
    allow_bullet_reorder: bool = False,
    unsupported_skills: Sequence[str] = (),
) -> tuple[dict[str, Any], list[ResumeChange], list[ResumeChange]]:
    """Apply verified diffs to original resume.

    Each change goes through 4 gates:
    1. Path is in allowed whitelist
    2. Path is not in blocked list
    3. Path resolves to an actual value in the original
    4. Original text matches (for replace actions)

    For reorder: validates the new list contains exactly the same items.

    Args:
        original: The original resume data (ResumeData-compatible dict)
        changes: List of changes from the LLM
        allowed_skill_targets: Verified skill targets allowed for add_skill actions
        fixed_row_sections: Sections whose bullet set the harness already chose;
            appends to them are rejected so rewriting never adds bullets
        allow_bullet_reorder: Whether a "reorder" of a work or project entry's
            bullets is allowed (heavy rewrite). It names the original bullets in
            their new order and is applied after every other change, so replaces
            keep addressing the original indices.
        unsupported_skills: Job skills the resume names nowhere (see
            ``jd_skills_missing_from_resume``). A replace or append whose text
            names one is rejected and the original row stays: such a skill may
            join the skills list through add_skill, never the summary or a bullet.

    Returns:
        (result_dict, applied_changes, rejected_changes)
    """
    result = copy.deepcopy(original)
    applied: list[ResumeChange] = []
    rejected: list[ResumeChange] = []
    allowed_skill_keys = _build_allowed_skill_target_keys(allowed_skill_targets)
    bullet_orders: list[tuple[ResumeChange, list[int]]] = []

    for change in changes:
        path = change.path
        action = change.action

        # Gate 1: Path must be in allowed whitelist
        if not _is_path_allowed(path):
            logger.info("Diff rejected (not in allowed list): %s", path)
            rejected.append(change)
            continue

        # Gate 2: Path must not be blocked
        if _is_path_blocked(path):
            logger.info("Diff rejected (blocked path): %s", path)
            rejected.append(change)
            continue

        # Gate 3: Path must resolve to a real value
        actual_value, resolved = _resolve_path(result, path)
        if not resolved:
            logger.info("Diff rejected (path not found): %s", path)
            rejected.append(change)
            continue

        if action == "replace":
            # Gate 4: Original text must match what's actually there
            if not _verify_original_matches(actual_value, change.original):
                logger.info(
                    "Diff rejected (original mismatch): path=%s expected=%r actual=%r",
                    path,
                    change.original,
                    actual_value,
                )
                rejected.append(change)
                continue

            # Replace must use a string value (not list)
            if not isinstance(change.value, str):
                logger.info("Diff rejected (replace with non-string value): %s", path)
                rejected.append(change)
                continue

            if _names_unsupported_skill(change, unsupported_skills):
                rejected.append(change)
                continue

            if not _set_at_path(result, path, change.value):
                rejected.append(change)
                continue
            applied.append(change)

        elif action == "append":
            if is_fixed_row_append(change, fixed_row_sections):
                logger.info("Diff rejected (append to a fixed bullet set): %s", path)
                rejected.append(change)
                continue
            if not isinstance(actual_value, list):
                logger.info("Diff rejected (append to non-list): %s", path)
                rejected.append(change)
                continue
            # Append must use a non-empty string (not list, to avoid nested lists)
            if not isinstance(change.value, str) or not change.value.strip():
                logger.info(
                    "Diff rejected (append non-string or empty value): %s", path
                )
                rejected.append(change)
                continue
            if _names_unsupported_skill(change, unsupported_skills):
                rejected.append(change)
                continue
            actual_value.append(change.value)
            applied.append(change)

        elif action == "reorder" and _BULLET_LIST_PATH_RE.match(path):
            source_rows, _ = _resolve_path(original, path)
            order = (
                _bullet_order(source_rows, change.value)
                if allow_bullet_reorder
                and isinstance(source_rows, list)
                and isinstance(change.value, list)
                else None
            )
            if order is None or any(queued.path == path for queued, _ in bullet_orders):
                logger.info("Diff rejected (bullet reorder): %s", path)
                rejected.append(change)
                continue
            bullet_orders.append((change, order))

        elif action == "reorder":
            if not isinstance(actual_value, list) or not isinstance(change.value, list):
                rejected.append(change)
                continue
            if path == "additional.technicalSkills" and has_skill_row_layout(
                actual_value
            ):
                # The user laid the skills out in rows ("---" breaks or bare
                # "Label:" lines); a relevance reorder would move skills between
                # rows. Keep the order and only add verified new skills after it.
                existing = skill_names(actual_value)
                added: list[str] = []
                for item in change.value:
                    skill = item.strip() if isinstance(item, str) else ""
                    if (
                        skill
                        and skill.casefold() not in existing
                        and normalize_skill_key(skill) in allowed_skill_keys
                    ):
                        added.append(skill)
                        existing.add(skill.casefold())
                if not added:
                    logger.info("Diff rejected (skills keep their rows): %s", path)
                    rejected.append(change)
                    continue
                if skills_end_in_open_label(actual_value):
                    actual_value.append(SKILL_ROW_BREAK)
                actual_value.extend(added)
                applied.append(change)
                continue
            orig_set = sorted(s.casefold() for s in actual_value if isinstance(s, str))
            new_set = sorted(s.casefold() for s in change.value if isinstance(s, str))
            reordered: list[str] = []
            if orig_set == new_set:
                # Pure permutation: map the new order back to original casing.
                casefold_to_originals: dict[str, list[str]] = {}
                for item in actual_value:
                    if isinstance(item, str):
                        casefold_to_originals.setdefault(item.casefold(), []).append(
                            item
                        )
                for item in change.value:
                    if isinstance(item, str):
                        originals = casefold_to_originals.get(item.casefold(), [])
                        reordered.append(originals.pop(0) if originals else item)
            else:
                # Salvage (issue #736): the LLM folded new/removed items into a
                # reorder. Rather than dropping the whole change, apply the SAFE
                # subset *in the requested order*: walk the proposed list, placing
                # each existing item where the model put it (so prioritized JD
                # skills stay near the top) and — for the skills list only —
                # inserting new items that pass the SAME verified gate as
                # add_skill. Originals the model omitted are appended at the end
                # so a real item is never silently lost. Other lists
                # (languages/certs/awards) have no verifier, so new items are
                # dropped to avoid fabrication.
                casefold_to_originals: dict[str, list[str]] = {}
                for item in actual_value:
                    if isinstance(item, str):
                        casefold_to_originals.setdefault(item.casefold(), []).append(
                            item
                        )
                original_cfs = set(casefold_to_originals)
                is_skills = path == "additional.technicalSkills"
                added_new: set[str] = set()
                for item in change.value:
                    if not isinstance(item, str):
                        continue
                    cf = item.casefold()
                    if cf in original_cfs:
                        bucket = casefold_to_originals[cf]
                        if (
                            bucket
                        ):  # place original in requested position (dupes preserved)
                            reordered.append(bucket.pop(0))
                        # else: a duplicate of an already-placed original — skip
                    elif is_skills and cf not in added_new:
                        skill = item.strip()
                        if skill and normalize_skill_key(skill) in allowed_skill_keys:
                            reordered.append(
                                skill
                            )  # verified new skill, requested position
                            added_new.add(cf)
                        else:
                            logger.info(
                                "Reorder salvage dropped unverified skill: %s", skill
                            )
                    # else: non-skills new item → dropped (no verifier to ground it)
                for item in actual_value:  # append any originals the model omitted
                    if isinstance(item, str):
                        bucket = casefold_to_originals[item.casefold()]
                        if bucket:
                            reordered.append(bucket.pop(0))
                logger.info("Diff reorder salvaged (item-set mismatch): %s", path)
            if not _set_at_path(result, path, reordered):
                rejected.append(change)
                continue
            applied.append(change)

        elif action == "add_skill":
            if path != "additional.technicalSkills":
                logger.info("Diff rejected (add_skill outside skills): %s", path)
                rejected.append(change)
                continue
            if not isinstance(actual_value, list):
                logger.info("Diff rejected (add_skill to non-list): %s", path)
                rejected.append(change)
                continue
            if not isinstance(change.value, str) or not change.value.strip():
                logger.info("Diff rejected (add_skill empty/non-string): %s", path)
                rejected.append(change)
                continue
            new_skill = change.value.strip()
            # Count skills inside "Label: a, b" lines too, so a grouped skill
            # is not added a second time.
            if new_skill.casefold() in skill_names(actual_value):
                logger.info("Diff rejected (duplicate skill): %s", new_skill)
                rejected.append(change)
                continue
            if normalize_skill_key(new_skill) not in allowed_skill_keys:
                logger.info(
                    "Diff rejected (skill not in verified targets): %s", new_skill
                )
                rejected.append(change)
                continue
            if skills_end_in_open_label(actual_value):
                actual_value.append(SKILL_ROW_BREAK)
            actual_value.append(new_skill)
            applied.append(change)

        else:
            logger.info("Diff rejected (unknown action): %s", action)
            rejected.append(change)

    for change, order in bullet_orders:
        if _apply_bullet_order(result, change.path, order):
            applied.append(change)
        else:
            rejected.append(change)

    return result, applied, rejected


def _count_description_words(data: dict[str, Any]) -> int:
    """Count total words in all description and summary fields."""
    total = 0
    for key in ("workExperience", "personalProjects"):
        for entry in data.get(key, []):
            if isinstance(entry, dict):
                desc = entry.get("description", [])
                if isinstance(desc, list):
                    total += sum(len(str(d).split()) for d in desc)
                elif isinstance(desc, str):
                    total += len(desc.split())
    summary = data.get("summary", "")
    if isinstance(summary, str):
        total += len(summary.split())
    return total


def verify_diff_result(
    original: dict[str, Any],
    result: dict[str, Any],
    applied_changes: list[ResumeChange],
    job_keywords: dict[str, Any],
) -> list[str]:
    """Local quality checks on the diff result. Returns list of warnings.

    All checks are local (zero LLM cost). Warnings are informational —
    they don't block the response.
    """
    warnings: list[str] = []

    # Check 1: No empty result
    if not applied_changes:
        warnings.append("No changes were applied — resume returned unchanged")
        return warnings

    # Check 2: Section counts preserved
    for key, label in [
        ("workExperience", "work experience"),
        ("education", "education"),
        ("personalProjects", "project"),
    ]:
        orig_count = len(original.get(key, []))
        result_count = len(result.get(key, []))
        if orig_count != result_count:
            warnings.append(
                f"Section count changed: {label} ({orig_count} → {result_count})"
            )

    # Check 3: Identity fields unchanged
    for key, id_fields in [
        ("workExperience", ["company", "title"]),
        ("education", ["institution", "degree"]),
    ]:
        orig_entries = original.get(key, [])
        result_entries = result.get(key, [])
        for i, (orig, res) in enumerate(zip(orig_entries, result_entries)):
            if not isinstance(orig, dict) or not isinstance(res, dict):
                continue
            for field in id_fields:
                o_val = str(orig.get(field, "")).strip()
                r_val = str(res.get(field, "")).strip()
                if o_val and o_val != r_val:
                    warnings.append(
                        f"Identity field changed: {key}[{i}].{field} "
                        f"('{o_val}' → '{r_val}')"
                    )

    # Check 4: Word count ratio
    orig_words = _count_description_words(original)
    result_words = _count_description_words(result)
    if orig_words > 0 and result_words > orig_words * 1.8:
        warnings.append(
            f"Word count increased significantly: "
            f"{orig_words} → {result_words} ({result_words / orig_words:.1f}x)"
        )

    # Check 5: Invented metrics (covers both replace and append)
    for change in applied_changes:
        if change.action in ("replace", "append") and isinstance(change.value, str):
            new_metrics = set(_METRIC_RE.findall(change.value))
            # For append, original is None — any metric is potentially invented
            original_text = change.original if isinstance(change.original, str) else ""
            old_metrics = set(_METRIC_RE.findall(original_text))
            invented = new_metrics - old_metrics
            if invented:
                warnings.append(
                    f"Possible invented metric in {change.path}: "
                    f"{', '.join(invented)} (not in original)"
                )

    return warnings


async def generate_resume_diffs(
    original_resume: str,
    job_description: str,
    job_keywords: dict[str, Any],
    language: str = "en",
    prompt_id: str | None = None,
    original_resume_data: dict[str, Any] | None = None,
    skill_targets: list[dict[str, Any]] | None = None,
    *,
    fixed_row_sections: tuple[str, ...] = (),
) -> ImproveDiffResult:
    """Generate targeted resume diffs via LLM.

    Instead of asking the LLM for the full resume, asks for a list of
    targeted changes. Each change specifies a path, action, and new value.

    Args:
        original_resume: Resume content (markdown)
        job_description: Target job description
        job_keywords: Extracted job keywords
        language: Output language code (en, es, zh, ja)
        prompt_id: Strategy id (nudge/keywords/full)
        original_resume_data: Structured resume JSON
        skill_targets: Verified skill targets from the planning pass
        fixed_row_sections: Sections whose bullet set the harness already chose;
            the prompt tells the LLM not to append bullets to them

    Returns:
        ImproveDiffResult with list of changes and strategy notes
    """
    keywords_str = _prepare_keywords_for_prompt(job_keywords)
    output_language = get_language_name(language)

    selected_id = prompt_id or DEFAULT_IMPROVE_PROMPT_ID
    if selected_id not in DIFF_STRATEGY_INSTRUCTIONS:
        logger.warning(
            "Unknown prompt_id '%s'; using default diff strategy.",
            selected_id,
        )
    strategy_instruction = DIFF_STRATEGY_INSTRUCTIONS.get(
        selected_id, DIFF_STRATEGY_INSTRUCTIONS[DEFAULT_IMPROVE_PROMPT_ID]
    )
    if fixed_row_sections:
        strategy_instruction += " " + DIFF_FIXED_ROWS_INSTRUCTION.format(
            sections=" and ".join(fixed_row_sections)
        )

    # LLM-011: Sanitize job description
    sanitized_jd = _sanitize_user_input(job_description)

    # Use structured JSON if available with month precision, else markdown
    if original_resume_data is not None:
        if _has_month_in_dates(original_resume_data):
            resume_input = json.dumps(original_resume_data, ensure_ascii=False)
        else:
            resume_input = original_resume
    else:
        resume_input = original_resume

    prompt = DIFF_IMPROVE_PROMPT.format(
        strategy_instruction=strategy_instruction,
        output_language=output_language,
        job_keywords=keywords_str,
        skill_targets=_prepare_skill_targets_for_prompt(skill_targets),
        job_description=sanitized_jd,
        original_resume=resume_input,
    )

    config = get_llm_config()
    await warm_model_limits(config)
    model_name = get_model_name(config)
    result = await complete_json(
        prompt=prompt,
        system_prompt="You are an expert resume editor. Output only valid JSON with targeted changes.",
        max_tokens=get_safe_max_tokens(model_name, config=config),
        schema_type="diff",
        response_validator=_validate_diff_result,
        operation="resume_diff",
    )

    return ImproveDiffResult.model_validate(_validate_diff_result(result))


async def extract_job_keywords(job_description: str) -> dict[str, Any]:
    """Extract keywords and requirements from job description.

    Args:
        job_description: Raw job description text

    Returns:
        Structured keywords and requirements
    """
    # LLM-011: Sanitize job description before using in prompt
    sanitized_jd = _sanitize_user_input(job_description)
    prompt = EXTRACT_KEYWORDS_PROMPT.format(job_description=sanitized_jd)

    result = await complete_json(
        prompt=prompt,
        system_prompt="You are an expert job description analyzer.",
        schema_type="keywords",
        response_validator=_validate_keyword_result,
        operation="job_keywords",
    )
    return _validate_keyword_result(result)


MONTH_PATTERN = re.compile(
    r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b",
    re.IGNORECASE,
)


def _has_month_in_dates(data: dict[str, Any]) -> bool:
    """Check whether any years field in the structured data includes a month."""
    for section_key in ("workExperience", "education", "personalProjects"):
        entries = data.get(section_key, [])
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if isinstance(entry, dict):
                years = entry.get("years", "")
                if isinstance(years, str) and MONTH_PATTERN.search(years):
                    return True
    custom_sections = data.get("customSections", {})
    if isinstance(custom_sections, dict):
        for section in custom_sections.values():
            if isinstance(section, dict) and section.get("sectionType") == "itemList":
                items = section.get("items", [])
                if not isinstance(items, list):
                    continue
                for item in items:
                    if isinstance(item, dict):
                        years = item.get("years", "")
                        if isinstance(years, str) and MONTH_PATTERN.search(years):
                            return True
    return False


def _prepare_keywords_for_prompt(job_keywords: dict[str, Any]) -> str:
    """Format job keywords as a focused, readable list for the LLM prompt.

    Extracts only actionable fields (skills and keywords) and drops
    informational fields that add noise without helping the LLM tailor.
    """
    sections: list[str] = []

    required = job_keywords.get("required_skills", [])
    if required:
        sections.append(
            "Required skills to emphasize:\n- " + "\n- ".join(str(s) for s in required)
        )

    preferred = job_keywords.get("preferred_skills", [])
    if preferred:
        sections.append(
            "Preferred skills (include only if resume supports them):\n- "
            + "\n- ".join(str(s) for s in preferred)
        )

    keywords = job_keywords.get("keywords", [])
    if keywords:
        sections.append(
            "Additional keywords to weave in naturally:\n- "
            + "\n- ".join(str(k) for k in keywords)
        )

    return "\n\n".join(sections) if sections else "No specific keywords extracted."


def _extract_skill_index(items: Any) -> dict[str, str]:
    """Build a normalized skill index from a string list."""
    if not isinstance(items, list):
        return {}
    index: dict[str, str] = {}
    for item in items:
        if not isinstance(item, str):
            continue
        skill = item.strip()
        if skill:
            index.setdefault(normalize_skill_key(skill), skill)
    return index


def _build_allowed_skill_target_keys(
    allowed_skill_targets: Sequence[dict[str, Any] | str] | None,
) -> set[str]:
    """Build normalized keys for skills approved by the planning verifier."""
    keys: set[str] = set()
    for target in allowed_skill_targets or []:
        if isinstance(target, str):
            skill = target
        elif isinstance(target, dict):
            skill = str(target.get("skill", ""))
        else:
            continue
        if skill.strip():
            keys.add(normalize_skill_key(skill))
    return keys


def _extract_jd_skill_index(
    job_keywords: dict[str, Any],
    job_description: str | None = None,
) -> dict[str, str]:
    """Build a normalized index of explicit JD skills."""
    index: dict[str, str] = {}
    for field in ("required_skills", "preferred_skills"):
        values = job_keywords.get(field, [])
        if not isinstance(values, list):
            continue
        for value in values:
            if not isinstance(value, str):
                continue
            skill = value.strip()
            if skill and (
                job_description is None or keyword_in_text(skill, job_description)
            ):
                index.setdefault(normalize_skill_key(skill), skill)
    return index


def _skill_present_in_resume_text(skill: str, resume_data: dict[str, Any]) -> bool:
    """Return True when a skill phrase already appears in the resume text."""
    text = json.dumps(resume_data, ensure_ascii=False)
    return keyword_in_text(skill, text)


def jd_skills_missing_from_resume(
    job_keywords: dict[str, Any],
    job_description: str,
    resume_data: dict[str, Any],
) -> list[str]:
    """Required and preferred job skills that the resume names nowhere.

    These are the skills ``verify_skill_target_plan`` accepts as ``jd_added``:
    the user may add them to the skills list, but no summary or bullet may
    claim them.
    """
    resume_text = json.dumps(resume_data, ensure_ascii=False)
    return [
        skill
        for skill in _extract_jd_skill_index(job_keywords, job_description).values()
        if not keyword_in_text(skill, resume_text)
    ]


def _newly_named(skills: Sequence[str], before: Any, after: Any) -> bool:
    """Whether ``after`` names one of ``skills`` that ``before`` does not."""
    if not isinstance(after, str):
        return False
    earlier = before if isinstance(before, str) else ""
    return any(
        keyword_in_text(skill, after) and not keyword_in_text(skill, earlier)
        for skill in skills
    )


def restore_unsupported_skill_claims(
    trusted: dict[str, Any],
    written: dict[str, Any],
    unsupported_skills: Sequence[str],
) -> dict[str, Any]:
    """``written`` without the claims a later writing step added.

    ``apply_diffs`` keeps ``unsupported_skills`` out of the summary and the
    bullets; ``trusted`` is the text it left. The keyword pass and the writing
    loop write after it, so a summary, an education description or a bullet of
    ``written`` that names such a skill where ``trusted`` did not goes back to
    the trusted text, with its row style. An entry whose rows no longer line up
    goes back whole. Entries are paired as ``finalize_ai_resume`` pairs them, by
    identity, since a later step may reorder or drop one. The skills list is
    not touched.
    """
    if not unsupported_skills:
        return written
    result = copy.deepcopy(written)

    if _newly_named(unsupported_skills, trusted.get("summary"), result.get("summary")):
        logger.info("Summary restored (names a skill the resume lacks)")
        result["summary"] = trusted.get("summary")

    for key, section in _custom_sections(result).items():
        source_text = _custom_sections(trusted).get(key, {}).get("text")
        if _newly_named(unsupported_skills, source_text, section.get("text")):
            logger.info("Custom text restored (names a skill the resume lacks)")
            section["text"] = source_text

    trusted_lists = _entry_lists(trusted)
    for label, (section, entries) in _entry_lists(result).items():
        sources = trusted_lists.get(label, (section, []))[1]
        paired = pair_with_source(sources, entries, section)
        for index, (entry, source) in enumerate(zip(entries, paired)):
            if not isinstance(entry, dict) or source is None:
                continue
            rows, source_rows = entry.get("description"), source.get("description")
            if not isinstance(rows, list) or not isinstance(source_rows, list):
                # Education's description is one string.
                if _newly_named(unsupported_skills, source_rows, rows):
                    entry["description"] = source_rows
                continue
            if len(rows) == len(source_rows):
                claims = [
                    row
                    for row, (after, before) in enumerate(zip(rows, source_rows))
                    if _newly_named(unsupported_skills, before, after)
                ]
                styles = entry.get("descriptionStyles")
                source_styles = source.get("descriptionStyles")
                for row in claims:
                    rows[row] = source_rows[row]
                    if (
                        isinstance(styles, list)
                        and isinstance(source_styles, list)
                        and row < len(styles)
                        and row < len(source_styles)
                    ):
                        styles[row] = source_styles[row]
            else:
                source_text = "\n".join(r for r in source_rows if isinstance(r, str))
                claims = [
                    row
                    for row, after in enumerate(rows)
                    if _newly_named(unsupported_skills, source_text, after)
                ]
                if claims:
                    entry["description"] = copy.deepcopy(source_rows)
                    if "descriptionStyles" in source:
                        entry["descriptionStyles"] = copy.deepcopy(
                            source["descriptionStyles"]
                        )
                    else:
                        entry.pop("descriptionStyles", None)
            if claims:
                logger.info(
                    "Rows restored (name a skill the resume lacks): %s[%d]",
                    label,
                    index,
                )
    return result


def _custom_sections(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    sections = data.get("customSections")
    if not isinstance(sections, dict):
        return {}
    return {key: value for key, value in sections.items() if isinstance(value, dict)}


def _entry_lists(data: dict[str, Any]) -> dict[str, tuple[str, list[Any]]]:
    """Every list of entries that carry a description, under a stable label.

    The value is the section name entries are paired by, and the entries: the
    three built-in sections, and the items of each custom section.
    """
    lists: dict[str, tuple[str, Any]] = {
        section: (section, data.get(section))
        for section in ("workExperience", "personalProjects", "education")
    }
    for key, section in _custom_sections(data).items():
        lists[f"customSections.{key}"] = ("customItems", section.get("items"))
    return {
        label: (section, entries)
        for label, (section, entries) in lists.items()
        if isinstance(entries, list)
    }


def skills_claimed_in_text(data: dict[str, Any], skills: Sequence[str]) -> list[str]:
    """The ``skills`` that the summary, a description or custom text of ``data`` names."""
    texts: list[Any] = [data.get("summary")]
    texts.extend(section.get("text") for section in _custom_sections(data).values())
    for _, entries in _entry_lists(data).values():
        for entry in entries:
            rows = entry.get("description") if isinstance(entry, dict) else None
            texts.extend(rows if isinstance(rows, list) else [rows])
    text = "\n".join(item for item in texts if isinstance(item, str))
    return [skill for skill in skills if keyword_in_text(skill, text)]


# A sentence ends at ASCII punctuation followed by a space ("Node.js" stays
# whole), at CJK punctuation, or at a line break.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|(?<=[。！？])|\n+")


def _without_claims(text: Any, skills: Sequence[str]) -> Any:
    """``text`` without the sentences that name one of ``skills``."""
    if not isinstance(text, str) or not any(keyword_in_text(s, text) for s in skills):
        return text
    kept = " ".join(
        sentence
        for sentence in _SENTENCE_END.split(text)
        if sentence and not any(keyword_in_text(s, sentence) for s in skills)
    )
    # A name the split cut in two ("Vue. js") is whole again after the join.
    return "" if any(keyword_in_text(s, kept) for s in skills) else kept


def remove_skill_claims(data: dict[str, Any], skills: Sequence[str]) -> dict[str, Any]:
    """``data`` without the text that names one of ``skills``.

    For text with no trusted version to go back to: a bullet that names one is
    left out, with its style, and running text loses the sentences that do
    (cut at sentence punctuation; all of it goes if a name still shows after).
    The skills list is not touched, nor a custom section's list of strings,
    which is a list of the same kind.
    """
    result = copy.deepcopy(data)
    if isinstance(result.get("summary"), str):
        result["summary"] = _without_claims(result["summary"], skills)
    for section in _custom_sections(result).values():
        if isinstance(section.get("text"), str):
            section["text"] = _without_claims(section["text"], skills)
    for _, entries in _entry_lists(result).values():
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            rows = entry.get("description")
            if isinstance(rows, str):
                entry["description"] = _without_claims(rows, skills)
            if not isinstance(rows, list):
                continue
            keep = [
                index
                for index, row in enumerate(rows)
                if not isinstance(row, str)
                or not any(keyword_in_text(s, row) for s in skills)
            ]
            styles = entry.get("descriptionStyles")
            if isinstance(styles, list) and len(styles) == len(rows):
                entry["descriptionStyles"] = [styles[index] for index in keep]
            entry["description"] = [rows[index] for index in keep]
    return result


def verify_skill_target_plan(
    raw_plan: dict[str, Any],
    original_resume_data: dict[str, Any],
    job_keywords: dict[str, Any],
    job_description: str | None = None,
) -> dict[str, list[dict[str, str]] | str]:
    """Filter and classify LLM-proposed skill targets before diff generation.

    Existing resume skills are accepted as low-risk targets. Required and
    preferred JD skills are accepted as explicit JD-added targets for user
    review. Other skills are accepted only when they already appear in the
    resume text.
    """
    original_skills = _extract_skill_index(
        original_resume_data.get("additional", {}).get("technicalSkills", [])
    )
    jd_skills = _extract_jd_skill_index(job_keywords, job_description)
    raw_targets = raw_plan.get("target_skills", [])
    accepted: list[dict[str, str]] = []
    rejected: list[dict[str, str]] = []
    seen: set[str] = set()

    if not isinstance(raw_targets, list):
        raw_targets = []

    for target in raw_targets:
        if isinstance(target, str):
            skill = target.strip()
            reason = ""
        elif isinstance(target, dict):
            skill = str(target.get("skill", "")).strip()
            reason = str(target.get("reason", "")).strip()
        else:
            continue

        skill_key = normalize_skill_key(skill)
        if not skill or skill_key in seen:
            continue
        seen.add(skill_key)

        if skill_key in original_skills:
            accepted.append(
                {
                    "skill": original_skills[skill_key],
                    "source": "existing",
                    "reason": reason or "Already present in resume skills",
                }
            )
        elif skill_key in jd_skills:
            # JD-required/preferred skills are accepted as targets so the résumé
            # can be tailored to actually pass ATS/recruiter screening — adding
            # relevant JD skills is the product's purpose. (Truly unsupported
            # skills — neither in the JD nor the résumé — are still rejected
            # below.) The user reviews additions in the diff preview before save.
            accepted.append(
                {
                    "skill": jd_skills[skill_key],
                    "source": "jd_added",
                    "reason": reason or "Required or preferred by the job description",
                }
            )
        elif _skill_present_in_resume_text(skill, original_resume_data):
            accepted.append(
                {
                    "skill": skill,
                    "source": "supported_by_resume",
                    "reason": reason or "Appears in the existing resume content",
                }
            )
        else:
            rejected.append(
                {
                    "skill": skill,
                    "source": "unsupported",
                    "reason": reason or "Not found in resume or job keywords",
                }
            )

    return {
        "accepted": accepted,
        "rejected": rejected,
        "strategy_notes": str(raw_plan.get("strategy_notes", "")),
    }


async def generate_skill_target_plan(
    original_resume_data: dict[str, Any],
    job_description: str,
    job_keywords: dict[str, Any],
    language: str = "en",
) -> dict[str, Any]:
    """Ask the LLM for a compact skill target plan before editing diffs."""
    output_language = get_language_name(language)
    existing_skills = original_resume_data.get("additional", {}).get(
        "technicalSkills", []
    )
    sanitized_jd = _sanitize_user_input(job_description)
    prompt = SKILL_TARGET_PLAN_PROMPT.format(
        output_language=output_language,
        existing_skills=json.dumps(existing_skills, ensure_ascii=False),
        job_keywords=_prepare_keywords_for_prompt(job_keywords),
        job_description=sanitized_jd,
        original_resume=json.dumps(original_resume_data, ensure_ascii=False),
    )

    result = await complete_json(
        prompt=prompt,
        system_prompt=(
            "You are a resume skill planning agent. Output only valid JSON with "
            "target_skills and strategy_notes."
        ),
        max_tokens=2048,
        schema_type="diff",
        response_validator=_validate_skill_plan_result,
        operation="skill_target_plan",
    )
    return _validate_skill_plan_result(result)


# The diff prompt's two groups of skill targets. A JD skill the resume does not
# show is offered for the skills list only: under one "verified" heading the model
# also wrote such skills into bullets (e2e sweeps of 2026-12-04).
_SHOWN_TARGETS_HEADING = (
    "Shown by the resume (you may use these words in the summary and bullets, "
    "where the text already demonstrates them):"
)
_JD_ONLY_TARGETS_HEADING = (
    "NOT shown by the resume (the only allowed use is add_skill on "
    "additional.technicalSkills; never in the summary or any description):"
)


def _prepare_skill_targets_for_prompt(
    skill_targets: list[dict[str, Any]] | None,
) -> str:
    """Format the planned skill targets for the diff prompt, in two groups."""
    shown: list[str] = []
    jd_only: list[str] = []
    for target in skill_targets or []:
        skill = str(target.get("skill", "")).strip()
        if not skill:
            continue
        source = str(target.get("source", "unknown")).strip() or "unknown"
        reason = str(target.get("reason", "")).strip()
        suffix = f": {reason}" if reason else ""
        # Only the two sources that verify_skill_target_plan found in the resume
        # count as shown; anything else is treated as the stricter group.
        group = shown if source in ("existing", "supported_by_resume") else jd_only
        group.append(f"- {skill} ({source}){suffix}")
    sections = [
        "\n".join([heading, *lines])
        for heading, lines in (
            (_SHOWN_TARGETS_HEADING, shown),
            (_JD_ONLY_TARGETS_HEADING, jd_only),
        )
        if lines
    ]
    return "\n\n".join(sections) if sections else "No skill targets."


async def improve_resume(
    original_resume: str,
    job_description: str,
    job_keywords: dict[str, Any],
    language: str = "en",
    prompt_id: str | None = None,
    original_resume_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Improve resume to better match job description.

    Args:
        original_resume: Original resume content (markdown)
        job_description: Target job description
        job_keywords: Extracted job keywords
        language: Output language code (en, es, zh, ja)
        prompt_id: Which tailor prompt to use
        original_resume_data: Structured resume JSON; used instead of
            markdown when available for higher-fidelity LLM input

    Returns:
        Improved resume data matching ResumeData schema

    LLM-006: Validates the structured result inside the content-retry budget.
    LLM-011: Sanitizes job description to prevent prompt injection.
    """
    keywords_str = _prepare_keywords_for_prompt(job_keywords)
    output_language = get_language_name(language)

    selected_prompt_id = prompt_id or DEFAULT_IMPROVE_PROMPT_ID
    prompt_template = IMPROVE_RESUME_PROMPTS.get(
        selected_prompt_id, IMPROVE_RESUME_PROMPTS[DEFAULT_IMPROVE_PROMPT_ID]
    )
    if selected_prompt_id not in CRITICAL_TRUTHFULNESS_RULES:
        logger.warning(
            "Missing truthfulness rules for prompt '%s'; using default rules.",
            selected_prompt_id,
        )
    truthfulness_rules = CRITICAL_TRUTHFULNESS_RULES.get(
        selected_prompt_id, CRITICAL_TRUTHFULNESS_RULES[DEFAULT_IMPROVE_PROMPT_ID]
    )

    # LLM-011: Sanitize job description to prevent prompt injection
    sanitized_jd = _sanitize_user_input(job_description)

    # Use structured JSON when available for higher-fidelity LLM input,
    # but fall back to raw markdown if the structured data has truncated
    # (year-only) dates — the markdown preserves months from the original PDF.
    if original_resume_data is not None:
        if _has_month_in_dates(original_resume_data):
            resume_input = json.dumps(original_resume_data)
        else:
            logger.info(
                "Structured resume data has year-only dates; using raw markdown "
                "to preserve month precision."
            )
            resume_input = original_resume
    else:
        resume_input = original_resume

    prompt = prompt_template.format(
        job_description=sanitized_jd,
        job_keywords=keywords_str,
        original_resume=resume_input,
        schema=IMPROVE_SCHEMA_EXAMPLE,
        output_language=output_language,
        critical_truthfulness_rules=truthfulness_rules,
    )

    result = await complete_json(
        prompt=prompt,
        system_prompt="You are an expert resume editor. Output only valid JSON.",
        max_tokens=8192,
        response_validator=_validate_resume_result,
        operation="improve_resume",
    )
    return _validate_resume_result(result)


def _format_entry_label(parts: list[str], fallback: str) -> str:
    label = " | ".join([part for part in parts if part])
    return label if label else fallback


def _format_experience_entry(entry: dict[str, Any], index: int) -> str:
    return _format_entry_label(
        [
            entry.get("title", ""),
            entry.get("company", ""),
            entry.get("years", ""),
        ],
        f"Work experience #{index + 1}",
    )


def _format_education_entry(entry: dict[str, Any], index: int) -> str:
    return _format_entry_label(
        [
            entry.get("degree", ""),
            entry.get("institution", ""),
            entry.get("years", ""),
        ],
        f"Education #{index + 1}",
    )


def _format_project_entry(entry: dict[str, Any], index: int) -> str:
    return _format_entry_label(
        [
            entry.get("name", ""),
            entry.get("role", ""),
            entry.get("years", ""),
        ],
        f"Project #{index + 1}",
    )


def _normalize_entry(
    entry: dict[str, Any],
    ignore_keys: set[str] | None,
) -> dict[str, Any]:
    """Return an entry dict with ignored keys removed for diff comparisons.

    Ignored keys are excluded so entry-level change detection can skip fields
    that are diffed separately (e.g., description lists).
    """
    if ignore_keys is None:
        return entry
    return {key: value for key, value in entry.items() if key not in ignore_keys}


def _entries_as_saved(items: list[Any], model: type[BaseModel]) -> list[Any]:
    """Each entry as the schema saves it, with its defaults filled in, so a field a
    stored resume never wrote (``condensed``, ``descriptionStyles``) is no change."""
    saved: list[Any] = []
    for item in items:
        try:
            saved.append(model.model_validate(item).model_dump())
        except ValidationError:
            saved.append(item)
    return saved


def _append_entry_changes(
    changes: list[ResumeFieldDiff],
    field_key: str,
    field_type: DiffFieldType,
    original_items: list[dict[str, Any]],
    improved_items: list[dict[str, Any]],
    formatter: Callable[[dict[str, Any], int], str],
    model: type[BaseModel],
    ignore_keys: set[str] | None = None,
) -> None:
    original_items = _entries_as_saved(original_items, model)
    improved_items = _entries_as_saved(improved_items, model)
    min_len = min(len(original_items), len(improved_items))

    for idx in range(min_len):
        original_entry = original_items[idx]
        improved_entry = improved_items[idx]
        if _normalize_entry(original_entry, ignore_keys) != _normalize_entry(
            improved_entry, ignore_keys
        ):
            changes.append(
                ResumeFieldDiff(
                    field_path=f"{field_key}[{idx}]",
                    field_type=field_type,
                    change_type="modified",
                    original_value=formatter(original_entry, idx),
                    new_value=formatter(improved_entry, idx),
                    confidence="medium",
                )
            )

    for idx in range(min_len, len(improved_items)):
        changes.append(
            ResumeFieldDiff(
                field_path=f"{field_key}[{idx}]",
                field_type=field_type,
                change_type="added",
                new_value=formatter(improved_items[idx], idx),
                confidence="high",
            )
        )

    for idx in range(min_len, len(original_items)):
        changes.append(
            ResumeFieldDiff(
                field_path=f"{field_key}[{idx}]",
                field_type=field_type,
                change_type="removed",
                original_value=formatter(original_items[idx], idx),
                confidence="medium",
            )
        )


def _normalize_string_list(value: Any, field_name: str) -> list[str]:
    """Normalize string list values and log any non-string entries.

    Accepts lists of strings or objects containing name/label/value keys.
    """
    if not isinstance(value, list):
        return []
    normalized: list[str] = []
    invalid_count = 0
    for item in value:
        if isinstance(item, str):
            stripped = item.strip()
            if stripped:
                normalized.append(stripped)
            continue
        if isinstance(item, dict):
            candidate = item.get("name") or item.get("label") or item.get("value")
            if isinstance(candidate, str):
                stripped = candidate.strip()
                if stripped:
                    normalized.append(stripped)
                else:
                    invalid_count += 1
            else:
                invalid_count += 1
            continue
        if item is None:
            continue
        invalid_count += 1
    if invalid_count:
        logger.warning(
            "Skipped non-string entries in %s: %d", field_name, invalid_count
        )
    return normalized


def _build_string_index(value: Any, field_name: str) -> dict[str, str]:
    """Build a case-insensitive index for string list comparisons."""
    items = _normalize_string_list(value, field_name)
    index: dict[str, str] = {}
    for item in items:
        key = item.casefold()
        if key not in index:
            index[key] = item
    return index


def description_rows(entry: Any) -> list[str]:
    """An entry's description rows, stripped, as the diff compares them."""
    if not isinstance(entry, dict):
        return []
    description = entry.get("description", [])
    if isinstance(description, str):
        return Project.model_validate({"description": description}).description
    return _normalize_string_list(description, "workExperience.description")


ListChange = tuple[
    Literal["added", "removed", "modified"] | None, str | None, str | None
]


def walk_list_changes(
    original_items: list[str], improved_items: list[str]
) -> Iterator[ListChange]:
    """Walk two row lists the way the diff aligns them, one row at a time.

    Yields ``(change_type, original, new)``: ``change_type`` is None for an
    unchanged row. Rows come in reading order, so keeping a row's ``new`` text
    (or, to undo its change, its ``original``) rebuilds the list.
    """
    matcher = SequenceMatcher(a=original_items, b=improved_items, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for item in improved_items[j1:j2]:
                yield None, item, item
        elif tag == "delete":
            for item in original_items[i1:i2]:
                yield "removed", item, None
        elif tag == "insert":
            for item in improved_items[j1:j2]:
                yield "added", None, item
        else:
            original_segment = original_items[i1:i2]
            improved_segment = improved_items[j1:j2]
            for offset in range(max(len(original_segment), len(improved_segment))):
                original_value = (
                    original_segment[offset] if offset < len(original_segment) else None
                )
                new_value = (
                    improved_segment[offset] if offset < len(improved_segment) else None
                )
                if original_value is not None and new_value is not None:
                    yield "modified", original_value, new_value
                elif new_value is not None:
                    yield "added", None, new_value
                else:
                    yield "removed", original_value, None


def indexed_list_changes(
    original_items: list[str], improved_items: list[str]
) -> Iterator[tuple[ListChange, int]]:
    """Distinguish identical edits in the same alignment for preview and Undo."""
    seen: Counter[ListChange] = Counter()
    for change in walk_list_changes(original_items, improved_items):
        yield change, seen[change]
        seen[change] += 1


def _append_list_changes(
    changes: list[ResumeFieldDiff],
    field_path: str,
    field_type: DiffFieldType,
    original_items: list[str],
    improved_items: list[str],
    confidences: DiffConfidence,
) -> None:
    for (change_type, original_value, new_value), occurrence in indexed_list_changes(
        original_items, improved_items
    ):
        if change_type is None:
            continue
        changes.append(
            ResumeFieldDiff(
                field_path=field_path,
                field_type=field_type,
                change_type=change_type,
                original_value=original_value,
                new_value=new_value,
                occurrence=occurrence,
                confidence=getattr(confidences, change_type),
            )
        )


def calculate_resume_diff(
    original: dict[str, Any],
    improved: dict[str, Any],
) -> tuple[ResumeDiffSummary, list[ResumeFieldDiff]]:
    """Compute the diff between original and improved resumes.

    Args:
        original: Original resume data dict
        improved: Improved resume data dict

    Returns:
        (diff summary, detailed change list)
    """
    changes: list[ResumeFieldDiff] = []

    # 1. Compare summary
    original_summary = (original.get("summary") or "").strip()
    improved_summary = (improved.get("summary") or "").strip()
    if original_summary != improved_summary:
        if original_summary and not improved_summary:
            change_type = "removed"
        elif improved_summary and not original_summary:
            change_type = "added"
        else:
            change_type = "modified"
        changes.append(
            ResumeFieldDiff(
                field_path="summary",
                field_type="summary",
                change_type=change_type,
                original_value=original_summary or None,
                new_value=improved_summary or None,
                confidence="medium",
            )
        )

    # 2. Compare skills (order changes are intentionally ignored). A row break
    # ("---") lays the skills out; it is not a skill.
    orig_skills = _build_string_index(
        original.get("additional", {}).get("technicalSkills", []),
        "additional.technicalSkills",
    )
    new_skills = _build_string_index(
        improved.get("additional", {}).get("technicalSkills", []),
        "additional.technicalSkills",
    )
    orig_skills.pop(SKILL_ROW_BREAK, None)
    new_skills.pop(SKILL_ROW_BREAK, None)
    orig_skill_keys = set(orig_skills)
    new_skill_keys = set(new_skills)
    for skill_key in new_skill_keys - orig_skill_keys:
        changes.append(
            ResumeFieldDiff(
                field_path="additional.technicalSkills",
                field_type="skill",
                change_type="added",
                new_value=new_skills[skill_key],
                confidence="high",  # Newly added skills are high risk
            )
        )

    for skill_key in orig_skill_keys - new_skill_keys:
        changes.append(
            ResumeFieldDiff(
                field_path="additional.technicalSkills",
                field_type="skill",
                change_type="removed",
                original_value=orig_skills[skill_key],
                confidence="medium",
            )
        )

    # 3. Compare the bullet rows of jobs and projects, one change per row
    confidences = DiffConfidence(added="medium", removed="low", modified="medium")
    bullet_sections: tuple[tuple[str, DiffFieldType], ...] = (
        ("workExperience", "description"),
        ("personalProjects", "project"),
    )
    for section, field_type in bullet_sections:
        original_entries = original.get(section, [])
        improved_entries = improved.get(section, [])
        for idx in range(max(len(original_entries), len(improved_entries))):
            original_entry = (
                original_entries[idx] if idx < len(original_entries) else None
            )
            improved_entry = (
                improved_entries[idx] if idx < len(improved_entries) else None
            )
            if not original_entry and not improved_entry:
                continue
            _append_list_changes(
                changes,
                field_path=f"{section}[{idx}].description",
                field_type=field_type,
                original_items=description_rows(original_entry),
                improved_items=description_rows(improved_entry),
                confidences=confidences,
            )

    # 4. Compare certifications (order changes are intentionally ignored)
    orig_certs = _build_string_index(
        original.get("additional", {}).get("certificationsTraining", []),
        "additional.certificationsTraining",
    )
    new_certs = _build_string_index(
        improved.get("additional", {}).get("certificationsTraining", []),
        "additional.certificationsTraining",
    )
    orig_cert_keys = set(orig_certs)
    new_cert_keys = set(new_certs)
    for cert_key in new_cert_keys - orig_cert_keys:
        changes.append(
            ResumeFieldDiff(
                field_path="additional.certificationsTraining",
                field_type="certification",
                change_type="added",
                new_value=new_certs[cert_key],
                confidence="high",
            )
        )

    for cert_key in orig_cert_keys - new_cert_keys:
        changes.append(
            ResumeFieldDiff(
                field_path="additional.certificationsTraining",
                field_type="certification",
                change_type="removed",
                original_value=orig_certs[cert_key],
                confidence="medium",
            )
        )

    # 4b. Compare education descriptions (a single string per entry, not a list)
    original_education = original.get("education", [])
    improved_education = improved.get("education", [])
    for idx in range(max(len(original_education), len(improved_education))):
        orig_entry = original_education[idx] if idx < len(original_education) else None
        impr_entry = improved_education[idx] if idx < len(improved_education) else None
        orig_desc = (
            str(orig_entry.get("description") or "").strip()
            if isinstance(orig_entry, dict)
            else ""
        )
        impr_desc = (
            str(impr_entry.get("description") or "").strip()
            if isinstance(impr_entry, dict)
            else ""
        )
        if orig_desc == impr_desc:
            continue
        if orig_desc and not impr_desc:
            change_type = "removed"
        elif impr_desc and not orig_desc:
            change_type = "added"
        else:
            change_type = "modified"
        changes.append(
            ResumeFieldDiff(
                field_path=f"education[{idx}].description",
                field_type="education",
                change_type=change_type,
                original_value=orig_desc or None,
                new_value=impr_desc or None,
                confidence="medium",
            )
        )

    # 4c. Compare languages (order changes are intentionally ignored)
    orig_langs = _build_string_index(
        original.get("additional", {}).get("languages", []),
        "additional.languages",
    )
    new_langs = _build_string_index(
        improved.get("additional", {}).get("languages", []),
        "additional.languages",
    )
    for lang_key in set(new_langs) - set(orig_langs):
        changes.append(
            ResumeFieldDiff(
                field_path="additional.languages",
                field_type="language",
                change_type="added",
                new_value=new_langs[lang_key],
                confidence="high",
            )
        )
    for lang_key in set(orig_langs) - set(new_langs):
        changes.append(
            ResumeFieldDiff(
                field_path="additional.languages",
                field_type="language",
                change_type="removed",
                original_value=orig_langs[lang_key],
                confidence="medium",
            )
        )

    # 4d. Compare awards (order changes are intentionally ignored)
    orig_awards = _build_string_index(
        original.get("additional", {}).get("awards", []),
        "additional.awards",
    )
    new_awards = _build_string_index(
        improved.get("additional", {}).get("awards", []),
        "additional.awards",
    )
    for award_key in set(new_awards) - set(orig_awards):
        changes.append(
            ResumeFieldDiff(
                field_path="additional.awards",
                field_type="award",
                change_type="added",
                new_value=new_awards[award_key],
                confidence="high",
            )
        )
    for award_key in set(orig_awards) - set(new_awards):
        changes.append(
            ResumeFieldDiff(
                field_path="additional.awards",
                field_type="award",
                change_type="removed",
                original_value=orig_awards[award_key],
                confidence="medium",
            )
        )

    # 5. Compare added/removed/modified entries
    # Descriptions (and their row styles) are diffed separately; ignore them when
    # detecting entry-level changes.
    _append_entry_changes(
        changes,
        "workExperience",
        "experience",
        original.get("workExperience", []),
        improved.get("workExperience", []),
        _format_experience_entry,
        Experience,
        {"description", "descriptionStyles"},
    )
    _append_entry_changes(
        changes,
        "education",
        "education",
        original.get("education", []),
        improved.get("education", []),
        _format_education_entry,
        Education,
        {
            "description"
        },  # diffed separately in step 4b — avoid duplicate entry-level diffs
    )
    _append_entry_changes(
        changes,
        "personalProjects",
        "project",
        original.get("personalProjects", []),
        improved.get("personalProjects", []),
        _format_project_entry,
        Project,
        {"description", "descriptionStyles"},
    )

    # 6. Build summary
    summary = ResumeDiffSummary(
        total_changes=len(changes),
        skills_added=len(
            [c for c in changes if c.field_type == "skill" and c.change_type == "added"]
        ),
        skills_removed=len(
            [
                c
                for c in changes
                if c.field_type == "skill" and c.change_type == "removed"
            ]
        ),
        descriptions_modified=len(
            [
                c
                for c in changes
                if c.field_type == "description" and c.change_type == "modified"
            ]
        ),
        certifications_added=len(
            [
                c
                for c in changes
                if c.field_type == "certification" and c.change_type == "added"
            ]
        ),
        high_risk_changes=len([c for c in changes if c.confidence == "high"]),
    )

    return summary, changes


def generate_improvements(job_keywords: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate improvement suggestions based on job keywords.

    Args:
        job_keywords: Extracted job keywords

    Returns:
        List of improvement suggestions
    """
    improvements = []

    # Generate suggestions based on required skills
    required_skills = job_keywords.get("required_skills", [])
    for skill in required_skills[:3]:  # Top 3 required skills
        improvements.append(
            {
                "suggestion": f"Emphasized '{skill}' to match job requirements",
                "lineNumber": None,
            }
        )

    # Generate suggestions based on key responsibilities
    responsibilities = job_keywords.get("key_responsibilities", [])
    for resp in responsibilities[:2]:  # Top 2 responsibilities
        improvements.append(
            {
                "suggestion": f"Aligned experience with: {resp}",
                "lineNumber": None,
            }
        )

    # Default improvement if none generated
    if not improvements:
        improvements.append(
            {
                "suggestion": "Resume content optimized for better keyword alignment with job description",
                "lineNumber": None,
            }
        )

    return improvements
