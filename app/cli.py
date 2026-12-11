"""Custom ``flask`` commands: schema creation, demo data, password migration."""

from decimal import Decimal

import click
from flask.cli import with_appcontext

from .extensions import db
from .models import (
    Course,
    CourseMaterial,
    Enrollment,
    Message,
    Review,
    User,
    Wishlist,
    password_is_hashed,
)

DEMO_USERS = [
    {
        "name": "Admin User",
        "email": "admin@example.com",
        "password": "AdminPass123!",
        "role": "admin",
    },
    {
        "name": "Maya Rahman",
        "email": "maya@example.com",
        "password": "ProviderPass123!",
        "role": "provider",
        "bio": "Product designer and educator with 8 years of experience.",
        "address": "Dhaka",
    },
    {
        "name": "Rafi Chowdhury",
        "email": "rafi@example.com",
        "password": "ProviderPass123!",
        "role": "provider",
        "bio": "Backend engineer who loves teaching Python and databases.",
        "address": "Chattogram",
    },
    {
        "name": "Nadia Islam",
        "email": "nadia@example.com",
        "password": "ClientPass123!",
        "role": "client",
        "bio": "Career switcher learning product design and Python.",
        "address": "Dhaka",
    },
]


@click.command("init-db")
@with_appcontext
def init_db_command():
    """Create all tables for the configured database."""
    db.create_all()
    click.echo("Database schema created.")


@click.command("seed-demo")
@click.option("--reset", is_flag=True, help="Drop all tables first (destructive).")
@with_appcontext
def seed_demo_command(reset: bool):
    """Insert safe, clearly fictional demo data."""
    if reset:
        db.drop_all()
        click.echo("Existing tables dropped.")
    db.create_all()

    if User.query.first() is not None and not reset:
        click.echo("Database already contains users; nothing inserted. Use --reset to replace.")
        return

    users = {}
    for row in DEMO_USERS:
        user = User(
            name=row["name"],
            email=row["email"],
            role=row["role"],
            bio=row.get("bio"),
            address=row.get("address"),
        )
        user.set_password(row["password"])
        db.session.add(user)
        users[row["email"]] = user
    db.session.flush()

    maya = users["maya@example.com"]
    rafi = users["rafi@example.com"]
    nadia = users["nadia@example.com"]

    design = Course(
        provider=maya,
        title="Design Systems Foundations",
        summary="Build reusable components and a shared visual language.",
        description=(
            "A practical introduction to design tokens, component libraries, and "
            "documentation. Includes weekly exercises and a capstone audit."
        ),
        category="Design",
        level="Beginner",
        price=Decimal("49.00"),
        duration_weeks=6,
    )
    python = Course(
        provider=rafi,
        title="Python for Web APIs",
        summary="From Flask basics to tested, production-ready JSON APIs.",
        description=(
            "Learn routing, validation, authentication, and testing by building a "
            "small API. We finish with deployment and observability basics."
        ),
        category="Programming",
        level="Intermediate",
        price=Decimal("79.00"),
        duration_weeks=8,
    )
    free_course = Course(
        provider=rafi,
        title="SQL Essentials",
        summary="A free, hands-on introduction to relational databases.",
        description="SELECT, JOIN, indexes, and schema design using SQLite and MySQL.",
        category="Data",
        level="Beginner",
        price=Decimal("0.00"),
        duration_weeks=3,
    )
    db.session.add_all([design, python, free_course])
    db.session.flush()

    db.session.add_all(
        [
            CourseMaterial(
                course=design,
                title="Design tokens checklist",
                kind="text",
                content="Define color, spacing, typography, and elevation tokens before components.",
                position=1,
            ),
            CourseMaterial(
                course=design,
                title="Component inventory template",
                kind="link",
                content="https://www.figma.com/community",
                position=2,
            ),
            CourseMaterial(
                course=python,
                title="Starter repository",
                kind="link",
                content="https://github.com/",
                position=1,
            ),
            CourseMaterial(
                course=free_course,
                title="Practice queries",
                kind="text",
                content="Write a query that returns the top five courses by enrollment count.",
                position=1,
            ),
        ]
    )

    enrollment = Enrollment(client=nadia, course=design, price_paid=design.price)
    db.session.add_all(
        [
            enrollment,
            Enrollment(client=nadia, course=free_course, price_paid=Decimal("0.00")),
            Wishlist(client=nadia, course=python),
            Review(
                client=nadia,
                course=design,
                rating=5,
                comment="Clear structure and useful feedback on the capstone.",
            ),
            Message(
                course=design,
                sender=nadia,
                recipient=maya,
                body="Hi Maya, is the capstone due in week six?",
            ),
            Message(
                course=design,
                sender=maya,
                recipient=nadia,
                body="Yes, but you can submit a draft earlier for feedback.",
            ),
        ]
    )

    db.session.commit()
    click.echo("Demo data inserted. Sign in with admin@example.com / AdminPass123!")


@click.command("hash-passwords")
@with_appcontext
def hash_passwords_command():
    """Upgrade legacy plaintext passwords to Werkzeug hashes in place."""
    upgraded = 0
    for user in User.query.all():
        if not password_is_hashed(user.password_hash):
            user.set_password(user.password_hash or "")
            upgraded += 1
    if upgraded:
        db.session.commit()
    click.echo(f"Rehashed {upgraded} legacy password(s).")


def register_cli(app):
    app.cli.add_command(init_db_command)
    app.cli.add_command(seed_demo_command)
    app.cli.add_command(hash_passwords_command)
