"""Model behaviour: hashing, legacy upgrade, roles, and aggregates."""

from decimal import Decimal

from app.extensions import db
from app.models import Course, Review, User, password_is_hashed
from tests.helpers import create_course, create_user


def test_set_password_produces_salted_hash(app):
    with app.app_context():
        user = User(name="A", email="a@example.com", role="client")
        user.set_password("Password123!")
        first = user.password_hash
        user.set_password("Password123!")
        second = user.password_hash

        assert password_is_hashed(first)
        assert first != second  # salts differ
        assert "Password123!" not in first
        assert user.check_password("Password123!")
        assert not user.check_password("WrongPassword!")
        assert user.password_needs_upgrade() is False


def test_legacy_plaintext_password_verifies_and_upgrades(app):
    with app.app_context():
        user = User(name="Legacy", email="legacy@example.com", role="client")
        user.password_hash = "legacy-secret"
        assert user.password_needs_upgrade() is True
        assert user.check_password("legacy-secret") is True
        assert user.check_password("nope") is False

        assert user.upgrade_password("legacy-secret") is True
        assert user.password_needs_upgrade() is False
        assert user.check_password("legacy-secret") is True
        # A second upgrade is a no-op.
        assert user.upgrade_password("legacy-secret") is False


def test_role_helpers(app):
    with app.app_context():
        provider = User(name="P", email="p@example.com", role="provider")
        client = User(name="C", email="c@example.com", role="client")
        admin = User(name="A", email="a@example.com", role="admin")

        assert provider.is_provider and not provider.is_client and not provider.is_admin
        assert client.is_client and not client.is_provider
        assert admin.is_admin
        assert provider.display_role == "Skill provider"
        assert admin.display_role == "Administrator"


def test_legacy_skill_provider_role_is_still_a_provider(app):
    with app.app_context():
        user = User(name="P", email="legacy-provider@example.com", role="skill_provider")
        assert user.is_provider is True
        assert user.display_role == "Skill provider"


def test_course_aggregates(app):
    provider_id = create_user(app, "provider@example.com", role="provider")
    course_id = create_course(app, provider_id, price="0.00")

    with app.app_context():
        course = db.session.get(Course, course_id)
        assert course.is_free is True
        assert course.average_rating == 0.0
        assert course.enrollment_count == 0

        client_id = create_user(app, "learner@example.com", role="client")
        db.session.add(Review(client_id=client_id, course_id=course_id, rating=4))
        db.session.add(Review(client_id=create_user(app, "second@example.com"), course_id=course_id, rating=5))
        db.session.commit()
        db.session.refresh(course)
        assert course.average_rating == 4.5


def test_course_rating_rounding(app):
    provider_id = create_user(app, "provider@example.com", role="provider")
    course_id = create_course(app, provider_id)
    with app.app_context():
        client_id = create_user(app, "learner@example.com", role="client")
        db.session.add(Review(client_id=client_id, course_id=course_id, rating=4))
        other_id = create_user(app, "other@example.com", role="client")
        db.session.add(Review(client_id=other_id, course_id=course_id, rating=4))
        third_id = create_user(app, "third@example.com", role="client")
        db.session.add(Review(client_id=third_id, course_id=course_id, rating=5))
        db.session.commit()
        course = db.session.get(Course, course_id)
        assert course.average_rating == 4.3
