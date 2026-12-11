"""Course-scoped messaging: inbox, thread view, REST send, and Socket.IO."""

from datetime import datetime

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    url_for,
)
from flask_login import current_user, login_required
from flask_socketio import emit, join_room
from sqlalchemy import and_, or_
from werkzeug.exceptions import HTTPException

from .extensions import db, socketio
from .forms import MessageForm
from .models import Course, Enrollment, Message, User, utcnow

bp = Blueprint("chat", __name__)
MAX_MESSAGE_LENGTH = 2000


def _resolve_thread(course_id: int, other_user_id: int) -> tuple[Course, User]:
    """Return (course, client) only when the current user belongs to the thread.

    A thread always pairs a course's provider with one enrolled client. The
    provider may message any enrolled client; a client may only message the
    provider of a course they are enrolled in.
    """
    course = db.session.get(Course, course_id)
    if course is None:
        abort(404)
    if current_user.is_admin:
        abort(403)

    other = db.session.get(User, other_user_id)
    if other is None:
        abort(404)

    if current_user.id == course.provider_id:
        enrollment = Enrollment.query.filter_by(
            course_id=course.id, client_id=other.id
        ).first()
        if enrollment is None:
            abort(403)
        return course, other

    enrollment = Enrollment.query.filter_by(
        course_id=course.id, client_id=current_user.id
    ).first()
    if enrollment is None or other.id != course.provider_id:
        abort(403)
    return course, current_user


def _room(course_id: int, client_id: int) -> str:
    return f"thread:{course_id}:{client_id}"


def _conversation_messages(course_id: int, user_id: int, other_id: int):
    return Message.query.filter(
        Message.course_id == course_id,
        or_(
            and_(Message.sender_id == user_id, Message.recipient_id == other_id),
            and_(Message.sender_id == other_id, Message.recipient_id == user_id),
        ),
    )


def _threads_for(user: User):
    pairs: list[tuple[Course, User]] = []
    if user.is_client:
        pairs = [
            (enrollment.course, user)
            for enrollment in Enrollment.query.filter_by(client_id=user.id).all()
            if enrollment.course is not None
        ]
    else:
        pairs = [
            (course, enrollment.client)
            for course in Course.query.filter_by(provider_id=user.id).all()
            for enrollment in course.enrollments
            if enrollment.client is not None
        ]

    threads = []
    seen = set()
    for course, client in pairs:
        key = (course.id, client.id)
        if key in seen or course.provider_id == client.id:
            continue
        seen.add(key)
        other = course.provider if user.id == client.id else client
        last = (
            _conversation_messages(course.id, user.id, other.id)
            .order_by(Message.created_at.desc())
            .first()
        )
        unread = _conversation_messages(course.id, user.id, other.id).filter(
            Message.sender_id == other.id, Message.read_at.is_(None)
        ).count()
        threads.append(
            {
                "course": course,
                "other": other,
                "client": client,
                "last": last,
                "unread": unread,
            }
        )

    threads.sort(
        key=lambda item: item["last"].created_at if item["last"] else datetime.min,
        reverse=True,
    )
    return threads


@bp.get("/messages")
@login_required
def inbox():
    if current_user.is_admin:
        abort(403)
    return render_template("chat/inbox.html", threads=_threads_for(current_user))


@bp.get("/messages/<int:course_id>/<int:other_id>")
@login_required
def thread(course_id: int, other_id: int):
    course, client = _resolve_thread(course_id, other_id)
    other = course.provider if current_user.id == client.id else client

    messages = (
        _conversation_messages(course.id, current_user.id, other.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    # Reading a thread marks incoming messages as read.
    Message.query.filter_by(
        course_id=course.id,
        sender_id=other.id,
        recipient_id=current_user.id,
        read_at=None,
    ).update({"read_at": utcnow()}, synchronize_session=False)
    db.session.commit()

    return render_template(
        "chat/thread.html",
        course=course,
        other=other,
        messages=messages,
        form=MessageForm(),
        client_id=client.id,
    )


@bp.post("/messages/<int:course_id>/<int:other_id>")
@login_required
def send_message(course_id: int, other_id: int):
    course, client = _resolve_thread(course_id, other_id)
    other = course.provider if current_user.id == client.id else client

    form = MessageForm()
    if form.validate_on_submit():
        body = form.body.data.strip()
        db.session.add(
            Message(
                course_id=course.id,
                sender_id=current_user.id,
                recipient_id=other.id,
                body=body,
            )
        )
        db.session.commit()
        return redirect(
            url_for("chat.thread", course_id=course.id, other_id=other.id)
        )

    flash("Messages must be between 1 and 2000 characters.", "danger")
    return redirect(url_for("chat.thread", course_id=course.id, other_id=other.id))


# --------------------------------------------------------------------------- #
# Socket.IO
# --------------------------------------------------------------------------- #
@socketio.on("connect")
def handle_connect(auth=None):
    if not current_user.is_authenticated:
        return False
    return True


@socketio.on("join_thread")
def handle_join(data):
    try:
        course_id = int(data.get("course_id"))
        other_id = int(data.get("other_user_id"))
        course, client = _resolve_thread(course_id, other_id)
    except (HTTPException, TypeError, ValueError):
        return {"ok": False, "error": "You cannot access this conversation."}

    join_room(_room(course.id, client.id))
    return {"ok": True}


@socketio.on("send_message")
def handle_socket_message(data):
    if not current_user.is_authenticated:
        return {"ok": False, "error": "Authentication required."}

    body = (data.get("body") or "").strip()
    if not body or len(body) > MAX_MESSAGE_LENGTH:
        return {"ok": False, "error": "Messages must be 1-2000 characters."}

    try:
        course_id = int(data.get("course_id"))
        other_id = int(data.get("other_user_id"))
        course, client = _resolve_thread(course_id, other_id)
    except (HTTPException, TypeError, ValueError):
        return {"ok": False, "error": "You cannot post to this conversation."}

    recipient = course.provider if current_user.id == client.id else client
    message = Message(
        course_id=course.id,
        sender_id=current_user.id,
        recipient_id=recipient.id,
        body=body,
    )
    db.session.add(message)
    db.session.commit()

    payload = {
        "id": message.id,
        "sender_id": current_user.id,
        "sender_name": current_user.name,
        "body": message.body,
        "created_at": message.created_at.strftime("%Y-%m-%d %H:%M"),
    }
    emit("new_message", payload, to=_room(course.id, client.id))
    return {"ok": True, "message": payload}
