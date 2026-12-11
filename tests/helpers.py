"""Small object factories used by the tests.

They return primary keys rather than ORM instances so tests never hold on to
objects that become detached when a request context ends.
"""

from decimal import Decimal

from app.extensions import db
from app.models import Course, CourseMaterial, Enrollment, Review, User, Wishlist

PASSWORD = "Password123!"


def create_user(app, email, role="client", password=PASSWORD, password_hash=None, **kwargs):
    with app.app_context():
        user = User(
            name=kwargs.pop("name", email.split("@")[0].replace(".", " ").title()),
            email=email,
            role=role,
            **kwargs,
        )
        if password_hash is not None:
            user.password_hash = password_hash
        else:
            user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user.id


def create_course(
    app,
    provider_id,
    title="Test Course",
    published=True,
    price="10.00",
    category="General",
    **kwargs,
):
    with app.app_context():
        course = Course(
            provider_id=provider_id,
            title=title,
            category=category,
            price=Decimal(price),
            is_published=published,
            **kwargs,
        )
        db.session.add(course)
        db.session.commit()
        return course.id


def create_material(app, course_id, kind="text", content="Lesson body", title="Lesson 1", position=1):
    with app.app_context():
        material = CourseMaterial(
            course_id=course_id, kind=kind, content=content, title=title, position=position
        )
        db.session.add(material)
        db.session.commit()
        return material.id


def enroll(app, client_id, course_id, price_paid="10.00"):
    with app.app_context():
        enrollment = Enrollment(
            client_id=client_id, course_id=course_id, price_paid=Decimal(price_paid)
        )
        db.session.add(enrollment)
        db.session.commit()
        return enrollment.id


def add_review(app, client_id, course_id, rating=5, comment=""):
    with app.app_context():
        review = Review(client_id=client_id, course_id=course_id, rating=rating, comment=comment)
        db.session.add(review)
        db.session.commit()
        return review.id


def add_wishlist(app, client_id, course_id):
    with app.app_context():
        entry = Wishlist(client_id=client_id, course_id=course_id)
        db.session.add(entry)
        db.session.commit()
        return entry.id


def login(client, email, password=PASSWORD, follow_redirects=True):
    return client.post(
        "/login",
        data={"email": email, "password": password},
        follow_redirects=follow_redirects,
    )
