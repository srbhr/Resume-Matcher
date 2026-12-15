"""Render the README banners in banners.html to transparent PNGs in assets/.

Run from the repository root:
    uv run --project apps/backend python assets/readme-src/render.py

Each <section class="asset" id="name"> becomes assets/<name>.png at 2x, with a
transparent background so the card's shadow lands on GitHub's page in light and
dark mode. Pass --preview to also write the cards over GitHub's light and dark
page colours to assets/readme-src/preview-light.png and preview-dark.png.
"""

import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent
SOURCE = HERE / "banners.html"

FONT_LOADED = """async () => {
  await document.fonts.ready;
  return [...document.fonts].some(
    (f) => f.family.replaceAll('"', '') === 'Space Grotesk' && f.status === 'loaded'
  );
}"""


async def render(preview: bool) -> None:
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(
            device_scale_factor=2, viewport={"width": 1400, "height": 900}
        )
        await page.goto(SOURCE.as_uri())
        if not await page.evaluate(FONT_LOADED):
            raise SystemExit(
                "Space Grotesk did not load; refusing to render a fallback."
            )

        for asset in await page.query_selector_all(".asset"):
            name = await asset.get_attribute("id")
            out = ASSETS / f"{name}.png"
            await asset.screenshot(path=str(out), omit_background=True)
            print(f"wrote {out.relative_to(ASSETS.parent)}")

        if preview:
            for bg in ("light", "dark"):
                await page.goto(f"{SOURCE.as_uri()}?bg={bg}")
                await page.evaluate(FONT_LOADED)
                out = HERE / f"preview-{bg}.png"
                await page.screenshot(path=str(out), full_page=True)
                print(f"wrote {out.relative_to(ASSETS.parent)}")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(render(preview="--preview" in sys.argv))
