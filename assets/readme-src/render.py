"""Render the README banners in banners.html to transparent WebP images in assets/.

Install ImageMagick 7 with WebP support. From the repository root, install
Playwright's Chromium once, then run the renderer.
    uv run --project apps/backend python -m playwright install chromium
    uv run --project apps/backend python assets/readme-src/render.py

Each <section class="asset" id="name"> becomes assets/<name>.webp at 2x, with a
transparent background so the card's shadow lands on GitHub's page in light and
dark mode. An asset marked data-blink is drawn twice (data-frame 0 and 1) and
joined into an animated WebP that loops, alpha kept. Pass --preview to also write the cards over GitHub's light and dark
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

# Each frame shows for 0.6 s (60 hundredths): a cursor's on and off.
BLINK_DELAY = "60"

# Quality 90 keeps the LCD dot grid sharp (80 softens it); alpha stays lossless.
WEBP_OPTIONS = [
    "-quality",
    "90",
    "-define",
    "webp:method=6",
    "-define",
    "webp:alpha-quality=100",
    "-define",
    "webp:use-sharp-yuv=true",
]


def to_webp(frames: list[Path], out: Path) -> None:
    """Encode one PNG, or several as a looping animation, to a WebP at out."""
    animate = ["-delay", BLINK_DELAY, "-loop", "0"] if len(frames) > 1 else []
    subprocess.run(
        ["magick", *animate, *map(str, frames), *WEBP_OPTIONS, str(out)],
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
            out = ASSETS / f"{name}.webp"
            out.parent.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory() as tmp:
                frames: list[Path] = []
                if await asset.get_attribute("data-blink") is None:
                    frames.append(Path(tmp) / "0.png")
                    await asset.screenshot(path=str(frames[0]), omit_background=True)
                else:
                    for frame in ("0", "1"):
                        await asset.evaluate(
                            "(el, f) => el.setAttribute('data-frame', f)", frame
                        )
                        frames.append(Path(tmp) / f"{frame}.png")
                        await asset.screenshot(
                            path=str(frames[-1]), omit_background=True
                        )
                    await asset.evaluate("el => el.removeAttribute('data-frame')")
                to_webp(frames, out)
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
