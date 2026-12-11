"""Environment-driven configuration for the Skill Sharing Platform.

The app works out of the box with SQLite. MySQL can be selected either with a
full ``DATABASE_URL`` or with the individual ``MYSQL_*`` variables.
"""

import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
# Load .env for both ``python run.py`` and the Flask CLI. Existing environment
# variables win, which keeps container/production overrides authoritative.
load_dotenv(BASE_DIR / ".env", override=False)


def _as_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def build_database_uri() -> str:
    """Return the SQLAlchemy URI, preferring an explicit DATABASE_URL."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        # Accept the common ``mysql://`` shorthand and use the pure-Python driver.
        if url.startswith("mysql://"):
            url = "mysql+pymysql://" + url[len("mysql://") :]
        return url

    host = os.environ.get("MYSQL_HOST", "").strip()
    if host:
        user = quote_plus(os.environ.get("MYSQL_USER", "root"))
        password = quote_plus(os.environ.get("MYSQL_PASSWORD", ""))
        port = os.environ.get("MYSQL_PORT", "3306")
        name = quote_plus(os.environ.get("MYSQL_DATABASE", "skillshare"))
        credentials = f"{user}:{password}" if password else user
        return (
            f"mysql+pymysql://{credentials}@{host}:{port}/{name}"
            "?charset=utf8mb4"
        )

    # Flask-SQLAlchemy resolves this relative path inside the instance folder.
    return "sqlite:///skillshare.db"


class Config:
    """Settings shared by every environment."""

    SECRET_KEY = os.environ.get("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = build_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Uploads are intentionally limited; this project stores links/text only.
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _as_bool("SESSION_COOKIE_SECURE", False)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = _as_bool("SESSION_COOKIE_SECURE", False)

    WTF_CSRF_TIME_LIMIT = 3600
    WTF_CSRF_SSL_STRICT = True

    MATERIAL_ACCESS_LIMIT = int(os.environ.get("MATERIAL_ACCESS_LIMIT", "3"))
    RESET_TOKEN_MAX_AGE = int(os.environ.get("RESET_TOKEN_MAX_AGE", "3600"))
    ITEMS_PER_PAGE = int(os.environ.get("ITEMS_PER_PAGE", "9"))

    # Email is optional. Without SMTP settings reset links are logged instead.
    MAIL_SUPPRESS_SEND = _as_bool("MAIL_SUPPRESS_SEND", True)
    MAIL_SERVER = os.environ.get("MAIL_SERVER")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", "587"))
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    MAIL_USE_TLS = _as_bool("MAIL_USE_TLS", True)
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "no-reply@example.com")


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    # Tests default to in-memory SQLite; CI can point them at MySQL with
    # TEST_DATABASE_URL to exercise the same suite on both backends.
    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL", "sqlite://")
    WTF_CSRF_ENABLED = False
    MAIL_SUPPRESS_SEND = True
    MATERIAL_ACCESS_LIMIT = 3


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True
    WTF_CSRF_SSL_STRICT = True


CONFIGS = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
