"""Custom Flask CLI commands: schema creation, demo data, hash migration."""

from app.extensions import db
from app.models import Course, User
from tests.helpers import create_user


def test_init_db_creates_tables(app, runner):
    result = runner.invoke(args=["init-db"])
    assert result.exit_code == 0
    assert "schema created" in result.output.lower()

    with app.app_context():
        tables = set(db.inspect(db.engine).get_table_names())
        assert {"users", "courses", "course_materials", "enrollments"}.issubset(tables)


def test_seed_demo_inserts_safe_data(app, runner):
    result = runner.invoke(args=["seed-demo"])
    assert result.exit_code == 0
    assert "Demo data inserted" in result.output

    with app.app_context():
        assert User.query.count() == 4
        assert Course.query.count() == 3
        admin = User.query.filter_by(email="admin@example.com").one()
        assert admin.is_admin
        assert admin.password_hash.startswith(("scrypt:", "pbkdf2:", "argon2"))


def test_seed_demo_is_idempotent_without_reset(app, runner):
    runner.invoke(args=["seed-demo"])
    result = runner.invoke(args=["seed-demo"])
    assert "already contains users" in result.output
    with app.app_context():
        assert User.query.count() == 4


def test_seed_demo_reset_replaces_data(app, runner):
    runner.invoke(args=["seed-demo"])
    with app.app_context():
        db.session.add(User(name="Extra", email="extra@example.com", role="client", password_hash="x"))
        db.session.commit()

    result = runner.invoke(args=["seed-demo", "--reset"])
    assert result.exit_code == 0
    with app.app_context():
        assert User.query.count() == 4
        assert User.query.filter_by(email="extra@example.com").first() is None


def test_hash_passwords_upgrades_legacy_rows(app, runner):
    create_user(app, "legacy@example.com", password_hash="plaintext")
    result = runner.invoke(args=["hash-passwords"])
    assert result.exit_code == 0
    assert "Rehashed 1" in result.output

    with app.app_context():
        user = User.query.filter_by(email="legacy@example.com").one()
        assert user.password_hash != "plaintext"
        assert user.check_password("plaintext")
