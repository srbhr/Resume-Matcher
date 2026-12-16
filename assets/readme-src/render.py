"""Render the README banners in banners.html to transparent PNGs in assets/.

Run from the repository root:
    uv run --project apps/backend python assets/readme-src/render.py

Each <section class="asset" id="name"> becomes assets/<name>.png at 2x, with a
transparent background so the card's shadow lands on GitHub's page in light and
dark mode. An asset marked data-blink is drawn twice (data-frame 0 and 1) and
joined by ffmpeg into an animated PNG that loops, alpha kept. Pass --preview to also write the cards over GitHub's light and dark
page colours to assets/readme-src/preview-light.png and preview-dark.png.
"""

import asyncio
import subprocess
import sys
import tempfile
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

# Each frame shows for 0.6 s: a cursor's on and off.
BLINK_FPS = "5/3"


def join_frames(frames: Path, out: Path) -> None:
    """Join frames/0.png and frames/1.png into a looping animated PNG at out."""
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-framerate",
            BLINK_FPS,
            "-i",
            str(frames / "%d.png"),
            "-plays",
            "0",
            "-pix_fmt",
            "rgba",
            "-f",
            "apng",
            str(out),
        ],
        check=True,
    )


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
            out.parent.mkdir(exist_ok=True)
            if await asset.get_attribute("data-blink") is None:
                await asset.screenshot(path=str(out), omit_background=True)
            else:
                with tempfile.TemporaryDirectory() as tmp:
                    for frame in ("0", "1"):
                        await asset.evaluate(
                            "(el, f) => el.setAttribute('data-frame', f)", frame
                        )
                        await asset.screenshot(
                            path=f"{tmp}/{frame}.png", omit_background=True
                        )
                    await asset.evaluate("el => el.removeAttribute('data-frame')")
                    join_frames(Path(tmp), out)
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
