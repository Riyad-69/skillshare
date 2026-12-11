"""Database models.

The schema is intentionally small and explicit. Every relationship that can
leak data (courses, materials, enrollments, messages) has an ownership or
participant rule enforced in the route/socket layer as well as by foreign keys.
"""

import hmac
from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

ROLES = ("client", "provider", "admin")
COURSE_LEVELS = ("Beginner", "Intermediate", "Advanced")
MATERIAL_KINDS = ("link", "text")
_HASH_PREFIXES = ("scrypt:", "pbkdf2:", "argon2")


def utcnow() -> datetime:
    """Naive UTC timestamp, which behaves identically on SQLite and MySQL."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def password_is_hashed(value: str | None) -> bool:
    return bool(value) and value.startswith(_HASH_PREFIXES)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    # The column is wide enough for scrypt/argon2 hashes and for legacy plaintext.
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="client", index=True)
    phone = db.Column(db.String(30))
    address = db.Column(db.String(255))
    bio = db.Column(db.Text)
    is_active_user = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    courses = db.relationship(
        "Course",
        back_populates="provider",
        cascade="all, delete-orphan",
        foreign_keys="Course.provider_id",
    )

    # ----- password handling -------------------------------------------------
    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        """Verify a password, including legacy plaintext rows.

        Existing deployments stored passwords as plaintext. Such a value is
        compared in constant time and then transparently upgraded by
        :meth:`upgrade_password` after a successful login.
        """
        stored = self.password_hash or ""
        if not stored:
            return False
        if password_is_hashed(stored):
            return check_password_hash(stored, password)
        return hmac.compare_digest(stored, password)

    def password_needs_upgrade(self) -> bool:
        return not password_is_hashed(self.password_hash)

    def upgrade_password(self, password: str) -> bool:
        """Rehash a legacy plaintext password. Returns True when changed."""
        if self.password_needs_upgrade():
            self.set_password(password)
            return True
        return False

    # ----- role helpers ------------------------------------------------------
    @property
    def is_provider(self) -> bool:
        return self.role in ("provider", "skill_provider")

    @property
    def is_client(self) -> bool:
        return self.role == "client"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def display_role(self) -> str:
        if self.is_admin:
            return "Administrator"
        if self.is_provider:
            return "Skill provider"
        return "Client"

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<User {self.email} ({self.role})>"


class Course(db.Model):
    __tablename__ = "courses"

    id = db.Column(db.Integer, primary_key=True)
    provider_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(150), nullable=False)
    summary = db.Column(db.String(300), nullable=False, default="")
    description = db.Column(db.Text, nullable=False, default="")
    category = db.Column(db.String(60), nullable=False, default="General", index=True)
    level = db.Column(db.String(20), nullable=False, default="Beginner")
    price = db.Column(db.Numeric(8, 2), nullable=False, default=0)
    duration_weeks = db.Column(db.Integer, nullable=False, default=4)
    is_published = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    provider = db.relationship("User", back_populates="courses", foreign_keys=[provider_id])
    materials = db.relationship(
        "CourseMaterial",
        back_populates="course",
        cascade="all, delete-orphan",
        order_by="CourseMaterial.position",
    )
    enrollments = db.relationship(
        "Enrollment",
        back_populates="course",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    reviews = db.relationship(
        "Review",
        back_populates="course",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    wishlist_entries = db.relationship(
        "Wishlist",
        back_populates="course",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def average_rating(self) -> float:
        if not self.reviews:
            return 0.0
        return round(sum(review.rating for review in self.reviews) / len(self.reviews), 1)

    @property
    def enrollment_count(self) -> int:
        return len(self.enrollments)

    @property
    def is_free(self) -> bool:
        return float(self.price or 0) <= 0

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Course {self.title!r}>"


class CourseMaterial(db.Model):
    __tablename__ = "course_materials"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(
        db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = db.Column(db.String(150), nullable=False)
    kind = db.Column(db.String(10), nullable=False, default="link")
    content = db.Column(db.Text, nullable=False)
    position = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    course = db.relationship("Course", back_populates="materials")
    access_records = db.relationship(
        "MaterialAccess",
        back_populates="material",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<CourseMaterial {self.title!r}>"


class MaterialAccess(db.Model):
    """How many times a client opened a material (limited per course)."""

    __tablename__ = "material_access"
    __table_args__ = (
        db.UniqueConstraint("material_id", "client_id", name="uq_material_client"),
    )

    id = db.Column(db.Integer, primary_key=True)
    material_id = db.Column(
        db.Integer,
        db.ForeignKey("course_materials.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    client_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    access_count = db.Column(db.Integer, nullable=False, default=0)
    last_accessed_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    material = db.relationship("CourseMaterial", back_populates="access_records")
    client = db.relationship("User")


class Enrollment(db.Model):
    """A client's enrollment in a course (a simulated purchase, no real money)."""

    __tablename__ = "enrollments"
    __table_args__ = (
        db.UniqueConstraint("client_id", "course_id", name="uq_enrollment_client_course"),
    )

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    course_id = db.Column(
        db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    price_paid = db.Column(db.Numeric(8, 2), nullable=False, default=0)
    enrolled_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    client = db.relationship("User")
    course = db.relationship("Course", back_populates="enrollments")


class Wishlist(db.Model):
    __tablename__ = "wishlist"
    __table_args__ = (
        db.UniqueConstraint("client_id", "course_id", name="uq_wishlist_client_course"),
    )

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    course_id = db.Column(
        db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    client = db.relationship("User")
    course = db.relationship("Course", back_populates="wishlist_entries")


class Review(db.Model):
    __tablename__ = "reviews"
    __table_args__ = (
        db.UniqueConstraint("client_id", "course_id", name="uq_review_client_course"),
        db.CheckConstraint("rating >= 1 AND rating <= 5", name="ck_review_rating"),
    )

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(
        db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    course = db.relationship("Course", back_populates="reviews")
    client = db.relationship("User")


class Message(db.Model):
    """A message inside a course-scoped conversation between provider and client."""

    __tablename__ = "messages"
    __table_args__ = (
        db.Index("ix_messages_course_pair", "course_id", "sender_id", "recipient_id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(
        db.Integer, db.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recipient_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    body = db.Column(db.String(2000), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    read_at = db.Column(db.DateTime)

    course = db.relationship("Course")
    sender = db.relationship("User", foreign_keys=[sender_id])
    recipient = db.relationship("User", foreign_keys=[recipient_id])
