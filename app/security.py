"""Authorization helpers shared by views and socket handlers."""

from functools import wraps

from flask import abort, request
from flask_login import current_user
from urllib.parse import urljoin, urlparse

from .extensions import db, login_manager
from .models import Course, Enrollment


def roles_required(*roles: str):
    """Require an authenticated user with one of the given roles."""

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                return login_manager.unauthorized()
            if current_user.role not in roles and not (
                "provider" in roles and current_user.is_provider
            ):
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def dashboard_endpoint(user) -> str:
    """Where a signed-in user belongs after login."""
    if user.is_admin:
        return "admin.dashboard"
    if user.is_provider:
        return "provider.dashboard"
    return "client.dashboard"


def owned_course_or_404(course_id: int) -> Course:
    """Load a course the current provider owns, or fail closed."""
    course = db.session.get(Course, course_id)
    if course is None:
        abort(404)
    if course.provider_id != current_user.id:
        abort(403)
    return course


def is_enrolled(course_id: int, client_id: int | None = None) -> bool:
    client_id = client_id or getattr(current_user, "id", None)
    if not client_id:
        return False
    return (
        db.session.query(Enrollment.id)
        .filter_by(course_id=course_id, client_id=client_id)
        .first()
        is not None
    )


def safe_next_url(target: str | None) -> str | None:
    """Only allow redirects back to this host (prevents open redirects)."""
    if not target:
        return None
    reference = urlparse(request.host_url)
    candidate = urlparse(urljoin(request.host_url, target))
    if candidate.scheme in ("http", "https") and reference.netloc == candidate.netloc:
        path = candidate.path or "/"
        return path + (f"?{candidate.query}" if candidate.query else "")
    return None
