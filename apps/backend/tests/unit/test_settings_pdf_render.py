"""PDF_RENDER_URL and PDF_RENDER_TOKEN, which the desktop app sets together.

With the address set, every PDF export goes to it. A wrong or half-set pair
used to start fine and then fail each export.
"""

import pytest
from pydantic import ValidationError

from app.config import Settings

URL = "http://127.0.0.1:51234/render"


def test_the_pair_the_desktop_app_sets_is_kept() -> None:
    settings = Settings(pdf_render_url=f" {URL} ", pdf_render_token="launch-token")

    assert settings.pdf_render_url == URL
    assert settings.pdf_render_token == "launch-token"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_a_blank_address_leaves_playwright_in_charge(value: str | None) -> None:
    assert Settings(pdf_render_url=value, pdf_render_token="").pdf_render_url is None


def test_an_address_without_its_token_stops_the_start() -> None:
    with pytest.raises(ValidationError, match="PDF_RENDER_TOKEN"):
        Settings(pdf_render_url=URL, pdf_render_token="")


@pytest.mark.parametrize(
    "value",
    [
        "127.0.0.1:51234/render",
        "ftp://127.0.0.1/render",
        "http:///render",
        "http://127.0.0.1:99999/render",
        "http://127.0.0.1:abc/render",
        "http://[::1/render",
    ],
)
def test_an_address_that_cannot_be_called_stops_the_start(value: str) -> None:
    with pytest.raises(ValidationError, match="PDF_RENDER_URL"):
        Settings(pdf_render_url=value, pdf_render_token="launch-token")
