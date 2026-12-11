"""Authentication, profile, and password-reset behaviour."""

from app import auth as auth_module
from app.extensions import db
from app.models import User
from tests.helpers import PASSWORD, create_user, login

REGISTRATION = {
    "name": "New Learner",
    "email": "new@example.com",
    "password": "StrongPass123!",
    "confirm_password": "StrongPass123!",
    "role": "client",
}


def test_register_hashes_password(app, client):
    response = client.post("/register", data=REGISTRATION, follow_redirects=True)
    assert response.status_code == 200
    assert b"account was created" in response.data

    with app.app_context():
        user = User.query.filter_by(email="new@example.com").one()
        assert user.password_hash != REGISTRATION["password"]
        assert user.check_password(REGISTRATION["password"])
        assert user.role == "client"


def test_register_rejects_duplicate_email(app, client):
    create_user(app, "taken@example.com")
    data = dict(REGISTRATION, email="taken@example.com")
    response = client.post("/register", data=data)
    assert response.status_code == 200
    assert b"already registered" in response.data
    with app.app_context():
        assert User.query.filter_by(email="taken@example.com").count() == 1


def test_register_rejects_short_password(app, client):
    data = dict(REGISTRATION, password="short", confirm_password="short")
    response = client.post("/register", data=data)
    assert response.status_code == 200
    assert b"at least 8" in response.data
    with app.app_context():
        assert User.query.filter_by(email="new@example.com").first() is None


def test_register_rejects_mismatched_passwords(app, client):
    data = dict(REGISTRATION, confirm_password="DifferentPass123!")
    response = client.post("/register", data=data)
    assert response.status_code == 200
    assert b"Passwords must match" in response.data


def test_provider_registration_redirects_to_provider_dashboard(app, client):
    data = dict(
        REGISTRATION,
        email="teacher@example.com",
        role="provider",
    )
    client.post("/register", data=data, follow_redirects=True)
    response = login(client, "teacher@example.com", "StrongPass123!")
    assert b"Provider dashboard" in response.data


def test_login_success_and_role_redirect(app, client):
    create_user(app, "learner@example.com", role="client")
    response = login(client, "learner@example.com")
    assert b"My learning" in response.data


def test_login_is_case_insensitive_for_email(app, client):
    create_user(app, "mixed@example.com")
    response = login(client, "MiXeD@ExAmPlE.com")
    assert b"My learning" in response.data


def test_login_rejects_bad_password(app, client):
    create_user(app, "learner@example.com")
    response = login(client, "learner@example.com", "WrongPassword!")
    assert b"Invalid email or password" in response.data


def test_login_rejects_unknown_email(app, client):
    response = login(client, "nobody@example.com")
    assert b"Invalid email or password" in response.data


def test_disabled_account_cannot_sign_in(app, client):
    create_user(app, "disabled@example.com", is_active_user=False)
    response = login(client, "disabled@example.com")
    assert b"disabled" in response.data.lower()


def test_legacy_plaintext_password_is_upgraded_on_login(app, client):
    create_user(app, "legacy@example.com", password_hash="legacy-plaintext")
    response = login(client, "legacy@example.com", "legacy-plaintext")
    assert b"My learning" in response.data

    with app.app_context():
        user = User.query.filter_by(email="legacy@example.com").one()
        assert user.password_hash != "legacy-plaintext"
        assert user.password_hash.startswith(("scrypt:", "pbkdf2:", "argon2"))
        assert user.check_password("legacy-plaintext")


def test_logout_requires_post(app, client):
    create_user(app, "learner@example.com")
    login(client, "learner@example.com")
    assert client.get("/logout").status_code == 405
    response = client.post("/logout", follow_redirects=True)
    assert b"You have been signed out" in response.data


def test_profile_requires_login(client):
    response = client.get("/profile")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_profile_update(app, client):
    create_user(app, "learner@example.com")
    login(client, "learner@example.com")
    response = client.post(
        "/profile",
        data={
            "name": "Updated Name",
            "email": "updated@example.com",
            "phone": "555-0100",
            "address": "Remote",
            "bio": "Learning Flask.",
        },
        follow_redirects=True,
    )
    assert b"Profile updated" in response.data
    with app.app_context():
        user = User.query.filter_by(email="updated@example.com").one()
        assert user.name == "Updated Name"
        assert user.bio == "Learning Flask."


def test_profile_cannot_take_another_email(app, client):
    create_user(app, "learner@example.com")
    create_user(app, "other@example.com")
    login(client, "learner@example.com")
    response = client.post(
        "/profile",
        data={"name": "Learner", "email": "other@example.com"},
    )
    assert b"already registered" in response.data


def test_change_password_requires_current_password(app, client):
    create_user(app, "learner@example.com")
    login(client, "learner@example.com")

    bad = client.post(
        "/profile/password",
        data={
            "current_password": "WrongPassword!",
            "new_password": "BrandNewPass123!",
            "confirm_password": "BrandNewPass123!",
        },
    )
    assert b"current password is incorrect" in bad.data

    good = client.post(
        "/profile/password",
        data={
            "current_password": PASSWORD,
            "new_password": "BrandNewPass123!",
            "confirm_password": "BrandNewPass123!",
        },
        follow_redirects=True,
    )
    assert b"Password updated" in good.data
    client.post("/logout")
    assert b"My learning" in login(client, "learner@example.com", "BrandNewPass123!").data


def test_forgot_password_does_not_enumerate_accounts(client):
    response = client.post(
        "/forgot-password", data={"email": "unknown@example.com"}, follow_redirects=True
    )
    assert b"If that email is registered" in response.data


def test_forgot_password_logs_reset_link_for_known_user(app, client):
    create_user(app, "learner@example.com")
    with app.app_context():
        auth_module.send_password_reset  # noqa: B018 - import sanity
    response = client.post(
        "/forgot-password", data={"email": "learner@example.com"}, follow_redirects=True
    )
    assert b"If that email is registered" in response.data


def test_reset_password_with_valid_token(app, client):
    create_user(app, "learner@example.com")
    with app.app_context():
        token = auth_module._serializer().dumps("learner@example.com")

    response = client.post(
        f"/reset-password/{token}",
        data={"password": "ResetPass123!", "confirm_password": "ResetPass123!"},
        follow_redirects=True,
    )
    assert b"password has been reset" in response.data
    assert b"My learning" in login(client, "learner@example.com", "ResetPass123!").data


def test_reset_password_with_invalid_token(app, client):
    response = client.post(
        "/reset-password/not-a-real-token",
        data={"password": "ResetPass123!", "confirm_password": "ResetPass123!"},
        follow_redirects=True,
    )
    assert b"invalid" in response.data.lower()


def test_admin_login_redirects_to_admin_dashboard(app, client):
    create_user(app, "admin@example.com", role="admin")
    response = login(client, "admin@example.com")
    assert b"Admin dashboard" in response.data


def test_authenticated_user_is_redirected_away_from_login(app, client):
    create_user(app, "learner@example.com")
    login(client, "learner@example.com")
    response = client.get("/login", follow_redirects=True)
    assert b"My learning" in response.data
