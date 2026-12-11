"""Public catalog, search, and course detail pages."""

from tests.helpers import create_course, create_material, create_user


def test_home_page_renders(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider")
    create_course(app, provider_id, title="Visible Course")
    response = client.get("/")
    assert response.status_code == 200
    assert b"Visible Course" in response.data
    assert b"SkillShare" in response.data


def test_catalog_hides_unpublished_courses(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider")
    create_course(app, provider_id, title="Published Course")
    create_course(app, provider_id, title="Hidden Course", published=False)

    response = client.get("/courses")
    assert b"Published Course" in response.data
    assert b"Hidden Course" not in response.data


def test_catalog_search_matches_title_and_category(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider")
    create_course(app, provider_id, title="Python APIs", category="Programming")
    create_course(app, provider_id, title="Watercolour Basics", category="Art")

    response = client.get("/courses?q=python")
    assert b"Python APIs" in response.data
    assert b"Watercolour Basics" not in response.data

    response = client.get("/courses?category=Art")
    assert b"Watercolour Basics" in response.data
    assert b"Python APIs" not in response.data


def test_catalog_filters_by_level_and_price(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider")
    create_course(app, provider_id, title="Cheap Beginner", price="5.00", level="Beginner")
    create_course(app, provider_id, title="Expensive Advanced", price="500.00", level="Advanced")

    response = client.get("/courses?level=Beginner")
    assert b"Cheap Beginner" in response.data
    assert b"Expensive Advanced" not in response.data

    response = client.get("/courses?max_price=10")
    assert b"Cheap Beginner" in response.data
    assert b"Expensive Advanced" not in response.data


def test_catalog_price_sorting(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider")
    create_course(app, provider_id, title="Lower Priced", price="10.00")
    create_course(app, provider_id, title="Higher Priced", price="90.00")

    response = client.get("/courses?sort=price_low")
    body = response.data.decode()
    assert body.index("Lower Priced") < body.index("Higher Priced")


def test_course_detail_404_for_unknown_course(client):
    assert client.get("/courses/9999").status_code == 404


def test_unpublished_course_detail_permissions(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider")
    course_id = create_course(app, provider_id, title="Draft Course", published=False)

    assert client.get(f"/courses/{course_id}").status_code == 404

    from tests.helpers import login

    login(client, "provider@example.com")
    response = client.get(f"/courses/{course_id}")
    assert response.status_code == 200
    assert b"unpublished" in response.data.lower()


def test_course_detail_shows_materials_locked_for_guests(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider")
    course_id = create_course(app, provider_id)
    create_material(app, course_id, title="Secret Handout")

    response = client.get(f"/courses/{course_id}")
    assert b"Secret Handout" in response.data
    assert b"Enroll to unlock" in response.data


def test_provider_public_profile(app, client):
    provider_id = create_user(app, "provider@example.com", role="provider", bio="Designer")
    create_course(app, provider_id, title="Design 101")

    response = client.get(f"/providers/{provider_id}")
    assert response.status_code == 200
    assert b"Design 101" in response.data
    assert b"Designer" in response.data


def test_client_has_no_public_provider_profile(app, client):
    client_id = create_user(app, "learner@example.com", role="client")
    assert client.get(f"/providers/{client_id}").status_code == 404


def test_healthcheck(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_security_headers_present(client):
    response = client.get("/")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "Referrer-Policy" in response.headers
