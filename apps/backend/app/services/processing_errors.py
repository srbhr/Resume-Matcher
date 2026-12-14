"""Why the AI couldn't read an uploaded resume, as a code the app can explain.

The upload and Retry processing routes store the code on the resume, and the
web app turns it into a sentence that says what went wrong and what to do: a
small local model that can't produce the resume's structure needs different
advice from an API key the provider refused. The details stay in the server log.
"""

from typing import Literal

ParseFailure = Literal[
    "model_output",
    "model_unreachable",
    "model_auth",
    "model_timeout",
    "model_rate_limited",
    "model_rejected",
    "model_setup",
    "unknown",
]

PARSE_FAILURES: tuple[ParseFailure, ...] = (
    "model_output",
    "model_unreachable",
    "model_auth",
    "model_timeout",
    "model_rate_limited",
    "model_rejected",
    "model_setup",
    "unknown",
)

# Matched by class name along the exception's MRO, so the provider library
# (LiteLLM, loaded on first use) needn't be imported to classify its errors.
# The first match wins: LiteLLM's Timeout subclasses APIConnectionError.
_BY_CLASS_NAME: dict[str, ParseFailure] = {
    "AuthenticationError": "model_auth",
    "PermissionDeniedError": "model_auth",
    "RateLimitError": "model_rate_limited",
    "Timeout": "model_timeout",
    "APITimeoutError": "model_timeout",
    "TimeoutError": "model_timeout",
    "ReadTimeout": "model_timeout",
    "APIConnectionError": "model_unreachable",
    "ServiceUnavailableError": "model_unreachable",
    "InternalServerError": "model_unreachable",
    "BadGatewayError": "model_unreachable",
    "ConnectError": "model_unreachable",
    # A 400 from the server: a parameter it refuses, a model it doesn't serve,
    # an input longer than its context. Its own log says which. A 404 is most
    # often a model name the server doesn't serve.
    "BadRequestError": "model_rejected",
    "NotFoundError": "model_rejected",
    "AgentModeError": "model_setup",
    "ClaudeCliNotFoundError": "model_setup",
    "ChatGPTNotConnectedError": "model_setup",
    "ValidationError": "model_output",
    "JSONDecodeError": "model_output",
}


def classify_parse_failure(error: BaseException) -> ParseFailure:
    """The kind of failure, for the message the user sees."""
    for cls in type(error).__mro__:
        code = _BY_CLASS_NAME.get(cls.__name__)
        if code is not None:
            return code
    if isinstance(error, ValueError):
        # The model layer raises ValueError for a key not confirmed for the saved
        # Base URL; every other ValueError is an answer that wasn't a resume
        # (no JSON, malformed JSON, empty, or not the resume's structure).
        if "not confirmed" in str(error):
            return "model_setup"
        return "model_output"
    return "unknown"
