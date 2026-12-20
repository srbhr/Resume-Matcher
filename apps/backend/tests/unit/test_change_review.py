"""Undoing chosen changes of a tailored preview (the review dialog's Undo keys).

Each case builds a finalized preview the way the preview flow does, takes the
diff the dialog shows, and undoes some of it. The diff of the result against the
baseline must then be exactly the changes that were kept.
"""

import copy
from collections import Counter
from typing import Any

import pytest

from app.schemas.models import ResumeData, ResumeFieldDiff
from app.services import change_review
from app.services.change_review import ChangeUndoError, keep_changes
from app.services.improver import calculate_resume_diff
from app.services.resume_preservation import finalize_ai_resume

ACME = {"id": 1, "title": "Engineer", "company": "Acme", "years": "2020 - Present"}
GLOBEX = {"id": 2, "title": "Developer", "company": "Globex", "years": "2018 - 2020"}


def _resume(**fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "personalInfo": {"name": "Ada Lovelace"},
        "summary": "Backend engineer who builds payment APIs.",
        "workExperience": [
            {
                **ACME,
                "description": [
                    "Built the payments API",
                    "Ran the on-call rotation",
                    "Mentored new engineers",
                ],
            },
            {**GLOBEX, "description": ["Wrote the billing service"]},
        ],
        "education": [
            {
                "id": 1,
                "institution": "State University",
                "degree": "BSc Computer Science",
                "years": "2014 - 2018",
                "description": "Thesis on compilers.",
            }
        ],
        "personalProjects": [
            {
                "id": 1,
                "name": "Ledger",
                "role": "Author",
                "years": "2022",
                "description": ["A double-entry ledger in Rust"],
            }
        ],
        "additional": {"technicalSkills": ["Python", "Cloud:"]},
    }
    base.update(fields)
    return ResumeData.model_validate(base).model_dump()


BASELINE = _resume()


def _preview(edit: Any) -> dict[str, Any]:
    """A finalized preview: the baseline after ``edit``, as the preview flow saves it."""
    candidate = copy.deepcopy(BASELINE)
    edit(candidate)
    return ResumeData.model_validate(
        finalize_ai_resume(BASELINE, candidate, allow_appended_rows=True)
    ).model_dump()


def _rewrite_everything(data: dict[str, Any]) -> None:
    data["summary"] = "Backend engineer who builds payment APIs in Python."
    rows = data["workExperience"][0]["description"]
    rows[0] = "Built the payments API in Python"
    rows[2] = "Mentored new engineers on Python"
    rows.append("Wrote the deploy runbook")
    data["education"][0]["description"] = "Thesis on compilers for Python."
    data["personalProjects"][0]["description"] = [
        "A double-entry ledger in Rust and Python"
    ]
    data["additional"]["technicalSkills"].append("Go")


def _changes(improved: dict[str, Any]) -> list[ResumeFieldDiff]:
    return calculate_resume_diff(BASELINE, improved)[1]


def _keys(changes: list[ResumeFieldDiff]) -> Counter[tuple[Any, ...]]:
    return Counter(
        (c.field_path, c.field_type, c.change_type, c.original_value, c.new_value)
        for c in changes
    )


def _find(changes: list[ResumeFieldDiff], **match: Any) -> ResumeFieldDiff:
    (change,) = [
        c for c in changes if all(getattr(c, k) == v for k, v in match.items())
    ]
    return change


def test_undoing_nothing_keeps_the_preview() -> None:
    improved = _preview(_rewrite_everything)

    assert keep_changes(BASELINE, improved, []) == improved


def test_undoing_every_change_leaves_no_change() -> None:
    improved = _preview(_rewrite_everything)
    changes = _changes(improved)
    assert {c.field_type for c in changes} == {
        "summary",
        "description",
        "education",
        "project",
        "skill",
    }

    result = keep_changes(BASELINE, improved, changes)

    assert _changes(result) == []
    assert result["additional"]["technicalSkills"] == ["Python", "Cloud:"]


def test_undoing_some_changes_keeps_exactly_the_others() -> None:
    improved = _preview(_rewrite_everything)
    changes = _changes(improved)
    undone = [
        _find(changes, field_type="summary"),
        _find(changes, field_type="skill", new_value="Go"),
        _find(changes, field_type="education"),
    ]

    result = keep_changes(BASELINE, improved, undone)

    assert _keys(_changes(result)) == _keys(changes) - _keys(undone)
    assert result["summary"] == BASELINE["summary"]
    assert result["workExperience"] == improved["workExperience"]
    # The row break went in with Go; with Go undone it has nothing to start.
    assert result["additional"]["technicalSkills"] == ["Python", "Cloud:"]


def test_two_undone_bullets_in_one_entry_go_back_to_their_own_rows() -> None:
    improved = _preview(_rewrite_everything)
    changes = _changes(improved)
    bullets = [c for c in changes if c.field_path == "workExperience[0].description"]
    undone = [
        _find(bullets, change_type="modified", original_value="Built the payments API"),
        _find(bullets, change_type="added"),
    ]

    result = keep_changes(BASELINE, improved, undone)

    assert result["workExperience"][0]["description"] == [
        "Built the payments API",
        "Ran the on-call rotation",
        "Mentored new engineers on Python",
    ]
    assert result["workExperience"][0]["descriptionStyles"] == ["bullet"] * 3


def _move_last_bullet_first(data: dict[str, Any]) -> None:
    rows = data["workExperience"][0]["description"]
    rows.insert(0, rows.pop())


def test_a_moved_bullet_is_undone_as_one_change() -> None:
    improved = _preview(_move_last_bullet_first)
    move = _changes(improved)
    assert sorted(c.change_type for c in move) == ["added", "removed"]

    result = keep_changes(BASELINE, improved, move)

    assert (
        result["workExperience"][0]["description"]
        == (BASELINE["workExperience"][0]["description"])
    )


@pytest.mark.parametrize("half", ["added", "removed"])
def test_half_of_a_moved_bullet_cannot_be_undone(half: str) -> None:
    # Undoing only the removal would print the bullet twice; only the addition,
    # would drop it.
    improved = _preview(_move_last_bullet_first)

    with pytest.raises(ChangeUndoError):
        keep_changes(BASELINE, improved, [_find(_changes(improved), change_type=half)])


def test_a_change_the_preview_does_not_have_is_refused() -> None:
    improved = _preview(_rewrite_everything)
    invented = ResumeFieldDiff(
        field_path="summary",
        field_type="summary",
        change_type="modified",
        original_value=BASELINE["summary"],
        new_value="Something the preview never said.",
    )

    with pytest.raises(ChangeUndoError):
        keep_changes(BASELINE, improved, [invented])


def test_the_same_change_twice_is_refused() -> None:
    improved = _preview(_rewrite_everything)
    summary = _find(_changes(improved), field_type="summary")

    with pytest.raises(ChangeUndoError):
        keep_changes(BASELINE, improved, [summary, summary])


def _swap_jobs_and_rewrite(data: dict[str, Any]) -> None:
    data["workExperience"].reverse()
    data["workExperience"][0]["description"][0] = "Wrote the billing service in Go"


def test_a_bullet_of_an_entry_that_moved_is_refused() -> None:
    # The diff pairs entries by position: with the jobs swapped, row 0 of
    # "workExperience[0]" is another job's row, so undoing it would write one
    # job's bullet into the other.
    improved = _preview(_swap_jobs_and_rewrite)
    assert improved["workExperience"][0]["id"] == GLOBEX["id"]
    bullet = next(
        c for c in _changes(improved) if c.field_path == "workExperience[0].description"
    )

    with pytest.raises(ChangeUndoError):
        keep_changes(BASELINE, improved, [bullet])


def test_an_entry_level_change_cannot_be_undone_alone() -> None:
    improved = _preview(_swap_jobs_and_rewrite)
    moved = _find(_changes(improved), field_path="workExperience[0]")

    with pytest.raises(ChangeUndoError):
        keep_changes(BASELINE, improved, [moved])


def test_a_result_that_does_not_show_the_kept_changes_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    improved = _preview(_rewrite_everything)
    summary = _find(_changes(improved), field_type="summary")

    def finalize_differently(
        source: dict[str, Any], candidate: dict[str, Any], **kwargs: Any
    ) -> dict[str, Any]:
        result = finalize_ai_resume(source, candidate, **kwargs)
        result["workExperience"][1]["description"] = ["Something else"]
        return result

    monkeypatch.setattr(change_review, "finalize_ai_resume", finalize_differently)

    with pytest.raises(ChangeUndoError):
        keep_changes(BASELINE, improved, [summary])


def test_the_inputs_are_not_changed() -> None:
    improved = _preview(_rewrite_everything)
    before = copy.deepcopy(improved)

    keep_changes(BASELINE, improved, _changes(improved))

    assert improved == before


def _rewrite_every_bullet(data: dict[str, Any]) -> None:
    rows = data["workExperience"][0]["description"]
    data["workExperience"][0]["description"] = [f"{row} for payments" for row in rows]


def test_undoing_one_of_several_rewritten_bullets_keeps_the_others() -> None:
    # Every row rewritten in place is the usual Full or Heavy preview: one block.
    improved = _preview(_rewrite_every_bullet)
    changes = _changes(improved)
    assert [c.change_type for c in changes] == ["modified"] * 3
    middle = _find(changes, original_value="Ran the on-call rotation")

    result = keep_changes(BASELINE, improved, [middle])

    assert result["workExperience"][0]["description"] == [
        "Built the payments API for payments",
        "Ran the on-call rotation",
        "Mentored new engineers for payments",
    ]


def _reorder_and_rewrite(data: dict[str, Any]) -> None:
    rows = data["workExperience"][0]["description"]
    data["workExperience"][0]["description"] = [
        "Mentored new engineers in pairs",
        rows[0],
        "Ran the on-call rotation for payments",
    ]


def test_a_reorder_with_rewrites_is_undone_whole_or_refused() -> None:
    improved = _preview(_reorder_and_rewrite)
    changes = _changes(improved)
    rows = [c for c in changes if c.field_path == "workExperience[0].description"]

    assert (
        keep_changes(BASELINE, improved, rows)["workExperience"][0]["description"]
        == BASELINE["workExperience"][0]["description"]
    )
    for row in rows:
        try:
            result = keep_changes(BASELINE, improved, [row])
        except ChangeUndoError:
            continue
        assert _keys(_changes(result)) == _keys(changes) - _keys([row])


def _rewrite_project_bullets(data: dict[str, Any]) -> None:
    data["personalProjects"][0]["description"] = [
        "A double-entry ledger in Rust with audit trails",
        "Ships as one static binary",
    ]


def test_undoing_one_project_bullet_keeps_the_others() -> None:
    improved = _preview(_rewrite_project_bullets)
    changes = _changes(improved)
    added = _find(changes, field_type="project", change_type="added")

    result = keep_changes(BASELINE, improved, [added])

    assert result["personalProjects"][0]["description"] == [
        "A double-entry ledger in Rust with audit trails"
    ]
    assert _keys(_changes(result)) == _keys(changes) - _keys([added])


def _with_rows(rows: str) -> dict[str, Any]:
    return _resume(workExperience=[{**ACME, "description": list(rows)}])


def test_undo_targets_the_selected_duplicate() -> None:
    baseline, improved = _with_rows("ABA"), _with_rows("XBX")
    first, last = calculate_resume_diff(baseline, improved)[1]
    for change, expected in [(first, "ABX"), (last, "XBA")]:
        result = keep_changes(baseline, improved, [change])
        assert result["workExperience"][0]["description"] == list(expected)
    with pytest.raises(ChangeUndoError):
        keep_changes(baseline, improved, [last, last])


def test_reorder_never_discards_a_bullet() -> None:
    from itertools import combinations, permutations

    baseline = _with_rows("ABCD")
    for order in permutations("ABCD"):
        improved = _with_rows("".join(order))
        changes = calculate_resume_diff(baseline, improved)[1]
        for count in range(len(changes) + 1):
            for selected in combinations(changes, count):
                try:
                    result = keep_changes(baseline, improved, selected)
                except ChangeUndoError:
                    assert 0 < count < len(changes)
                    continue
                assert sorted(result["workExperience"][0]["description"]) == list(
                    "ABCD"
                )


def test_unrelated_addition_and_removal_can_be_undone_separately() -> None:
    baseline, improved = _with_rows("ABC"), _with_rows("ACD")
    removed, added = calculate_resume_diff(baseline, improved)[1]
    restored = keep_changes(baseline, improved, [removed])
    assert restored["workExperience"][0]["description"] == list("ABCD")
    # Confirmation must still preserve at least the source's row count.
    with pytest.raises(ChangeUndoError, match="kept changes"):
        keep_changes(baseline, improved, [added])
    extended = _with_rows("ACDE")
    result = keep_changes(baseline, extended, [added])
    assert result["workExperience"][0]["description"] == list("ACE")


def test_legacy_multiline_project_description_matches_its_normalized_rows() -> None:
    baseline = copy.deepcopy(BASELINE)
    baseline["personalProjects"][0]["description"] = "First\nSecond"
    improved = ResumeData.model_validate(baseline).model_dump()
    assert calculate_resume_diff(baseline, improved)[1] == []
