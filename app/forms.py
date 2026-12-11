"""WTForms definitions (server-side validation + CSRF)."""

from flask_login import current_user
from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DecimalField,
    EmailField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)

from .models import COURSE_LEVELS, MATERIAL_KINDS, User, db


def _email_taken(email: str, exclude_id: int | None = None) -> bool:
    query = User.query.filter(db.func.lower(User.email) == email.strip().lower())
    if exclude_id is not None:
        query = query.filter(User.id != exclude_id)
    return query.first() is not None


class RegistrationForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired(), Length(min=2, max=100)])
    email = EmailField("Email", validators=[DataRequired(), Email(), Length(max=255)])
    phone = StringField("Phone (optional)", validators=[Optional(), Length(max=30)])
    address = StringField("Address (optional)", validators=[Optional(), Length(max=255)])
    password = PasswordField(
        "Password", validators=[DataRequired(), Length(min=8, max=128)]
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    role = SelectField(
        "I want to", choices=[("client", "Learn skills"), ("provider", "Teach skills")]
    )
    submit = SubmitField("Create account")

    def validate_email(self, field):
        if _email_taken(field.data):
            raise ValidationError("That email is already registered.")


class LoginForm(FlaskForm):
    email = EmailField("Email", validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Remember me")
    submit = SubmitField("Sign in")


class ProfileForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired(), Length(min=2, max=100)])
    email = EmailField("Email", validators=[DataRequired(), Email(), Length(max=255)])
    phone = StringField("Phone", validators=[Optional(), Length(max=30)])
    address = StringField("Address", validators=[Optional(), Length(max=255)])
    bio = TextAreaField("About you", validators=[Optional(), Length(max=2000)])
    submit = SubmitField("Save profile")

    def validate_email(self, field):
        exclude = current_user.id if current_user.is_authenticated else None
        if _email_taken(field.data, exclude):
            raise ValidationError("That email is already registered.")


class PasswordChangeForm(FlaskForm):
    current_password = PasswordField("Current password", validators=[DataRequired()])
    new_password = PasswordField(
        "New password", validators=[DataRequired(), Length(min=8, max=128)]
    )
    confirm_password = PasswordField(
        "Confirm new password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords must match.")],
    )
    submit = SubmitField("Update password")


class ForgotPasswordForm(FlaskForm):
    email = EmailField("Email", validators=[DataRequired(), Email()])
    submit = SubmitField("Send reset link")


class ResetPasswordForm(FlaskForm):
    password = PasswordField(
        "New password", validators=[DataRequired(), Length(min=8, max=128)]
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Reset password")


class CourseForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(min=3, max=150)])
    summary = StringField("Short summary", validators=[Optional(), Length(max=300)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=5000)])
    category = StringField("Category", validators=[DataRequired(), Length(min=2, max=60)])
    level = SelectField("Level", choices=[(level, level) for level in COURSE_LEVELS])
    price = DecimalField(
        "Price (USD)", places=2, validators=[Optional(), NumberRange(min=0, max=100000)]
    )
    duration_weeks = IntegerField(
        "Duration (weeks)", validators=[Optional(), NumberRange(min=1, max=104)]
    )
    is_published = BooleanField("Publish this course", default=True)
    submit = SubmitField("Save course")


class MaterialForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(min=2, max=150)])
    kind = SelectField("Type", choices=[(kind, kind.title()) for kind in MATERIAL_KINDS])
    content = TextAreaField(
        "Link or text", validators=[DataRequired(), Length(min=1, max=5000)]
    )
    position = IntegerField(
        "Order", validators=[Optional(), NumberRange(min=0, max=999)], default=0
    )
    submit = SubmitField("Add material")

    def validate_content(self, field):
        if self.kind.data == "link" and not field.data.strip().lower().startswith(
            ("http://", "https://")
        ):
            raise ValidationError("Links must start with http:// or https://.")


class ReviewForm(FlaskForm):
    rating = SelectField(
        "Rating",
        coerce=int,
        choices=[(5, "5 - Excellent"), (4, "4 - Good"), (3, "3 - Average"), (2, "2 - Fair"), (1, "1 - Poor")],
        validators=[DataRequired()],
    )
    comment = TextAreaField("Review", validators=[Optional(), Length(max=2000)])
    submit = SubmitField("Submit review")


class MessageForm(FlaskForm):
    body = TextAreaField(
        "Message", validators=[DataRequired(), Length(min=1, max=2000)]
    )
    submit = SubmitField("Send")


class AdminUserForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired(), Length(min=2, max=100)])
    email = EmailField("Email", validators=[DataRequired(), Email(), Length(max=255)])
    password = PasswordField("Temporary password", validators=[DataRequired(), Length(min=8, max=128)])
    role = SelectField(
        "Role",
        choices=[("client", "Client"), ("provider", "Provider"), ("admin", "Admin")],
    )
    submit = SubmitField("Create user")

    def validate_email(self, field):
        if _email_taken(field.data):
            raise ValidationError("That email is already registered.")
