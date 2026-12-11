"""Course-scoped messaging over HTTP and Socket.IO."""

from app.extensions import db, socketio
from app.models import Message
from tests.helpers import create_course, create_user, enroll, login


def _chat_setup(app):
    provider_id = create_user(app, "provider@example.com", role="provider")
    client_id = create_user(app, "learner@example.com", role="client")
    course_id = create_course(app, provider_id, title="Chat Course")
    enroll(app, client_id, course_id)
    return provider_id, client_id, course_id


def test_inbox_requires_login(client):
    assert client.get("/messages").status_code == 302


def test_client_inbox_lists_enrolled_thread(app, client):
    _, _, course_id = _chat_setup(app)
    login(client, "learner@example.com")
    response = client.get("/messages")
    assert response.status_code == 200
    assert b"Chat Course" in response.data
    assert b"provider" in response.data.lower()


def test_client_can_send_message_to_provider(app, client):
    provider_id, client_id, course_id = _chat_setup(app)
    login(client, "learner@example.com")

    response = client.post(
        f"/messages/{course_id}/{provider_id}",
        data={"body": "Hello, when does the course start?"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Hello, when does the course start?" in response.data

    with app.app_context():
        message = Message.query.one()
        assert message.sender_id == client_id
        assert message.recipient_id == provider_id
        assert message.read_at is None


def test_opening_thread_marks_messages_read(app, client):
    provider_id, client_id, course_id = _chat_setup(app)
    with app.app_context():
        db.session.add(
            Message(
                course_id=course_id,
                sender_id=provider_id,
                recipient_id=client_id,
                body="Welcome!",
            )
        )
        db.session.commit()

    login(client, "learner@example.com")
    response = client.get(f"/messages/{course_id}/{provider_id}")
    assert b"Welcome!" in response.data

    with app.app_context():
        assert Message.query.one().read_at is not None


def test_provider_can_send_to_enrolled_client(app, client):
    provider_id, client_id, course_id = _chat_setup(app)
    login(client, "provider@example.com")

    client.post(
        f"/messages/{course_id}/{client_id}",
        data={"body": "Here is your feedback."},
        follow_redirects=True,
    )
    with app.app_context():
        message = Message.query.one()
        assert message.sender_id == provider_id
        assert message.recipient_id == client_id


def test_client_cannot_message_provider_of_another_course(app, client):
    provider_id, _, _ = _chat_setup(app)
    other_course = create_course(app, provider_id, title="Not Enrolled")
    login(client, "learner@example.com")

    assert client.get(f"/messages/{other_course}/{provider_id}").status_code == 403
    assert (
        client.post(
            f"/messages/{other_course}/{provider_id}", data={"body": "Sneaky"}
        ).status_code
        == 403
    )


def test_client_cannot_spoof_recipient(app, client):
    _, _, course_id = _chat_setup(app)
    other_client = create_user(app, "other@example.com", role="client")
    login(client, "learner@example.com")

    assert client.get(f"/messages/{course_id}/{other_client}").status_code == 403


def test_admin_has_no_messaging_inbox(app, client):
    create_user(app, "admin@example.com", role="admin")
    login(client, "admin@example.com")
    assert client.get("/messages").status_code == 403


def test_socket_rejects_anonymous_connections(app):
    sio = socketio.test_client(app)
    assert sio.is_connected() is False


def test_socket_delivers_authenticated_message(app, client):
    provider_id, client_id, course_id = _chat_setup(app)
    login(client, "learner@example.com")

    sio = socketio.test_client(app, flask_test_client=client)
    assert sio.is_connected() is True

    joined = sio.emit(
        "join_thread", {"course_id": course_id, "other_user_id": provider_id}, callback=True
    )
    assert joined["ok"] is True

    ack = sio.emit(
        "send_message",
        {"course_id": course_id, "other_user_id": provider_id, "body": "Live hello"},
        callback=True,
    )
    assert ack["ok"] is True

    received = sio.get_received()
    assert any(event["name"] == "new_message" for event in received)
    with app.app_context():
        assert Message.query.one().body == "Live hello"


def test_socket_validates_message_length(app, client):
    provider_id, _, course_id = _chat_setup(app)
    login(client, "learner@example.com")
    sio = socketio.test_client(app, flask_test_client=client)

    ack = sio.emit(
        "send_message",
        {"course_id": course_id, "other_user_id": provider_id, "body": "x" * 2001},
        callback=True,
    )
    assert ack["ok"] is False


def test_socket_blocks_non_member(app, client):
    provider_id, _, _ = _chat_setup(app)
    other_course = create_course(app, provider_id, title="Hidden")
    login(client, "learner@example.com")
    sio = socketio.test_client(app, flask_test_client=client)

    ack = sio.emit(
        "join_thread",
        {"course_id": other_course, "other_user_id": provider_id},
        callback=True,
    )
    assert ack["ok"] is False
