"""A model that answers `null` for a field the resume doesn't have.

Reported on Discord: a resume with no address and no publications failed to
upload, because a small local model wrote `"location": null` and an empty
publications section with `"title": null, "years": null`. JSON null means "not
there", which for a text field is the empty string, never a reason to fail.
"""

from typing import Any

import pytest

from app.schemas.models import ResumeData
from app.services.parser import _validate_parsed_resume

REPORTED: dict[str, Any] = {
    "personalInfo": {
        "name": "Jane Doe",
        "email": "jane@example.com",
        "phone": "555-0100",
        "location": None,
        "title": None,
    },
    "summary": "Engineer.",
    "workExperience": [
        {
            "id": 1,
            "title": "Engineer",
            "company": "Acme",
            "years": "2020 - 2022",
            "description": ["Built things."],
        }
    ],
    "customSections": {
        "publications": {
            "sectionType": "itemList",
            "items": [{"id": 1, "title": None, "years": None, "description": []}],
        }
    },
}


def test_null_text_fields_read_as_empty() -> None:
    data = ResumeData.model_validate(REPORTED)

    assert data.personalInfo.location == ""
    assert data.personalInfo.title == ""
    item = data.customSections["publications"].items[0]
    assert item.title == ""
    assert item.years == ""


@pytest.mark.parametrize(
    ("section", "entry"),
    [
        ("workExperience", {"title": None, "company": None, "years": None}),
        ("education", {"institution": None, "degree": None, "years": None}),
        ("personalProjects", {"name": None, "role": None, "years": None}),
    ],
)
def test_null_text_fields_in_every_entry_read_as_empty(
    section: str, entry: dict[str, Any]
) -> None:
    data = ResumeData.model_validate({section: [{"id": None, **entry}]}).model_dump()

    parsed = data[section][0]
    assert parsed["id"] == 0
    for field in entry:
        assert parsed[field] == ""


def test_a_parsed_resume_drops_sections_the_model_left_empty() -> None:
    """The model invented a publications section with nothing in it: the parsed
    resume leaves it out, so no empty "Publications" heading prints."""
    parsed = _validate_parsed_resume(
        {
            **REPORTED,
            "sectionMeta": [
                {
                    "id": "publications",
                    "key": "publications",
                    "displayName": "Publications",
                    "sectionType": "itemList",
                    "isDefault": False,
                    "isVisible": True,
                    "order": 5,
                }
            ],
        }
    )

    assert "publications" not in parsed["customSections"]
    assert all(meta["key"] != "publications" for meta in parsed["sectionMeta"])
    assert parsed["personalInfo"]["location"] == ""
    assert parsed["workExperience"][0]["company"] == "Acme"


def test_a_parsed_resume_keeps_custom_entries_that_have_anything_in_them() -> None:
    parsed = _validate_parsed_resume(
        {
            **REPORTED,
            "customSections": {
                "publications": {
                    "sectionType": "itemList",
                    "items": [
                        {"id": 1, "title": None, "years": None},
                        {"id": 2, "title": "A paper", "years": None},
                    ],
                },
                "volunteering": {"sectionType": "stringList", "strings": []},
                "motto": {"sectionType": "text", "text": "Ship it."},
            },
        }
    )

    items = parsed["customSections"]["publications"]["items"]
    assert [item["title"] for item in items] == ["A paper"]
    assert "volunteering" not in parsed["customSections"]
    assert parsed["customSections"]["motto"]["text"] == "Ship it."


def test_saving_keeps_an_empty_custom_section_the_user_just_added() -> None:
    """Only a parse drops empty sections: one added in the builder, not yet
    filled in, survives a save."""
    data = ResumeData.model_validate(
        {
            "customSections": {
                "awards_2": {"sectionType": "itemList", "items": [{"id": 1}]},
            }
        }
    ).model_dump()

    assert data["customSections"]["awards_2"]["items"][0]["title"] == ""
