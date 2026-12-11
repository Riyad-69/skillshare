"""Development entry point.

Run with ``python run.py``. For production use a WSGI server such as
``gunicorn -w 1 --threads 100 run:app`` behind a TLS-terminating proxy.
"""

import os

from app import create_app
from app.extensions import socketio

app = create_app(os.environ.get("FLASK_ENV", "development"))

if __name__ == "__main__":
    socketio.run(
        app,
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=app.debug,
        allow_unsafe_werkzeug=True,
    )
