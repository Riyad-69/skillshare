"""Application factory."""

import logging
import os
import secrets
from pathlib import Path

from flask import Flask, render_template
from flask_login import current_user
from flask_wtf.csrf import CSRFError

from .config import CONFIGS
from .extensions import csrf, db, login_manager, migrate, socketio


def create_app(config_name: str | None = None) -> Flask:
    env = (config_name or os.environ.get("FLASK_ENV") or "development").lower()
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(CONFIGS.get(env, CONFIGS["development"]))

    if not app.config.get("SECRET_KEY"):
        if env == "production":
            raise RuntimeError("SECRET_KEY must be configured in production.")
        app.config["SECRET_KEY"] = secrets.token_hex(32)
        app.logger.warning(
            "SECRET_KEY was not set; generated an ephemeral development key. "
            "Set SECRET_KEY in your environment for stable sessions."
        )

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    # Import the blueprints (and therefore the Socket.IO event handlers) before
    # ``socketio.init_app`` so the handlers are attached to the server.
    from . import admin, auth, chat, client, main, provider

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    # threading keeps local development dependency-free and works with the
    # test client; production can swap to gevent/gunicorn via env if desired.
    # ``manage_session=True`` is required so Flask-Login's ``current_user``
    # resolves inside Socket.IO event handlers.
    socketio.init_app(
        app,
        async_mode="threading",
        manage_session=True,
        cors_allowed_origins=None,
        logger=app.debug,
    )

    from . import admin, auth, chat, client, main, provider

    app.register_blueprint(auth.bp)
    app.register_blueprint(main.bp)
    app.register_blueprint(client.bp)
    app.register_blueprint(provider.bp)
    app.register_blueprint(chat.bp)
    app.register_blueprint(admin.bp)

    from .cli import register_cli

    register_cli(app)

    @login_manager.user_loader
    def load_user(user_id):
        from .models import User

        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    @app.context_processor
    def inject_navigation_state():
        unread = 0
        if current_user.is_authenticated:
            from .models import Message

            unread = Message.query.filter_by(
                recipient_id=current_user.id, read_at=None
            ).count()
        return {"nav_unread": unread}

    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        return response

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    _register_error_handlers(app)
    return app


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(400)
    def bad_request(error):  # pragma: no cover - template rendering
        return render_template("errors/400.html"), 400

    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        logging.getLogger(__name__).exception("Unhandled server error: %s", error)
        return render_template("errors/500.html"), 500

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        return render_template("errors/400.html", reason=error.description), 400
