"""Provider dashboard: course CRUD, materials, and enrolled students."""

from decimal import Decimal

from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user
from sqlalchemy import func

from .extensions import db
from .forms import CourseForm, MaterialForm
from .models import Course, CourseMaterial, Enrollment, Review
from .security import owned_course_or_404, roles_required

bp = Blueprint("provider", __name__, url_prefix="/provider")


@bp.get("")
@roles_required("provider")
def dashboard():
    courses = (
        Course.query.filter_by(provider_id=current_user.id)
        .order_by(Course.updated_at.desc())
        .all()
    )
    revenue = (
        db.session.query(func.coalesce(func.sum(Enrollment.price_paid), 0))
        .join(Course)
        .filter(Course.provider_id == current_user.id)
        .scalar()
        or Decimal("0.00")
    )
    students = (
        Enrollment.query.join(Course)
        .filter(Course.provider_id == current_user.id)
        .count()
    )
    rating = (
        db.session.query(func.avg(Review.rating))
        .join(Course)
        .filter(Course.provider_id == current_user.id)
        .scalar()
    )
    return render_template(
        "provider/dashboard.html",
        courses=courses,
        revenue=revenue,
        students=students,
        average_rating=round(float(rating), 1) if rating else 0.0,
    )


@bp.route("/courses/new", methods=["GET", "POST"])
@roles_required("provider")
def course_new():
    form = CourseForm()
    if form.validate_on_submit():
        course = Course(
            provider=current_user,
            title=form.title.data.strip(),
            summary=(form.summary.data or "").strip(),
            description=(form.description.data or "").strip(),
            category=form.category.data.strip(),
            level=form.level.data,
            price=form.price.data or Decimal("0.00"),
            duration_weeks=form.duration_weeks.data or 4,
            is_published=bool(form.is_published.data),
        )
        db.session.add(course)
        db.session.commit()
        flash("Course created. Add materials next.", "success")
        return redirect(url_for("provider.materials", course_id=course.id))
    return render_template("provider/course_form.html", form=form, course=None)


@bp.route("/courses/<int:course_id>/edit", methods=["GET", "POST"])
@roles_required("provider")
def course_edit(course_id: int):
    course = owned_course_or_404(course_id)
    form = CourseForm(obj=course)
    if form.validate_on_submit():
        course.title = form.title.data.strip()
        course.summary = (form.summary.data or "").strip()
        course.description = (form.description.data or "").strip()
        course.category = form.category.data.strip()
        course.level = form.level.data
        course.price = form.price.data or Decimal("0.00")
        course.duration_weeks = form.duration_weeks.data or 4
        course.is_published = bool(form.is_published.data)
        db.session.commit()
        flash("Course updated.", "success")
        return redirect(url_for("provider.dashboard"))
    return render_template("provider/course_form.html", form=form, course=course)


@bp.post("/courses/<int:course_id>/delete")
@roles_required("provider")
def course_delete(course_id: int):
    course = owned_course_or_404(course_id)
    title = course.title
    db.session.delete(course)
    db.session.commit()
    flash(f'Course "{title}" was deleted.', "info")
    return redirect(url_for("provider.dashboard"))


@bp.post("/courses/<int:course_id>/toggle-publish")
@roles_required("provider")
def course_toggle_publish(course_id: int):
    course = owned_course_or_404(course_id)
    course.is_published = not course.is_published
    db.session.commit()
    flash(
        "Course is now published." if course.is_published else "Course is hidden from the catalog.",
        "info",
    )
    return redirect(url_for("provider.dashboard"))


@bp.get("/courses/<int:course_id>/materials")
@roles_required("provider")
def materials(course_id: int):
    course = owned_course_or_404(course_id)
    return render_template("provider/materials.html", course=course)


@bp.route("/courses/<int:course_id>/materials/new", methods=["GET", "POST"])
@roles_required("provider")
def material_new(course_id: int):
    course = owned_course_or_404(course_id)
    form = MaterialForm()
    if form.validate_on_submit():
        db.session.add(
            CourseMaterial(
                course_id=course.id,
                title=form.title.data.strip(),
                kind=form.kind.data,
                content=form.content.data.strip(),
                position=form.position.data or 0,
            )
        )
        db.session.commit()
        flash("Material added.", "success")
        return redirect(url_for("provider.materials", course_id=course.id))
    return render_template("provider/material_form.html", form=form, course=course)


@bp.route("/materials/<int:material_id>/edit", methods=["GET", "POST"])
@roles_required("provider")
def material_edit(material_id: int):
    material = db.session.get(CourseMaterial, material_id)
    if material is None:
        abort(404)
    if material.course.provider_id != current_user.id:
        abort(403)

    form = MaterialForm(obj=material)
    form.submit.label.text = "Save material"
    if form.validate_on_submit():
        material.title = form.title.data.strip()
        material.kind = form.kind.data
        material.content = form.content.data.strip()
        material.position = form.position.data or 0
        db.session.commit()
        flash("Material updated.", "success")
        return redirect(url_for("provider.materials", course_id=material.course_id))

    return render_template(
        "provider/material_form.html", form=form, course=material.course, material=material
    )


@bp.post("/materials/<int:material_id>/delete")
@roles_required("provider")
def material_delete(material_id: int):
    material = db.session.get(CourseMaterial, material_id)
    if material is None:
        abort(404)
    if material.course.provider_id != current_user.id:
        abort(403)
    course_id = material.course_id
    db.session.delete(material)
    db.session.commit()
    flash("Material removed.", "info")
    return redirect(url_for("provider.materials", course_id=course_id))


@bp.get("/courses/<int:course_id>/students")
@roles_required("provider")
def students(course_id: int):
    course = owned_course_or_404(course_id)
    enrollments = (
        Enrollment.query.filter_by(course_id=course.id)
        .order_by(Enrollment.enrolled_at.desc())
        .all()
    )
    return render_template("provider/students.html", course=course, enrollments=enrollments)
