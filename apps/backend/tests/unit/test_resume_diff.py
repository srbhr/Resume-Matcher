from app.services.improver import calculate_resume_diff


def test_skill_add_remove_case_insensitive() -> None:
    original = {"additional": {"technicalSkills": ["Python", "React"]}}
    improved = {"additional": {"technicalSkills": ["python", "Go"]}}

    summary, changes = calculate_resume_diff(original, improved)

    added = [c for c in changes if c.field_type == "skill" and c.change_type == "added"]
    removed = [
        c for c in changes if c.field_type == "skill" and c.change_type == "removed"
    ]

    assert [c.new_value for c in added] == ["Go"]
    assert [c.original_value for c in removed] == ["React"]
    assert summary.skills_added == 1
    assert summary.skills_removed == 1
    assert summary.high_risk_changes == 1


def test_skill_order_is_ignored() -> None:
    original = {"additional": {"technicalSkills": ["Go", "Python"]}}
    improved = {"additional": {"technicalSkills": ["Python", "Go"]}}

    summary, changes = calculate_resume_diff(original, improved)

    skill_changes = [c for c in changes if c.field_type == "skill"]
    assert skill_changes == []
    assert summary.skills_added == 0
    assert summary.skills_removed == 0


def test_description_modified_count_is_strict() -> None:
    original = {"workExperience": [{"description": ["Built APIs", "Led team"]}]}
    improved = {"workExperience": [{"description": ["Built APIs", "Led squad"]}]}

    summary, changes = calculate_resume_diff(original, improved)

    description_changes = [
        c
        for c in changes
        if c.field_type == "description" and c.change_type == "modified"
    ]
    assert len(description_changes) == 1
    assert summary.descriptions_modified == 1


def test_handles_malformed_lists_gracefully() -> None:
    original = {
        "additional": {"technicalSkills": ["Python", {"name": "Go"}, None, 123]},
        "workExperience": [{"description": "Not a list"}],
    }
    improved = {"additional": {"technicalSkills": ["Python"]}}

    summary, changes = calculate_resume_diff(original, improved)

    removed = [
        c for c in changes if c.field_type == "skill" and c.change_type == "removed"
    ]
    assert [c.original_value for c in removed] == ["Go"]
    assert summary.skills_removed == 1


def test_high_risk_skill_addition() -> None:
    original = {"additional": {"technicalSkills": []}}
    improved = {"additional": {"technicalSkills": ["Rust"]}}

    summary, changes = calculate_resume_diff(original, improved)

    assert summary.high_risk_changes == 1
    assert any(
        c.change_type == "added" and c.field_type == "skill" and c.confidence == "high"
        for c in changes
    )


# --- Certification diffs ---


def test_certification_added() -> None:
    original = {"additional": {"certificationsTraining": ["AWS SAA"]}}
    improved = {"additional": {"certificationsTraining": ["AWS SAA", "CKA"]}}

    summary, changes = calculate_resume_diff(original, improved)

    cert_added = [
        c
        for c in changes
        if c.field_type == "certification" and c.change_type == "added"
    ]
    assert len(cert_added) == 1
    assert cert_added[0].new_value == "CKA"
    assert summary.certifications_added == 1


def test_certification_removed() -> None:
    original = {"additional": {"certificationsTraining": ["AWS SAA", "CKA"]}}
    improved = {"additional": {"certificationsTraining": ["AWS SAA"]}}

    summary, changes = calculate_resume_diff(original, improved)

    cert_removed = [
        c
        for c in changes
        if c.field_type == "certification" and c.change_type == "removed"
    ]
    assert len(cert_removed) == 1
    assert cert_removed[0].original_value == "CKA"


# --- Summary diffs ---


def test_summary_modified() -> None:
    original = {"summary": "Original summary text."}
    improved = {"summary": "Improved summary text."}

    summary, changes = calculate_resume_diff(original, improved)

    summary_changes = [c for c in changes if c.field_type == "summary"]
    assert len(summary_changes) == 1
    assert summary_changes[0].change_type == "modified"


def test_summary_added() -> None:
    original = {"summary": ""}
    improved = {"summary": "New summary."}

    summary, changes = calculate_resume_diff(original, improved)

    summary_changes = [c for c in changes if c.field_type == "summary"]
    assert len(summary_changes) == 1
    assert summary_changes[0].change_type == "added"


def test_summary_removed() -> None:
    original = {"summary": "Has summary."}
    improved = {"summary": ""}

    summary, changes = calculate_resume_diff(original, improved)

    summary_changes = [c for c in changes if c.field_type == "summary"]
    assert len(summary_changes) == 1
    assert summary_changes[0].change_type == "removed"


def test_summary_unchanged() -> None:
    original = {"summary": "Same text."}
    improved = {"summary": "Same text."}

    summary, changes = calculate_resume_diff(original, improved)

    summary_changes = [c for c in changes if c.field_type == "summary"]
    assert len(summary_changes) == 0


# --- Entry-level add/remove/modify ---


def test_experience_entry_added() -> None:
    original = {
        "workExperience": [
            {"title": "Dev", "company": "A", "years": "2020", "description": []}
        ]
    }
    improved = {
        "workExperience": [
            {"title": "Dev", "company": "A", "years": "2020", "description": []},
            {"title": "Senior", "company": "B", "years": "2022", "description": []},
        ]
    }

    summary, changes = calculate_resume_diff(original, improved)

    exp_added = [
        c for c in changes if c.field_type == "experience" and c.change_type == "added"
    ]
    assert len(exp_added) == 1


def test_experience_entry_removed() -> None:
    original = {
        "workExperience": [
            {"title": "Dev", "company": "A", "years": "2020", "description": []},
            {"title": "Senior", "company": "B", "years": "2022", "description": []},
        ]
    }
    improved = {
        "workExperience": [
            {"title": "Dev", "company": "A", "years": "2020", "description": []}
        ]
    }

    summary, changes = calculate_resume_diff(original, improved)

    exp_removed = [
        c
        for c in changes
        if c.field_type == "experience" and c.change_type == "removed"
    ]
    assert len(exp_removed) == 1


def test_experience_entry_modified() -> None:
    original = {
        "workExperience": [
            {
                "title": "Dev",
                "company": "A",
                "location": "NY",
                "years": "2020",
                "description": [],
            }
        ]
    }
    improved = {
        "workExperience": [
            {
                "title": "Dev",
                "company": "A",
                "location": "Remote",
                "years": "2020",
                "description": [],
            }
        ]
    }

    summary, changes = calculate_resume_diff(original, improved)

    exp_modified = [
        c
        for c in changes
        if c.field_type == "experience" and c.change_type == "modified"
    ]
    assert len(exp_modified) == 1


def test_project_entry_added() -> None:
    original = {"personalProjects": []}
    improved = {
        "personalProjects": [
            {"name": "Tool", "role": "Creator", "years": "2021", "description": []}
        ]
    }

    summary, changes = calculate_resume_diff(original, improved)

    proj_added = [
        c for c in changes if c.field_type == "project" and c.change_type == "added"
    ]
    assert len(proj_added) == 1


def test_education_entry_added() -> None:
    original = {"education": []}
    improved = {
        "education": [
            {"institution": "MIT", "degree": "BS", "years": "2020", "description": None}
        ]
    }

    summary, changes = calculate_resume_diff(original, improved)

    edu_added = [
        c for c in changes if c.field_type == "education" and c.change_type == "added"
    ]
    assert len(edu_added) == 1


def test_no_changes_returns_empty() -> None:
    original = {
        "summary": "Same.",
        "workExperience": [
            {
                "title": "Dev",
                "company": "A",
                "years": "2020",
                "description": ["Built stuff"],
            }
        ],
        "additional": {"technicalSkills": ["Python"], "certificationsTraining": []},
    }
    improved = original.copy()

    summary, changes = calculate_resume_diff(original, improved)

    assert summary.total_changes == 0
    assert len(changes) == 0


def test_education_description_change_is_not_duplicated() -> None:
    """Editing only the education description must yield ONE diff, not an extra
    spurious entry-level 'education modified' (regression for the dedup fix)."""
    original = {
        "education": [
            {
                "institution": "MIT",
                "degree": "B.S. CS",
                "years": "2014 - 2018",
                "description": "Graduated with honors",
            }
        ]
    }
    improved = {
        "education": [
            {
                "institution": "MIT",
                "degree": "B.S. CS",
                "years": "2014 - 2018",
                "description": "Graduated with honors; focus on distributed systems",
            }
        ]
    }

    _summary, changes = calculate_resume_diff(original, improved)

    education_changes = [c for c in changes if c.field_type == "education"]
    assert len(education_changes) == 1
    assert education_changes[0].field_path == "education[0].description"
    assert education_changes[0].change_type == "modified"


def test_language_add_remove() -> None:
    original = {"additional": {"languages": ["English (Native)"]}}
    improved = {
        "additional": {"languages": ["English (Native)", "Spanish (Conversational)"]}
    }

    _summary, changes = calculate_resume_diff(original, improved)

    added = [
        c for c in changes if c.field_type == "language" and c.change_type == "added"
    ]
    assert [c.new_value for c in added] == ["Spanish (Conversational)"]


def test_language_order_is_ignored() -> None:
    original = {"additional": {"languages": ["English", "Spanish"]}}
    improved = {"additional": {"languages": ["Spanish", "English"]}}

    _summary, changes = calculate_resume_diff(original, improved)

    assert [c for c in changes if c.field_type == "language"] == []


def test_award_add() -> None:
    original = {"additional": {"awards": []}}
    improved = {"additional": {"awards": ["Employee of the Year 2022"]}}

    _summary, changes = calculate_resume_diff(original, improved)

    awards = [
        c for c in changes if c.field_type == "award" and c.change_type == "added"
    ]
    assert [c.new_value for c in awards] == ["Employee of the Year 2022"]


def test_a_new_bullet_is_one_change_not_also_a_changed_entry() -> None:
    # descriptionStyles grows with the rows; that is the bullet's change, not the
    # entry's, so the entry must not show as modified with identical labels.
    entry = {"id": 1, "title": "Eng", "company": "Acme", "years": "2020"}
    original = {
        "workExperience": [
            {**entry, "description": ["a", "b"], "descriptionStyles": ["bullet"] * 2}
        ]
    }
    improved = {
        "workExperience": [
            {
                **entry,
                "description": ["a", "b", "c"],
                "descriptionStyles": ["bullet"] * 3,
            }
        ]
    }

    _summary, changes = calculate_resume_diff(original, improved)

    assert [(c.field_path, c.change_type, c.new_value) for c in changes] == [
        ("workExperience[0].description", "added", "c")
    ]


def test_a_skill_row_break_is_not_a_skill() -> None:
    original = {"additional": {"technicalSkills": ["Python", "Cloud:"]}}
    improved = {"additional": {"technicalSkills": ["Python", "Cloud:", "---", "Go"]}}

    summary, changes = calculate_resume_diff(original, improved)

    assert [(c.change_type, c.new_value) for c in changes] == [("added", "Go")]
    assert summary.skills_added == 1


def test_fields_a_stored_resume_never_wrote_are_not_changes() -> None:
    # A master saved before condensed and descriptionStyles existed lacks them;
    # the preview has the schema's defaults. Same entry, nothing changed.
    entry = {"id": 1, "title": "Eng", "company": "Acme", "years": "2020"}
    project = {"id": 1, "name": "Ledger", "role": "Author", "years": "2022"}
    original = {
        "workExperience": [{**entry, "description": ["a"]}],
        "personalProjects": [{**project, "description": ["b"]}],
    }
    improved = {
        "workExperience": [
            {
                **entry,
                "description": ["a"],
                "descriptionStyles": ["bullet"],
                "condensed": False,
            }
        ],
        "personalProjects": [
            {**project, "description": ["b"], "descriptionStyles": ["bullet"]}
        ],
    }

    summary, changes = calculate_resume_diff(original, improved)

    assert changes == []
    assert summary.descriptions_modified == 0


def test_a_rewritten_project_bullet_is_its_own_change() -> None:
    project = {"id": 1, "name": "Ledger", "role": "Author", "years": "2022"}
    original = {"personalProjects": [{**project, "description": ["a", "b"]}]}
    improved = {"personalProjects": [{**project, "description": ["a", "b2", "c"]}]}

    _summary, changes = calculate_resume_diff(original, improved)

    assert [
        (c.field_path, c.field_type, c.change_type, c.original_value, c.new_value)
        for c in changes
    ] == [
        ("personalProjects[0].description", "project", "modified", "b", "b2"),
        ("personalProjects[0].description", "project", "added", None, "c"),
    ]
