"""Administrator user/course management and reports."""

from app.extensions import db
from app.models import Course, User
from tests.helpers import create_course, create_user, enroll, login


def test_admin_dashboard_statistics(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider")
    client_id = create_user(app, "learner@example.com", role="client")
    create_user(app, "admin@example.com", role="admin")
    course_id = create_course(app, provider_id, price="25.00")
    enroll(app, client_id, course_id, price_paid="25.00")

    login(client, "admin@example.com")
    response = client.get("/admin")
    assert response.status_code == 200
    assert b"Admin dashboard" in response.data
    assert b"25.00" in response.data


def test_admin_user_search(app, client):
    create_user(app, "findme@example.com", role="client", name="Find Me")
    create_user(app, "admin@example.com", role="admin")
    login(client, "admin@example.com")

    response = client.get("/admin/users?q=findme")
    assert b"findme@example.com" in response.data
    assert b"admin@example.com" not in response.data


def test_admin_creates_user_with_hashed_password(app, client):
    create_user(app, "admin@example.com", role="admin")
    login(client, "admin@example.com")

    response = client.post(
        "/admin/users/new",
        data={
            "name": "Created User",
            "email": "created@example.com",
            "password": "TempPass123!",
            "role": "provider",
        },
        follow_redirects=True,
    )
    assert b"User created" in response.data
    with app.app_context():
        user = User.query.filter_by(email="created@example.com").one()
        assert user.role == "provider"
        assert user.password_hash != "TempPass123!"
        assert user.check_password("TempPass123!")


def test_admin_role_change_and_invalid_role(app, client):
    target_id = create_user(app, "target@example.com", role="client")
    create_user(app, "admin@example.com", role="admin")
    login(client, "admin@example.com")

    client.post(f"/admin/users/{target_id}/role", data={"role": "provider"})
    with app.app_context():
        assert db.session.get(User, target_id).role == "provider"

    response = client.post(
        f"/admin/users/{target_id}/role", data={"role": "superuser"}, follow_redirects=True
    )
    assert b"Unknown role" in response.data
    with app.app_context():
        assert db.session.get(User, target_id).role == "provider"


def test_admin_toggle_and_delete_user(app, client):
    target_id = create_user(app, "target@example.com", role="client")
    create_user(app, "admin@example.com", role="admin")
    login(client, "admin@example.com")

    client.post(f"/admin/users/{target_id}/toggle-active")
    with app.app_context():
        assert db.session.get(User, target_id).is_active_user is False

    client.post(f"/admin/users/{target_id}/delete")
    with app.app_context():
        assert db.session.get(User, target_id) is None


def test_admin_toggles_course_visibility(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider")
    create_user(app, "admin@example.com", role="admin")
    course_id = create_course(app, provider_id, published=True)
    login(client, "admin@example.com")

    client.post(f"/admin/courses/{course_id}/toggle-publish")
    with app.app_context():
        assert db.session.get(Course, course_id).is_published is False


def test_admin_deletes_course(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider")
    create_user(app, "admin@example.com", role="admin")
    course_id = create_course(app, provider_id)
    login(client, "admin@example.com")

    client.post(f"/admin/courses/{course_id}/delete")
    with app.app_context():
        assert db.session.get(Course, course_id) is None


def test_admin_reports_page(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider")
    client_id = create_user(app, "learner@example.com", role="client")
    create_user(app, "admin@example.com", role="admin")
    course_id = create_course(app, provider_id, category="Data")
    enroll(app, client_id, course_id, price_paid="15.00")
    login(client, "admin@example.com")

    response = client.get("/admin/reports")
    assert response.status_code == 200
    assert b"Reports" in response.data
    assert b"15.00" in response.data
    assert b"Most popular courses" in response.data
