"""Public catalog: home, search, course details, public provider profiles."""

from flask import Blueprint, abort, current_app, render_template, request
from flask_login import current_user
from sqlalchemy import func, or_

from .extensions import db
from .forms import ReviewForm
from .models import Course, Enrollment, Review, User, Wishlist
from .security import is_enrolled

bp = Blueprint("main", __name__)


@bp.get("/")
def index():
    featured = (
        Course.query.filter_by(is_published=True)
        .order_by(Course.created_at.desc())
        .limit(6)
        .all()
    )
    stats = {
        "courses": Course.query.filter_by(is_published=True).count(),
        "providers": User.query.filter(User.role.in_(("provider", "skill_provider"))).count(),
        "learners": User.query.filter_by(role="client").count(),
        "enrollments": Enrollment.query.count(),
    }
    return render_template("main/index.html", courses=featured, stats=stats)


@bp.get("/courses")
def courses():
    query_text = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    level = request.args.get("level", "").strip()
    max_price = request.args.get("max_price", type=float)
    sort = request.args.get("sort", "newest")

    query = Course.query.filter_by(is_published=True)
    if query_text:
        pattern = f"%{query_text}%"
        query = query.filter(
            or_(
                Course.title.ilike(pattern),
                Course.summary.ilike(pattern),
                Course.description.ilike(pattern),
                Course.category.ilike(pattern),
            )
        )
    if category:
        query = query.filter(Course.category == category)
    if level:
        query = query.filter(Course.level == level)
    if max_price is not None:
        query = query.filter(Course.price <= max_price)

    if sort == "price_low":
        query = query.order_by(Course.price.asc(), Course.created_at.desc())
    elif sort == "price_high":
        query = query.order_by(Course.price.desc(), Course.created_at.desc())
    else:
        query = query.order_by(Course.created_at.desc())

    page = request.args.get("page", 1, type=int)
    pagination = query.paginate(
        page=max(page, 1),
        per_page=current_app.config["ITEMS_PER_PAGE"],
        error_out=False,
    )

    categories = [
        row[0]
        for row in db.session.query(Course.category)
        .filter(Course.is_published.is_(True))
        .distinct()
        .order_by(Course.category.asc())
        .all()
    ]

    return render_template(
        "main/courses.html",
        pagination=pagination,
        courses=pagination.items,
        categories=categories,
        q=query_text,
        selected_category=category,
        selected_level=level,
        max_price=max_price,
        sort=sort,
    )


@bp.get("/courses/<int:course_id>")
def course_detail(course_id: int):
    course = db.session.get(Course, course_id)
    if course is None:
        abort(404)

    is_owner = current_user.is_authenticated and current_user.id == course.provider_id
    is_admin = current_user.is_authenticated and current_user.is_admin
    if not course.is_published and not (is_owner or is_admin):
        abort(404)

    enrolled = current_user.is_authenticated and is_enrolled(course.id)
    in_wishlist = (
        current_user.is_authenticated
        and current_user.is_client
        and Wishlist.query.filter_by(
            client_id=current_user.id, course_id=course.id
        ).first()
        is not None
    )
    reviews = (
        Review.query.filter_by(course_id=course.id)
        .order_by(Review.created_at.desc())
        .all()
    )
    related = (
        Course.query.filter(
            Course.is_published.is_(True),
            Course.category == course.category,
            Course.id != course.id,
        )
        .order_by(Course.created_at.desc())
        .limit(3)
        .all()
    )

    return render_template(
        "main/course_detail.html",
        course=course,
        enrolled=enrolled,
        in_wishlist=in_wishlist,
        reviews=reviews,
        related=related,
        review_form=ReviewForm(),
        is_owner=is_owner,
    )


@bp.get("/providers/<int:user_id>")
def provider_profile(user_id: int):
    provider = db.session.get(User, user_id)
    if provider is None or not provider.is_provider:
        abort(404)

    published = (
        Course.query.filter_by(provider_id=provider.id, is_published=True)
        .order_by(Course.created_at.desc())
        .all()
    )
    rating = (
        db.session.query(func.avg(Review.rating))
        .join(Course)
        .filter(Course.provider_id == provider.id)
        .scalar()
    )
    return render_template(
        "main/provider_profile.html",
        provider=provider,
        courses=published,
        average_rating=round(float(rating), 1) if rating else 0.0,
    )
