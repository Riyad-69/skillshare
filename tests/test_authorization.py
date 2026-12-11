"""Role separation and ownership enforcement."""

from app.extensions import db
from app.models import Course, CourseMaterial, User
from tests.helpers import create_course, create_material, create_user, login


def test_protected_areas_redirect_anonymous_users(client):
    for path in ("/dashboard", "/provider", "/admin", "/messages"):
        response = client.get(path)
        assert response.status_code == 302, path
        assert "/login" in response.headers["Location"], path


def test_clients_cannot_reach_provider_or_admin_areas(app, client):
    create_user(app, "learner@example.com", role="client")
    login(client, "learner@example.com")
    assert client.get("/provider").status_code == 403
    assert client.get("/admin").status_code == 403


def test_providers_cannot_reach_client_area(app, client):
    create_user(app, "provider@example.com", role="provider")
    login(client, "provider@example.com")
    assert client.get("/dashboard").status_code == 403


def test_admins_cannot_use_client_or_provider_areas(app, client):
    create_user(app, "admin@example.com", role="admin")
    login(client, "admin@example.com")
    assert client.get("/dashboard").status_code == 403
    assert client.get("/provider").status_code == 403


def test_provider_cannot_edit_another_providers_course(app, client):
    owner_id = create_user(app, "owner@example.com", role="provider")
    create_user(app, "intruder@example.com", role="provider")
    course_id = create_course(app, owner_id, title="Owned Course")

    login(client, "intruder@example.com")
    assert client.get(f"/provider/courses/{course_id}/edit").status_code == 403
    assert client.post(f"/provider/courses/{course_id}/delete").status_code == 403
    assert client.post(f"/provider/courses/{course_id}/toggle-publish").status_code == 403

    with app.app_context():
        assert db.session.get(Course, course_id).title == "Owned Course"


def test_provider_can_edit_own_material(app, client):
    owner_id = create_user(app, "owner@example.com", role="provider")
    course_id = create_course(app, owner_id)
    material_id = create_material(app, course_id, title="Old title")

    login(client, "owner@example.com")
    response = client.post(
        f"/provider/materials/{material_id}/edit",
        data={
            "title": "New title",
            "kind": "text",
            "content": "Updated body",
            "position": "2",
        },
        follow_redirects=True,
    )
    assert b"Material updated" in response.data
    with app.app_context():
        material = db.session.get(CourseMaterial, material_id)
        assert material.title == "New title"
        assert material.position == 2


def test_provider_cannot_edit_another_providers_material(app, client):
    owner_id = create_user(app, "owner@example.com", role="provider")
    create_user(app, "intruder@example.com", role="provider")
    course_id = create_course(app, owner_id)
    material_id = create_material(app, course_id)

    login(client, "intruder@example.com")
    assert client.get(f"/provider/materials/{material_id}/edit").status_code == 403
    assert (
        client.post(
            f"/provider/materials/{material_id}/edit",
            data={"title": "Hijacked", "kind": "text", "content": "x"},
        ).status_code
        == 403
    )


def test_provider_cannot_delete_another_providers_material(app, client):
    owner_id = create_user(app, "owner@example.com", role="provider")
    create_user(app, "intruder@example.com", role="provider")
    course_id = create_course(app, owner_id)
    material_id = create_material(app, course_id)

    login(client, "intruder@example.com")
    assert client.post(f"/provider/materials/{material_id}/delete").status_code == 403
    with app.app_context():
        assert db.session.get(CourseMaterial, material_id) is not None


def test_provider_cannot_view_another_providers_students(app, client):
    owner_id = create_user(app, "owner@example.com", role="provider")
    create_user(app, "intruder@example.com", role="provider")
    course_id = create_course(app, owner_id)

    login(client, "intruder@example.com")
    assert client.get(f"/provider/courses/{course_id}/students").status_code == 403


def test_admin_cannot_delete_own_account(app, client):
    admin_id = create_user(app, "admin@example.com", role="admin")
    login(client, "admin@example.com")

    response = client.post(f"/admin/users/{admin_id}/delete", follow_redirects=True)
    assert b"cannot delete your own account" in response.data.lower()
    with app.app_context():
        assert db.session.get(User, admin_id) is not None


def test_admin_cannot_change_own_role(app, client):
    admin_id = create_user(app, "admin@example.com", role="admin")
    login(client, "admin@example.com")

    response = client.post(
        f"/admin/users/{admin_id}/role", data={"role": "client"}, follow_redirects=True
    )
    assert b"cannot change your own role" in response.data.lower()
    with app.app_context():
        assert db.session.get(User, admin_id).role == "admin"


def test_admin_cannot_disable_self(app, client):
    admin_id = create_user(app, "admin@example.com", role="admin")
    login(client, "admin@example.com")
    response = client.post(f"/admin/users/{admin_id}/toggle-active", follow_redirects=True)
    assert b"cannot disable your own account" in response.data.lower()


def test_open_redirect_is_blocked(app, client):
    create_user(app, "learner@example.com")
    response = client.post(
        "/login?next=https://evil.example/phish",
        data={"email": "learner@example.com", "password": "Password123!"},
    )
    assert response.status_code == 302
    assert "evil.example" not in response.headers["Location"]


def test_safe_next_redirect_is_allowed(app, client):
    create_user(app, "learner@example.com")
    response = client.post(
        "/login?next=/dashboard/wishlist",
        data={"email": "learner@example.com", "password": "Password123!"},
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard/wishlist")
