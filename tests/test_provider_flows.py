"""Provider course and material management flows."""

from app.extensions import db
from app.models import Course, CourseMaterial
from tests.helpers import create_course, create_user, enroll, login

COURSE_FORM = {
    "title": "New Course",
    "summary": "A short summary",
    "description": "A longer description",
    "category": "Design",
    "level": "Beginner",
    "price": "25.00",
    "duration_weeks": "6",
    "is_published": "y",
}


def _provider(app):
    return create_user(app, "provider@example.com", role="provider")


def test_provider_creates_course(app, client):
    provider_id = _provider(app)
    login(client, "provider@example.com")

    response = client.post("/provider/courses/new", data=COURSE_FORM, follow_redirects=True)
    assert b"Course created" in response.data
    assert b"Course materials" in response.data

    with app.app_context():
        course = Course.query.filter_by(provider_id=provider_id).one()
        assert course.title == "New Course"
        assert float(course.price) == 25.0
        assert course.is_published is True


def test_provider_course_form_rejects_invalid_data(app, client):
    _provider(app)
    login(client, "provider@example.com")

    response = client.post(
        "/provider/courses/new",
        data=dict(COURSE_FORM, title="x", price="-5"),
    )
    assert response.status_code == 200
    assert b"between 3 and 150" in response.data
    assert b"between 0 and 100000" in response.data
    with app.app_context():
        assert Course.query.count() == 0


def test_provider_edits_course(app, client):
    provider_id = _provider(app)
    course_id = create_course(app, provider_id, title="Old Title")
    login(client, "provider@example.com")

    response = client.post(
        f"/provider/courses/{course_id}/edit",
        data=dict(COURSE_FORM, title="Updated Title", price="40.00"),
        follow_redirects=True,
    )
    assert b"Course updated" in response.data
    with app.app_context():
        course = db.session.get(Course, course_id)
        assert course.title == "Updated Title"
        assert float(course.price) == 40.0


def test_provider_toggles_and_deletes_course(app, client):
    provider_id = _provider(app)
    course_id = create_course(app, provider_id, published=True)
    login(client, "provider@example.com")

    client.post(f"/provider/courses/{course_id}/toggle-publish")
    with app.app_context():
        assert db.session.get(Course, course_id).is_published is False

    client.post(f"/provider/courses/{course_id}/delete")
    with app.app_context():
        assert db.session.get(Course, course_id) is None


def test_provider_adds_and_validates_material(app, client):
    provider_id = _provider(app)
    course_id = create_course(app, provider_id)
    login(client, "provider@example.com")

    created = client.post(
        f"/provider/courses/{course_id}/materials/new",
        data={
            "title": "Reading",
            "kind": "text",
            "content": "Read chapter one.",
            "position": "1",
        },
        follow_redirects=True,
    )
    assert b"Material added" in created.data

    with app.app_context():
        material = CourseMaterial.query.one()
        assert material.title == "Reading"

    invalid = client.post(
        f"/provider/courses/{course_id}/materials/new",
        data={"title": "Bad link", "kind": "link", "content": "javascript:alert(1)"},
    )
    assert invalid.status_code == 200
    assert b"must start with http" in invalid.data
    with app.app_context():
        assert CourseMaterial.query.count() == 1


def test_provider_students_page(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider")
    client_id = create_user(app, "learner@example.com", role="client")
    course_id = create_course(app, provider_id, title="Design Systems")
    enroll(app, client_id, course_id)
    login(client, "provider@example.com")

    response = client.get(f"/provider/courses/{course_id}/students")
    assert response.status_code == 200
    assert b"learner@example.com" in response.data
    assert b"Design Systems" in response.data


def test_provider_dashboard_metrics(app, client):
    provider_id = _provider(app)
    client_id = create_user(app, "learner@example.com", role="client")
    course_id = create_course(app, provider_id, price="30.00")
    enroll(app, client_id, course_id, price_paid="30.00")
    login(client, "provider@example.com")

    response = client.get("/provider")
    assert response.status_code == 200
    assert b"30.00" in response.data
    assert b"Provider dashboard" in response.data
