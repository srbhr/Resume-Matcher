"""Undo chosen changes of a tailored preview: the review dialog's Undo keys.

The dialog lists the diff of a preview against its baseline (the master, or the
condensed source the preview was made from). The user undoes some of those
changes and saves the rest. Each undone change is matched by its content against
that diff, never by its place in the list, and goes back to the baseline's text.
"""

import copy
import logging
import re
from collections import Counter, defaultdict
from collections.abc import Sequence
from typing import Any

from app.schemas.models import SKILL_ROW_BREAK, ResumeData, ResumeFieldDiff
from app.services.improver import (
    calculate_resume_diff,
    description_rows,
    walk_list_changes,
)
from app.services.resume_preservation import finalize_ai_resume, same_entry

logger = logging.getLogger(__name__)

ChangeKey = tuple[str, str, str, str | None, str | None]

_ENTRY_PATH = re.compile(
    r"^(workExperience|education|personalProjects)\[(\d+)\](\.description)?$"
)


class ChangeUndoError(ValueError):
    """The chosen changes can't be undone as asked."""


def _key(change: ResumeFieldDiff) -> ChangeKey:
    return (
        change.field_path,
        change.field_type,
        change.change_type,
        change.original_value,
        change.new_value,
    )


def keep_changes(
    baseline: dict[str, Any],
    improved: dict[str, Any],
    undone: Sequence[ResumeFieldDiff],
) -> dict[str, Any]:
    """Return the preview with the ``undone`` changes put back, finalized for saving.

    Raises ChangeUndoError when a change is not in the preview's diff, when only
    part of a moved bullet is undone, when the change's entry is not the
    baseline's entry at that place, when the review can't undo that kind of change
    on its own, or when the finalized result doesn't show exactly the kept changes.
    """
    shown = Counter(
        _key(change) for change in calculate_resume_diff(baseline, improved)[1]
    )
    wanted = Counter(_key(change) for change in undone)
    if wanted - shown:
        raise ChangeUndoError(f"changes not in this preview: {list(wanted - shown)}")
    _check_moves_are_whole(shown, wanted)

    result = copy.deepcopy(improved)
    by_path: dict[str, Counter[ChangeKey]] = defaultdict(Counter)
    for key, count in wanted.items():
        by_path[key[0]][key] = count
    for path, changes in by_path.items():
        _undo_path(baseline, result, path, changes)

    final = ResumeData.model_validate(
        finalize_ai_resume(baseline, result, allow_appended_rows=True)
    ).model_dump()
    after = Counter(
        _key(change) for change in calculate_resume_diff(baseline, final)[1]
    )
    if after != shown - wanted:
        raise ChangeUndoError(
            f"result shows {list((after - (shown - wanted)).elements())} "
            f"and lacks {list(((shown - wanted) - after).elements())}"
        )
    return final


def _check_moves_are_whole(
    shown: Counter[ChangeKey], wanted: Counter[ChangeKey]
) -> None:
    """A bullet list that both gains and loses rows reordered them: the added and
    removed rows of that list are one change. Undoing only the removal would print
    a moved bullet twice; undoing only the addition would drop it."""
    moves: dict[str, Counter[ChangeKey]] = defaultdict(Counter)
    for key, count in shown.items():
        if key[0].endswith(".description") and key[2] in {"added", "removed"}:
            moves[key[0]][key] = count
    for path, rows in moves.items():
        if {key[2] for key in rows} != {"added", "removed"}:
            continue
        chosen = Counter({key: wanted[key] for key in rows if wanted[key]})
        if chosen and chosen != rows:
            raise ChangeUndoError(f"only part of the reordered rows of {path}")


def _undo_path(
    baseline: dict[str, Any],
    result: dict[str, Any],
    path: str,
    changes: Counter[ChangeKey],
) -> None:
    if path == "summary":
        result["summary"] = copy.deepcopy(baseline.get("summary"))
    elif path == "additional.technicalSkills" and {key[2] for key in changes} == {
        "added"
    }:
        _remove_added_skills(baseline, result, changes)
    else:
        _undo_entry(baseline, result, path, changes)


def _undo_entry(
    baseline: dict[str, Any],
    result: dict[str, Any],
    path: str,
    changes: Counter[ChangeKey],
) -> None:
    match = _ENTRY_PATH.match(path)
    if match is None:
        raise ChangeUndoError(f"can't undo a change to {path} on its own")
    section, index, is_description = match[1], int(match[2]), bool(match[3])
    baseline_entries = baseline.get(section) or []
    result_entries = result.get(section) or []
    if index >= len(baseline_entries) or index >= len(result_entries):
        raise ChangeUndoError(f"{path} is not in both resumes")
    baseline_entry, entry = baseline_entries[index], result_entries[index]
    if not same_entry(section, baseline_entry, entry):
        raise ChangeUndoError(f"{path} is another entry than the baseline's")

    if not is_description:
        raise ChangeUndoError(f"can't undo a change to {path} on its own")
    if section == "education":
        entry["description"] = copy.deepcopy(baseline_entry.get("description"))
    else:
        entry["description"] = _undo_rows(baseline_entry, entry, changes)


def _undo_rows(
    baseline_entry: dict[str, Any],
    entry: dict[str, Any],
    changes: Counter[ChangeKey],
) -> list[str]:
    """Rebuild the rows in the diff's own alignment: an undone row gives back the
    baseline's text (or nothing, for an added row), every other row stays.
    finalize_ai_resume then sets each row's style from the baseline row it pairs."""
    # Every change here shares the path and field type; match on the rest.
    remaining = Counter(key[2:] for key in changes.elements())
    rows: list[str] = []
    for change_type, original, new in walk_list_changes(
        description_rows(baseline_entry), description_rows(entry)
    ):
        row = new
        if change_type is not None:
            key = (change_type, original, new)
            if remaining[key] > 0:
                remaining[key] -= 1
                row = original
        if row is not None:
            rows.append(row)
    return rows


def _remove_added_skills(
    baseline: dict[str, Any], result: dict[str, Any], changes: Counter[ChangeKey]
) -> None:
    undone = {key[4].casefold() for key in changes if key[4]}
    skills = [
        skill
        for skill in result.get("additional", {}).get("technicalSkills", [])
        if not (isinstance(skill, str) and skill.strip().casefold() in undone)
    ]
    # finalize_ai_resume opens a row for new skills when the list ended on a bare
    # label; with every new skill undone, that break has nothing left to start.
    baseline_skills = baseline.get("additional", {}).get("technicalSkills", [])
    while (
        skills
        and skills[-1].strip() == SKILL_ROW_BREAK
        and len(skills) > len(baseline_skills)
    ):
        skills.pop()
    result.setdefault("additional", {})["technicalSkills"] = skills
