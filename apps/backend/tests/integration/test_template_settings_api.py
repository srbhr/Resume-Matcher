"""A resume's saved formatting: stored per resume, returned on fetch, carried to copies."""

from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import Database
from app.main import app

VIVID: dict[str, Any] = {
    "template": "vivid-single",
    "pageSize": "LETTER",
    "margins": {"top": 12, "bottom": 14, "left": 16, "right": 18},
    "spacing": {"section": 4, "item": 1, "lineHeight": 2},
    "fontSize": {
        "base": 2,
        "headerScale": 5,
        "headerFont": "mono",
        "bodyFont": "serif",
    },
    "compactMode": True,
    "showContactIcons": True,
    "accentColor": "orange",
    "linkStyle": "text",
    "listStyle": {
        "skills": "comma",
        "languages": "pills",
        "certifications": "comma",
        "awards": "pills",
    },
    "photoSide": "left",
    "session": "tab-1",
    "revision": 3,
}


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


async def _ready_resume(db: Database, *, master: bool = True) -> dict[str, Any]:
    data = {"personalInfo": {"name": "Ada"}, "summary": "s", "workExperience": []}
    if master:
        return await db.create_resume_atomic_master(
            content="cv", processed_data=data, processing_status="ready"
        )
    return await db.create_resume(
        content="cv", processed_data=data, processing_status="ready"
    )


async def _fetch_settings(client: AsyncClient, resume_id: str) -> Any:
    res = await client.get("/api/v1/resumes", params={"resume_id": resume_id})
    assert res.status_code == 200, res.text
    return res.json()["data"]["template_settings"]


async def test_never_formatted_resume_has_no_settings(
    client: AsyncClient, isolated_db: Database
) -> None:
    resume = await _ready_resume(isolated_db)
    assert await _fetch_settings(client, resume["resume_id"]) is None


async def test_saved_settings_round_trip_per_resume(
    client: AsyncClient, isolated_db: Database
) -> None:
    formatted = await _ready_resume(isolated_db)
    other = await _ready_resume(isolated_db, master=False)

    res = await client.patch(
        f"/api/v1/resumes/{formatted['resume_id']}/template-settings", json=VIVID
    )

    assert res.status_code == 200, res.text
    assert res.json() == VIVID
    assert await _fetch_settings(client, formatted["resume_id"]) == VIVID
    # Another resume keeps its own (no) formatting.
    assert await _fetch_settings(client, other["resume_id"]) is None


async def test_editing_content_keeps_the_saved_settings(
    client: AsyncClient, isolated_db: Database
) -> None:
    resume = await _ready_resume(isolated_db)
    await client.patch(
        f"/api/v1/resumes/{resume['resume_id']}/template-settings", json=VIVID
    )

    res = await client.patch(
        f"/api/v1/resumes/{resume['resume_id']}",
        json={"personalInfo": {"name": "Ada"}, "summary": "edited"},
    )

    assert res.status_code == 200
    assert res.json()["data"]["template_settings"] == VIVID


@pytest.mark.parametrize(
    "bad",
    [
        {**VIVID, "template": "not-a-template"},
        {**VIVID, "margins": {**VIVID["margins"], "top": 99}},
        {**VIVID, "fontSize": {**VIVID["fontSize"], "bodyFont": "comic"}},
        {**VIVID, "photoSide": "top"},
    ],
)
async def test_invalid_settings_are_rejected_and_not_saved(
    client: AsyncClient, isolated_db: Database, bad: dict[str, Any]
) -> None:
    resume = await _ready_resume(isolated_db)

    res = await client.patch(
        f"/api/v1/resumes/{resume['resume_id']}/template-settings", json=bad
    )

    assert res.status_code == 422
    assert await _fetch_settings(client, resume["resume_id"]) is None


async def test_settings_for_a_missing_resume_404(
    client: AsyncClient, isolated_db: Database
) -> None:
    res = await client.patch("/api/v1/resumes/missing/template-settings", json=VIVID)
    assert res.status_code == 404


@pytest.mark.parametrize("master", [True, False])
async def test_duplicate_copies_the_settings(
    client: AsyncClient, isolated_db: Database, master: bool
) -> None:
    source = await _ready_resume(isolated_db, master=master)
    await client.patch(
        f"/api/v1/resumes/{source['resume_id']}/template-settings", json=VIVID
    )

    res = await client.post(f"/api/v1/resumes/{source['resume_id']}/duplicate")

    assert res.status_code == 201, res.text
    copy_id = res.json()["resume_id"]
    assert await _fetch_settings(client, copy_id) == VIVID
    # Independent: reformatting the copy leaves the source alone.
    await client.patch(
        f"/api/v1/resumes/{copy_id}/template-settings",
        json={**VIVID, "template": "latex"},
    )
    assert await _fetch_settings(client, source["resume_id"]) == VIVID


async def test_resume_list_carries_each_resumes_settings(
    client: AsyncClient, isolated_db: Database
) -> None:
    formatted = await _ready_resume(isolated_db)
    bare = await _ready_resume(isolated_db)
    await client.patch(
        f"/api/v1/resumes/{formatted['resume_id']}/template-settings", json=VIVID
    )

    res = await client.get("/api/v1/resumes/list", params={"include_master": "true"})

    assert res.status_code == 200
    by_id = {row["resume_id"]: row for row in res.json()["data"]}
    assert by_id[formatted["resume_id"]]["template_settings"] == VIVID
    assert by_id[bare["resume_id"]]["template_settings"] is None


async def test_a_tabs_older_save_cannot_undo_its_newer_one(
    client: AsyncClient, isolated_db: Database
) -> None:
    resume = await _ready_resume(isolated_db)
    url = f"/api/v1/resumes/{resume['resume_id']}/template-settings"
    newer = {**VIVID, "template": "latex", "revision": VIVID["revision"] + 1}
    await client.patch(url, json=newer)

    # The same tab's earlier save arrives last.
    res = await client.patch(url, json=VIVID)

    assert res.status_code == 200
    assert res.json() == newer
    assert await _fetch_settings(client, resume["resume_id"]) == newer


async def test_a_save_from_another_session_always_applies(
    client: AsyncClient, isolated_db: Database
) -> None:
    resume = await _ready_resume(isolated_db)
    url = f"/api/v1/resumes/{resume['resume_id']}/template-settings"
    await client.patch(url, json={**VIVID, "revision": 50})

    # Another device or tab counts its own saves from 1: its later save still lands.
    other = {**VIVID, "template": "clean", "session": "tab-2", "revision": 1}
    res = await client.patch(url, json=other)

    assert res.json() == other
    assert await _fetch_settings(client, resume["resume_id"]) == other


async def test_another_tabs_save_cannot_make_a_tabs_older_save_valid_again(
    client: AsyncClient, isolated_db: Database
) -> None:
    resume = await _ready_resume(isolated_db)
    url = f"/api/v1/resumes/{resume['resume_id']}/template-settings"
    tab_a_newer = {**VIVID, "template": "latex", "revision": 2}
    tab_b = {**VIVID, "template": "clean", "session": "tab-2", "revision": 1}
    tab_a_older = {**VIVID, "revision": 1}

    await client.patch(url, json=tab_a_newer)
    await client.patch(url, json=tab_b)
    res = await client.patch(url, json=tab_a_older)  # tab A's earlier save, late

    assert res.json() == tab_b
    assert await _fetch_settings(client, resume["resume_id"]) == tab_b


async def test_pdf_forwards_link_and_list_styles_to_the_print_page(
    client: AsyncClient, isolated_db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.routers import resumes as resumes_router

    rendered: list[str] = []

    async def fake_render(url: str, page_size: str, margins: dict[str, int]) -> bytes:
        rendered.append(url)
        return b"%PDF-1.4"

    monkeypatch.setattr(resumes_router, "render_resume_pdf", fake_render)
    resume = await _ready_resume(isolated_db)

    res = await client.get(
        f"/api/v1/resumes/{resume['resume_id']}/pdf",
        params={
            "linkStyle": "url",
            "listSkills": "comma",
            "listAwards": "comma",
            "photoSide": "left",
        },
    )

    assert res.status_code == 200, res.text
    (url,) = rendered
    assert "linkStyle=url" in url
    assert "photoSide=left" in url
    assert "listSkills=comma" in url and "listAwards=comma" in url
    assert "listLanguages=pills" in url and "listCertifications=pills" in url


@pytest.mark.parametrize(
    ("name", "value"),
    [("linkStyle", "badge"), ("listSkills", "bullets"), ("photoSide", "top")],
)
async def test_pdf_rejects_unknown_link_and_list_styles(
    client: AsyncClient, isolated_db: Database, name: str, value: str
) -> None:
    resume = await _ready_resume(isolated_db)

    res = await client.get(
        f"/api/v1/resumes/{resume['resume_id']}/pdf", params={name: value}
    )

    assert res.status_code == 422
