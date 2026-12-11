"""WSGI entry point for production servers."""

from app import create_app
from app.extensions import socketio  # noqa: F401  (re-exported for ASGI servers)

app = create_app("production")
