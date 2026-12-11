"""Client dashboard, enrollment, wishlist, reviews, and material access."""

from decimal import Decimal

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    url_for,
)
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from .extensions import db
from .forms import ReviewForm
from .models import (
    Course,
    CourseMaterial,
    Enrollment,
    MaterialAccess,
    Review,
    Wishlist,
    utcnow,
)
from .security import is_enrolled, roles_required

bp = Blueprint("client", __name__, url_prefix="/dashboard")


@bp.get("")
@roles_required("client")
def dashboard():
    enrollments = (
        Enrollment.query.filter_by(client_id=current_user.id)
        .order_by(Enrollment.enrolled_at.desc())
        .all()
    )
    enrolled_ids = [enrollment.course_id for enrollment in enrollments]
    recommendation_query = Course.query.filter(Course.is_published.is_(True))
    if enrolled_ids:
        recommendation_query = recommendation_query.filter(~Course.id.in_(enrolled_ids))
    recommendations = (
        recommendation_query.order_by(Course.created_at.desc()).limit(3).all()
    )
    wishlist_count = Wishlist.query.filter_by(client_id=current_user.id).count()
    return render_template(
        "client/dashboard.html",
        enrollments=enrollments,
        recommendations=recommendations,
        wishlist_count=wishlist_count,
    )


@bp.post("/enroll/<int:course_id>")
@roles_required("client")
def enroll(course_id: int):
    course = db.session.get(Course, course_id)
    if course is None:
        abort(404)
    if not course.is_published:
        abort(404)

    existing = Enrollment.query.filter_by(
        client_id=current_user.id, course_id=course.id
    ).first()
    if existing:
        flash("You are already enrolled in this course.", "info")
        return redirect(url_for("main.course_detail", course_id=course.id))

    enrollment = Enrollment(
        client_id=current_user.id,
        course_id=course.id,
        price_paid=course.price or Decimal("0.00"),
    )
    db.session.add(enrollment)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("You are already enrolled in this course.", "info")
    else:
        # There is no payment gateway: enrollment records the list price only.
        flash(f'Enrolled in "{course.title}". This demo checkout records no real payment.', "success")
    return redirect(url_for("main.course_detail", course_id=course.id))


@bp.get("/courses")
@roles_required("client")
def my_courses():
    enrollments = (
        Enrollment.query.filter_by(client_id=current_user.id)
        .order_by(Enrollment.enrolled_at.desc())
        .all()
    )
    return render_template("client/my_courses.html", enrollments=enrollments)


@bp.get("/courses/<int:course_id>/materials")
@roles_required("client")
def course_materials(course_id: int):
    course = db.session.get(Course, course_id)
    if course is None or not is_enrolled(course.id):
        abort(403)

    usage = {
        record.material_id: record.access_count
        for record in MaterialAccess.query.join(CourseMaterial).filter(
            CourseMaterial.course_id == course.id,
            MaterialAccess.client_id == current_user.id,
        )
    }
    return render_template(
        "client/materials.html",
        course=course,
        usage=usage,
        limit=current_app.config["MATERIAL_ACCESS_LIMIT"],
    )


@bp.get("/materials/<int:material_id>")
@roles_required("client")
def open_material(material_id: int):
    material = db.session.get(CourseMaterial, material_id)
    if material is None:
        abort(404)
    if not is_enrolled(material.course_id):
        abort(403)

    limit = current_app.config["MATERIAL_ACCESS_LIMIT"]
    record = MaterialAccess.query.filter_by(
        material_id=material.id, client_id=current_user.id
    ).first()
    if record is None:
        record = MaterialAccess(
            material_id=material.id, client_id=current_user.id, access_count=0
        )
        db.session.add(record)
        db.session.flush()

    if record.access_count >= limit:
        return render_template(
            "client/access_limit.html", material=material, limit=limit
        ), 403

    record.access_count += 1
    record.last_accessed_at = utcnow()
    db.session.commit()

    if material.kind == "link":
        return redirect(material.content)
    return render_template(
        "client/material.html",
        material=material,
        remaining=max(limit - record.access_count, 0),
    )


@bp.get("/wishlist")
@roles_required("client")
def wishlist():
    entries = (
        Wishlist.query.filter_by(client_id=current_user.id)
        .order_by(Wishlist.created_at.desc())
        .all()
    )
    return render_template("client/wishlist.html", entries=entries)


@bp.post("/wishlist/<int:course_id>/toggle")
@roles_required("client")
def toggle_wishlist(course_id: int):
    course = db.session.get(Course, course_id)
    if course is None or not course.is_published:
        abort(404)

    entry = Wishlist.query.filter_by(
        client_id=current_user.id, course_id=course.id
    ).first()
    if entry:
        db.session.delete(entry)
        db.session.commit()
        flash("Removed from your wishlist.", "info")
    else:
        db.session.add(Wishlist(client_id=current_user.id, course_id=course.id))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
        flash("Saved to your wishlist.", "success")
    return redirect(url_for("main.course_detail", course_id=course.id))


@bp.route("/courses/<int:course_id>/review", methods=["GET", "POST"])
@roles_required("client")
def review(course_id: int):
    course = db.session.get(Course, course_id)
    if course is None or not is_enrolled(course.id):
        abort(403)

    existing = Review.query.filter_by(
        client_id=current_user.id, course_id=course.id
    ).first()
    form = ReviewForm(obj=existing)
    if form.validate_on_submit():
        if existing:
            existing.rating = form.rating.data
            existing.comment = (form.comment.data or "").strip()
        else:
            db.session.add(
                Review(
                    client_id=current_user.id,
                    course_id=course.id,
                    rating=form.rating.data,
                    comment=(form.comment.data or "").strip(),
                )
            )
        db.session.commit()
        flash("Thanks for sharing your review.", "success")
        return redirect(url_for("main.course_detail", course_id=course.id))

    return render_template(
        "client/review_form.html", course=course, form=form, existing=existing
    )
