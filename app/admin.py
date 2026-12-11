"""Administrator area: users, courses, and aggregate reports."""

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from .extensions import db, login_manager
from .forms import AdminUserForm
from .models import ROLES, Course, Enrollment, Review, User

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.before_request
def require_admin():
    if not current_user.is_authenticated:
        return login_manager.unauthorized()
    if not current_user.is_admin:
        abort(403)


@bp.get("")
def dashboard():
    stats = {
        "users": User.query.count(),
        "clients": User.query.filter_by(role="client").count(),
        "providers": User.query.filter(User.role.in_(("provider", "skill_provider"))).count(),
        "courses": Course.query.count(),
        "enrollments": Enrollment.query.count(),
        "revenue": db.session.query(func.coalesce(func.sum(Enrollment.price_paid), 0)).scalar(),
    }
    recent_users = User.query.order_by(User.created_at.desc()).limit(5).all()
    recent_courses = Course.query.order_by(Course.created_at.desc()).limit(5).all()
    return render_template(
        "admin/dashboard.html",
        stats=stats,
        recent_users=recent_users,
        recent_courses=recent_courses,
    )


@bp.get("/users")
def users():
    query_text = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)
    query = User.query
    if query_text:
        pattern = f"%{query_text}%"
        query = query.filter(
            db.or_(User.name.ilike(pattern), User.email.ilike(pattern))
        )
    pagination = query.order_by(User.created_at.desc()).paginate(
        page=max(page, 1), per_page=15, error_out=False
    )
    return render_template(
        "admin/users.html", pagination=pagination, users=pagination.items, q=query_text
    )


@bp.route("/users/new", methods=["GET", "POST"])
def user_create():
    form = AdminUserForm()
    if form.validate_on_submit():
        user = User(
            name=form.name.data.strip(),
            email=form.email.data.strip().lower(),
            role=form.role.data,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("That email is already registered.", "danger")
        else:
            flash("User created.", "success")
            return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form)


@bp.post("/users/<int:user_id>/toggle-active")
def user_toggle_active(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    if user.id == current_user.id:
        flash("You cannot disable your own account.", "warning")
    else:
        user.is_active_user = not user.is_active_user
        db.session.commit()
        flash("Account status updated.", "info")
    return redirect(url_for("admin.users"))


@bp.post("/users/<int:user_id>/role")
def user_change_role(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    role = (request.form.get("role") or "").strip()
    if role not in ROLES:
        flash("Unknown role.", "danger")
    elif user.id == current_user.id:
        flash("You cannot change your own role.", "warning")
    else:
        user.role = role
        db.session.commit()
        flash("Role updated.", "success")
    return redirect(url_for("admin.users"))


@bp.post("/users/<int:user_id>/delete")
def user_delete(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    if user.id == current_user.id:
        flash("You cannot delete your own account.", "warning")
    else:
        db.session.delete(user)
        db.session.commit()
        flash("User deleted.", "info")
    return redirect(url_for("admin.users"))


@bp.get("/courses")
def courses():
    query_text = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)
    query = Course.query
    if query_text:
        pattern = f"%{query_text}%"
        query = query.filter(Course.title.ilike(pattern))
    pagination = query.order_by(Course.created_at.desc()).paginate(
        page=max(page, 1), per_page=15, error_out=False
    )
    return render_template(
        "admin/courses.html",
        pagination=pagination,
        courses=pagination.items,
        q=query_text,
    )


@bp.post("/courses/<int:course_id>/toggle-publish")
def course_toggle(course_id: int):
    course = db.session.get(Course, course_id)
    if course is None:
        abort(404)
    course.is_published = not course.is_published
    db.session.commit()
    flash("Course visibility updated.", "info")
    return redirect(url_for("admin.courses"))


@bp.post("/courses/<int:course_id>/delete")
def course_delete(course_id: int):
    course = db.session.get(Course, course_id)
    if course is None:
        abort(404)
    db.session.delete(course)
    db.session.commit()
    flash("Course deleted.", "info")
    return redirect(url_for("admin.courses"))


@bp.get("/reports")
def reports():
    revenue = db.session.query(
        func.coalesce(func.sum(Enrollment.price_paid), 0)
    ).scalar()

    top_courses = (
        db.session.query(Course.title, func.count(Enrollment.id).label("total"))
        .join(Enrollment, Enrollment.course_id == Course.id)
        .group_by(Course.id, Course.title)
        .order_by(func.count(Enrollment.id).desc())
        .limit(5)
        .all()
    )
    ratings = (
        db.session.query(Review.rating, func.count(Review.id))
        .group_by(Review.rating)
        .order_by(Review.rating.asc())
        .all()
    )
    categories = (
        db.session.query(Course.category, func.count(Course.id))
        .group_by(Course.category)
        .order_by(func.count(Course.id).desc())
        .limit(6)
        .all()
    )

    return render_template(
        "admin/reports.html",
        revenue=revenue,
        top_courses=top_courses,
        ratings=ratings,
        categories=categories,
        chart={
            "courses": [row[0] for row in top_courses],
            "enrollments": [row[1] for row in top_courses],
            "ratings": [row[0] for row in ratings],
            "rating_counts": [row[1] for row in ratings],
        },
    )
