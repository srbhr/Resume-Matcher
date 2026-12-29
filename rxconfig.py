"""The local comparison UI is served on loopback in production mode."""

import reflex as rx
from reflex import constants

config = rx.Config(
    app_name="revisited",
    backend_host="127.0.0.1",
    frontend_port=8501,
    cors_allowed_origins=["http://127.0.0.1:8501", "http://localhost:8501"],
    state_manager_mode=constants.StateManagerMode.MEMORY,
    telemetry_enabled=False,
    disable_plugins=[rx.plugins.SitemapPlugin],
    show_built_with_reflex=False,
)
