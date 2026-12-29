"""Messages deliberately written for users of the local comparison."""


class InputError(ValueError):
    """An actionable validation failure with no personal document content."""


class InferenceError(RuntimeError):
    """A local model or runtime failure with safe recovery instructions."""
