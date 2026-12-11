"""CSRF protection must be on outside the test configuration."""

from tests.helpers import PASSWORD, create_user

FORM = {
    "name": "CSRF Tester",
    "email": "csrf@example.com",
    "password": "StrongPass123!",
    "confirm_password": "StrongPass123!",
    "role": "client",
}


def test_csrf_token_is_rendered(app, client):
    app.config["WTF_CSRF_ENABLED"] = True
    page = client.get("/register")
    assert page.status_code == 200
    assert b'name="csrf_token"' in page.data


def test_post_without_csrf_token_is_rejected(app, client):
    app.config["WTF_CSRF_ENABLED"] = True
    response = client.post("/register", data=FORM)
    assert response.status_code == 400


def test_post_with_csrf_token_is_accepted(app, client):
    app.config["WTF_CSRF_ENABLED"] = True
    page = client.get("/register").get_data(as_text=True)
    start = page.index('name="csrf_token"')
    fragment = page[start:]
    token = fragment.split('value="', 1)[1].split('"', 1)[0]

    response = client.post("/register", data=dict(FORM, csrf_token=token), follow_redirects=True)
    assert response.status_code == 200
    assert b"account was created" in response.data
