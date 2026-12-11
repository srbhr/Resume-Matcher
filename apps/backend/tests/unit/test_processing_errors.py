"""Why an AI parse failed, as a code the web app explains to the user."""

import json

import pytest
from pydantic import BaseModel, ValidationError

from app.services.processing_errors import PARSE_FAILURES, classify_parse_failure


def _named(name: str, base: type[Exception] = Exception) -> type[Exception]:
    """A stand-in for a provider library's exception class, by name."""
    return type(name, (base,), {})


def _validation_error() -> ValidationError:
    class Model(BaseModel):
        location: str

    try:
        Model.model_validate({"location": None})
    except ValidationError as error:
        return error
    raise AssertionError("expected a validation error")


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (_named("AuthenticationError")(), "model_auth"),
        (_named("PermissionDeniedError")(), "model_auth"),
        (_named("RateLimitError")(), "model_rate_limited"),
        (TimeoutError(), "model_timeout"),
        (_named("APIConnectionError")(), "model_unreachable"),
        (_named("ServiceUnavailableError")(), "model_unreachable"),
        (_named("NotFoundError")(), "model_rejected"),
        (_named("ClaudeCliNotFoundError")(), "model_setup"),
        (_named("ChatGPTNotConnectedError")(), "model_setup"),
        # A 400: the server refused the request (LM Studio rejecting a parameter,
        # an input longer than the loaded context). LiteLLM subclasses it.
        (_named("BadRequestError")(), "model_rejected"),
        (
            _named("ContextWindowExceededError", _named("BadRequestError"))(),
            "model_rejected",
        ),
        (_validation_error(), "model_output"),
        (json.JSONDecodeError("bad", "{", 0), "model_output"),
        (ValueError("No JSON found in response"), "model_output"),
        (
            ValueError("The API key is not confirmed for the saved Base URL."),
            "model_setup",
        ),
        (RuntimeError("something else"), "unknown"),
    ],
)
def test_each_failure_gets_the_code_its_advice_needs(
    error: BaseException, code: str
) -> None:
    assert classify_parse_failure(error) == code
    assert code in PARSE_FAILURES


def test_the_most_specific_class_wins() -> None:
    """LiteLLM's Timeout subclasses APIConnectionError: it is a timeout."""
    connection = _named("APIConnectionError")
    timeout = _named("Timeout", connection)
    assert classify_parse_failure(timeout()) == "model_timeout"
