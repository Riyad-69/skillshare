"""Configuration helpers and secure-redirect validation."""

from app import config as config_module
from app.security import dashboard_endpoint, safe_next_url


def test_default_database_is_sqlite(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MYSQL_HOST", raising=False)
    assert config_module.build_database_uri() == "sqlite:///skillshare.db"


def test_database_url_takes_precedence(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db/app")
    monkeypatch.setenv("MYSQL_HOST", "ignored")
    assert config_module.build_database_uri() == "postgresql://user:pass@db/app"


def test_mysql_shorthand_uses_pymysql(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "mysql://user:pass@db/app")
    assert config_module.build_database_uri() == "mysql+pymysql://user:pass@db/app"


def test_discrete_mysql_settings(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("MYSQL_HOST", "127.0.0.1")
    monkeypatch.setenv("MYSQL_PORT", "3307")
    monkeypatch.setenv("MYSQL_USER", "skillshare")
    monkeypatch.setenv("MYSQL_PASSWORD", "p@ss word")
    monkeypatch.setenv("MYSQL_DATABASE", "skillshare_db")

    uri = config_module.build_database_uri()
    assert uri.startswith("mysql+pymysql://skillshare:p%40ss+word@127.0.0.1:3307/skillshare_db")
    assert "charset=utf8mb4" in uri


def test_boolean_parsing(monkeypatch):
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "Yes")
    assert config_module._as_bool("SESSION_COOKIE_SECURE") is True
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "0")
    assert config_module._as_bool("SESSION_COOKIE_SECURE") is False
    monkeypatch.delenv("SESSION_COOKIE_SECURE")
    assert config_module._as_bool("SESSION_COOKIE_SECURE", True) is True


def test_safe_next_url_allows_same_host(app):
    with app.test_request_context("/login"):
        assert safe_next_url("/dashboard/wishlist") == "/dashboard/wishlist"
        assert safe_next_url("/courses?q=sql") == "/courses?q=sql"


def test_safe_next_url_blocks_external_targets(app):
    with app.test_request_context("/login"):
        assert safe_next_url("https://evil.example/phish") is None
        assert safe_next_url("//evil.example/phish") is None
        assert safe_next_url("javascript:alert(1)") is None
        assert safe_next_url(None) is None


def test_dashboard_endpoint_by_role(app):
    class Fake:
        def __init__(self, admin=False, provider=False):
            self.is_admin = admin
            self.is_provider = provider

    assert dashboard_endpoint(Fake(admin=True)) == "admin.dashboard"
    assert dashboard_endpoint(Fake(provider=True)) == "provider.dashboard"
    assert dashboard_endpoint(Fake()) == "client.dashboard"
