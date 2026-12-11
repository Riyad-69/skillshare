"""Client journeys: enrollment, materials, wishlist, and reviews."""

from app.extensions import db
from app.models import Enrollment, MaterialAccess, Review, Wishlist
from tests.helpers import (
    add_review,
    create_course,
    create_material,
    create_user,
    enroll,
    login,
)


def _setup(app, published=True):
    provider_id = create_user(app, "provider@example.com", role="provider")
    client_id = create_user(app, "learner@example.com", role="client")
    course_id = create_course(app, provider_id, title="Design Systems", published=published)
    return provider_id, client_id, course_id


def test_enroll_records_purchase_and_shows_dashboard(app, client):
    _, client_id, course_id = _setup(app)
    login(client, "learner@example.com")

    response = client.post(f"/dashboard/enroll/{course_id}", follow_redirects=True)
    assert b"Enrolled in" in response.data

    with app.app_context():
        enrollment = Enrollment.query.filter_by(client_id=client_id, course_id=course_id).one()
        assert float(enrollment.price_paid) == 10.0

    dashboard = client.get("/dashboard")
    assert b"Design Systems" in dashboard.data
    assert b"Continue learning" in dashboard.data


def test_duplicate_enrollment_is_rejected(app, client):
    _, client_id, course_id = _setup(app)
    enroll(app, client_id, course_id)
    login(client, "learner@example.com")

    response = client.post(f"/dashboard/enroll/{course_id}", follow_redirects=True)
    assert b"already enrolled" in response.data
    with app.app_context():
        assert Enrollment.query.filter_by(client_id=client_id, course_id=course_id).count() == 1


def test_cannot_enroll_in_unpublished_course(app, client):
    _, _, course_id = _setup(app, published=False)
    login(client, "learner@example.com")
    assert client.post(f"/dashboard/enroll/{course_id}").status_code == 404


def test_provider_cannot_enroll(app, client):
    _, _, course_id = _setup(app)
    login(client, "provider@example.com")
    assert client.post(f"/dashboard/enroll/{course_id}").status_code == 403


def test_materials_require_enrollment(app, client):
    _, _, course_id = _setup(app)
    create_user(app, "other@example.com", role="client")
    login(client, "other@example.com")
    assert client.get(f"/dashboard/courses/{course_id}/materials").status_code == 403


def test_enrolled_client_can_view_materials_page(app, client):
    _, client_id, course_id = _setup(app)
    enroll(app, client_id, course_id)
    create_material(app, course_id, title="Reading list")
    login(client, "learner@example.com")

    response = client.get(f"/dashboard/courses/{course_id}/materials")
    assert response.status_code == 200
    assert b"Reading list" in response.data
    assert b"0 of 3 views used" in response.data


def test_text_material_view_counter_and_limit(app, client):
    _, client_id, course_id = _setup(app)
    enroll(app, client_id, course_id)
    material_id = create_material(app, course_id, kind="text", content="Deep dive")
    login(client, "learner@example.com")

    first = client.get(f"/dashboard/materials/{material_id}")
    assert first.status_code == 200
    assert b"Deep dive" in first.data
    assert b"2 of 3 views remaining" in first.data

    assert client.get(f"/dashboard/materials/{material_id}").status_code == 200
    assert client.get(f"/dashboard/materials/{material_id}").status_code == 200
    blocked = client.get(f"/dashboard/materials/{material_id}")
    assert blocked.status_code == 403
    assert b"View limit reached" in blocked.data

    with app.app_context():
        record = MaterialAccess.query.filter_by(
            material_id=material_id, client_id=client_id
        ).one()
        assert record.access_count == 3


def test_link_material_redirects_after_counting(app, client):
    _, client_id, course_id = _setup(app)
    enroll(app, client_id, course_id)
    material_id = create_material(
        app, course_id, kind="link", content="https://example.com/handout"
    )
    login(client, "learner@example.com")

    response = client.get(f"/dashboard/materials/{material_id}")
    assert response.status_code == 302
    assert response.headers["Location"] == "https://example.com/handout"

    with app.app_context():
        record = MaterialAccess.query.filter_by(
            material_id=material_id, client_id=client_id
        ).one()
        assert record.access_count == 1


def test_material_access_hidden_from_enrolled_other_course(app, client):
    provider_id, client_id, course_id = _setup(app)
    other_course = create_course(app, provider_id, title="Other Course")
    material_id = create_material(app, other_course)
    enroll(app, client_id, course_id)
    login(client, "learner@example.com")

    assert client.get(f"/dashboard/materials/{material_id}").status_code == 403


def test_wishlist_toggle(app, client):
    _, client_id, course_id = _setup(app)
    login(client, "learner@example.com")

    response = client.post(f"/dashboard/wishlist/{course_id}/toggle", follow_redirects=True)
    assert b"Saved to your wishlist" in response.data
    with app.app_context():
        assert Wishlist.query.filter_by(client_id=client_id, course_id=course_id).count() == 1

    page = client.get("/dashboard/wishlist")
    assert b"Design Systems" in page.data

    response = client.post(f"/dashboard/wishlist/{course_id}/toggle", follow_redirects=True)
    assert b"Removed from your wishlist" in response.data
    with app.app_context():
        assert Wishlist.query.filter_by(client_id=client_id, course_id=course_id).count() == 0


def test_review_requires_enrollment(app, client):
    _, _, course_id = _setup(app)
    login(client, "learner@example.com")
    assert client.get(f"/dashboard/courses/{course_id}/review").status_code == 403


def test_review_create_and_update(app, client):
    _, client_id, course_id = _setup(app)
    enroll(app, client_id, course_id)
    login(client, "learner@example.com")

    first = client.post(
        f"/dashboard/courses/{course_id}/review",
        data={"rating": "5", "comment": "Excellent"},
        follow_redirects=True,
    )
    assert b"Thanks for sharing" in first.data

    with app.app_context():
        review = Review.query.filter_by(client_id=client_id, course_id=course_id).one()
        assert review.rating == 5

    client.post(
        f"/dashboard/courses/{course_id}/review",
        data={"rating": "3", "comment": "Revised"},
        follow_redirects=True,
    )
    with app.app_context():
        reviews = Review.query.filter_by(client_id=client_id, course_id=course_id).all()
        assert len(reviews) == 1
        assert reviews[0].rating == 3
        assert reviews[0].comment == "Revised"


def test_course_detail_shows_enrolled_actions(app, client):
    _, client_id, course_id = _setup(app)
    enroll(app, client_id, course_id)
    add_review(app, client_id, course_id, rating=4, comment="Solid")
    login(client, "learner@example.com")

    response = client.get(f"/courses/{course_id}")
    assert b"Continue learning" in response.data
    assert b"Message instructor" in response.data
    assert b"Solid" in response.data


def test_my_courses_page_lists_enrollment(app, client):
    _, client_id, course_id = _setup(app)
    enroll(app, client_id, course_id)
    login(client, "learner@example.com")

    response = client.get("/dashboard/courses")
    assert response.status_code == 200
    assert b"Design Systems" in response.data
