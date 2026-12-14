"""A tight tag list (the two-column sidebars) stays inside a narrow column.

Real Chromium over the real stylesheet: jsdom lays nothing out.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from playwright.async_api import async_playwright

from app.pdf import _launch_browser

STYLE_ROOT = (
    Path(__file__).resolve().parents[4] / "apps/frontend/components/resume/styles"
)
SIDEBAR_WIDTH_PX = 130
LONG_NAME = "Amazon Web Services Certified Solutions Architect"
MANY = ["Python", "FastAPI", "Docker", "Kubernetes", "PostgreSQL", "Terraform"]


def _css(name: str) -> str:
    return "\n".join(
        line
        for line in (STYLE_ROOT / name).read_text().splitlines()
        if not line.startswith("@import")
    )


def _tight_list(items: list[str]) -> str:
    """The markup ``TagList`` renders with ``tight`` (components/resume/tag-list.tsx)."""
    parts = []
    for index, item in enumerate(items):
        separator = (
            '<span class="resume-tag-separator">, </span>'
            if index < len(items) - 1
            else ""
        )
        parts.append(
            '<span class="resume-tag-item">'
            f'<span class="resume-skill-pill">{item}</span>{separator}</span>'
        )
    return (
        '<span class="resume-tag-list" data-list-row="skills" data-tight>'
        + "".join(parts)
        + "</span>"
    )


MEASURE = """
(id) => {
  const column = document.getElementById(id);
  const edge = column.getBoundingClientRect().right;
  let right = 0;
  const pills = [...column.querySelectorAll('.resume-skill-pill')].map((pill) => {
    const rects = [...pill.getClientRects()];
    for (const rect of rects) right = Math.max(right, rect.right);
    return { text: pill.textContent, lines: rects.length, top: rects[0].top };
  });
  const separators = [...column.querySelectorAll('.resume-tag-separator')].map(
    (separator, index) => separator.getClientRects()[0].top - pills[index].top
  );
  return { overflow: right - edge, pills, separators };
}
"""


@pytest.mark.parametrize("style", ["pills", "comma"])
async def test_a_tight_tag_list_wraps_inside_a_narrow_sidebar(style: str) -> None:
    playwright = await async_playwright().start()
    try:
        browser = await _launch_browser(playwright)
    except NotImplementedError:
        await playwright.stop()
        pytest.skip("Chromium subprocesses are unsupported by this event loop")
    except Exception as error:
        await playwright.stop()
        if "executable" in str(error).lower() or "installation was found" in str(error):
            pytest.skip(f"chromium unavailable: {error}")
        raise

    try:
        page = await browser.new_page()
        await page.set_content(
            f"""
            <style>
              {_css("_tokens.css")}
              {_css("_base.module.css")}
              .column {{ width: {SIDEBAR_WIDTH_PX}px; margin: 8px; }}
            </style>
            <main class="resume-body" data-list-skills="{style}">
              <div class="column" id="long">{_tight_list(["Python", LONG_NAME, "Go"])}</div>
              <div class="column" id="many">{_tight_list(MANY)}</div>
            </main>
            """,
            wait_until="load",
        )
        long: dict[str, Any] = await page.evaluate(MEASURE, "long")
        many: dict[str, Any] = await page.evaluate(MEASURE, "many")
    finally:
        await browser.close()
        await playwright.stop()

    # Nothing runs past the column's edge: a long name wraps, and so does the list.
    assert long["overflow"] <= 0.5
    assert many["overflow"] <= 0.5
    # Each separator stays on its item's last line, so no line starts with one.
    assert all(abs(offset) < 12 for offset in many["separators"])
    # A short name is never cut in two to make it fit.
    assert all(pill["lines"] == 1 for pill in many["pills"])
