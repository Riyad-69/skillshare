from flask import Flask, render_template, redirect, url_for, flash, request, session
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, SelectField, EmailField
from wtforms.validators import DataRequired, Email, EqualTo, ValidationError
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from flask import make_response
from collections import defaultdict
import mysql.connector
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
import logging
from sqlalchemy.sql import func
# App Configuration
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_secret_key_here'
app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql://root@localhost/skill_sharing_platform'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize extensions
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# Database Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    phone_no = db.Column(db.String(11))
    address = db.Column(db.String(255))
    password = db.Column(db.String(128), nullable=False)  # Store passwords in plain text
    user_type = db.Column(db.String(50), nullable=False)

    def set_password(self, password):
        self.password = password  # Store the password directly

    def check_password(self, password):
        return self.password == password  # Compare the plain text password


# Forms
class RegistrationForm(FlaskForm):
    name = StringField('Name', validators=[DataRequired()])
    email = EmailField('Email', validators=[DataRequired(), Email()])
    phone_no = StringField('Phone Number')
    address = StringField('Address')
    password = PasswordField('Password', validators=[DataRequired()])
    confirm_password = PasswordField('Confirm Password', validators=[DataRequired(), EqualTo('password')])
    user_type = SelectField('User Type', choices=[('skill_provider', 'Skill Provider'), ('client', 'Client')], validators=[DataRequired()])
    submit = SubmitField('Register')

class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    submit = SubmitField('Login')

class Skills(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    skill_name = db.Column(db.String(100), nullable=False)
    experience_level = db.Column(db.String(50))
    description = db.Column(db.Text)
class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    provider_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    course_name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=False)
    duration = db.Column(db.String(50), nullable=False)  # e.g., "2 hours", "3 days"
    skill_level = db.Column(db.String(50), nullable=False)  # e.g., "Beginner", "Advanced"
    materials = db.relationship('CourseMaterial', backref='course', lazy='joined')


    provider = db.relationship('User', backref='courses')
    def average_rating(self):
        if not self.reviews:
            return None
        return round(sum([review.rating for review in self.reviews]) / len(self.reviews), 1)
class CourseMaterial(db.Model):
    __tablename__ = 'course_material'
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)
    title = db.Column(db.String(100), nullable=False)
    material_type = db.Column(db.String(50), nullable=False)
    link = db.Column(db.String(500), nullable=False)  # This must exist


class MaterialAccess(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    material_id = db.Column(db.Integer, db.ForeignKey('course_material.id', ondelete='CASCADE'), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    remaining_accesses = db.Column(db.Integer, nullable=False, default=3)

    material = db.relationship('CourseMaterial', backref='access_records')
    client = db.relationship('User', backref='material_access')
    

class Wishlist(db.Model):
    __tablename__ = 'wishlist'
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete='CASCADE'), nullable=False)

    # Relationship to access the course details
    course = db.relationship('Course', backref='wishlisted_by')

class PurchasedCourse(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete='CASCADE'), nullable=False)

    # Relationship to access course details
    course = db.relationship('Course', backref='purchased_by')

class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id', ondelete='CASCADE'), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)  # Rating from 1 to 5
    review = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    client = db.relationship('User', backref='reviews')
    course = db.relationship('Course', backref='reviews')


# User loader
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@app.route('/')
@app.route('/home')
def home():
    # Fetch all courses from the database
    courses = Course.query.all()
    return render_template('index.html', courses=courses)


app.permanent_session_lifetime = timedelta(minutes=10)
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))  # Redirect to the dashboard if already logged in

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and user.check_password(form.password.data):  # Check user credentials in plain text
            login_user(user)  # Log the user in
            flash('Login successful!', 'success')

            if user.user_type == 'skill_provider':
                return redirect(url_for('skill_provider_dashboard'))
            elif user.user_type == 'client':
                return redirect(url_for('client_dashboard'))
            else:
                flash('Invalid user type.', 'danger')
                return redirect(url_for('logout'))
        else:
            flash('Invalid email or password.', 'danger')
    return render_template('login.html', form=form)




@app.route('/dashboard')
@login_required
def dashboard():
    # Check the user type and redirect accordingly
    if current_user.user_type == 'skill_provider':
        return redirect(url_for('skill_provider_dashboard'))
    elif current_user.user_type == 'client':
        return redirect(url_for('client_dashboard'))
    else:
        flash('Invalid user type.', 'danger')
        return redirect(url_for('logout'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegistrationForm()
    if form.validate_on_submit():
        user = User(
            name=form.name.data,
            email=form.email.data,
            phone_no=form.phone_no.data,
            address=form.address.data,
            password=form.password.data,  # Store the plain text password
            user_type=form.user_type.data
        )
        db.session.add(user)
        try:
            db.session.commit()
            flash('Congratulations, you are now a registered user!')
            return redirect(url_for('login'))
        except Exception as e:
            db.session.rollback()
            flash(f'Registration failed. Error: {str(e)}')
    return render_template('register.html', form=form)


@app.route('/dashboard/skill_provider', methods=['GET', 'POST'])
@login_required
def skill_provider_dashboard():
    if current_user.user_type != 'skill_provider':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    
    # Handle profile update
    if request.method == 'POST':
        current_user.name = request.form.get('name')
        current_user.email = request.form.get('email')
        current_user.phone_no = request.form.get('phone_no')
        current_user.address = request.form.get('address')
        try:
            db.session.commit()
            flash('Profile updated successfully!', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error updating profile: {str(e)}', 'danger')

    # Retrieve courses created by the skill provider
    courses = Course.query.filter_by(provider_id=current_user.id).all()
    return render_template('skill_provider_dashboard.html', user=current_user, courses=courses)

@app.route('/dashboard/skill_provider/add_course', methods=['POST'])
@login_required
def add_course():
    if current_user.user_type != 'skill_provider':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    
    course_name = request.form.get('course_name')
    description = request.form.get('description')
    duration = request.form.get('duration')
    skill_level = request.form.get('skill_level')
    new_course = Course(
        provider_id=current_user.id,
        course_name=course_name,
        description=description,
        duration=duration,
        skill_level=skill_level
    )
    try:
        db.session.add(new_course)
        db.session.commit()
        flash('Course added successfully!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error adding course: {str(e)}', 'danger')

    return redirect(url_for('skill_provider_dashboard'))

@app.route('/dashboard/skill_provider/add_material', methods=['POST'])
@login_required
def add_course_material():
    if current_user.user_type != 'skill_provider':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))

    course_id = request.form.get('course_id')
    title = request.form.get('title')
    material_type = request.form.get('material_type')
    link = request.form.get('link')

    try:
        new_material = CourseMaterial(
            course_id=course_id,
            title=title,
            material_type=material_type,
            link=link
        )
        db.session.add(new_material)
        db.session.commit()
        flash('Course material added successfully!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error adding material: {str(e)}', 'danger')

    return redirect(url_for('skill_provider_dashboard'))



# Route to delete a course
@app.route('/dashboard/skill_provider/delete_course/<int:course_id>', methods=['POST'])
@login_required
def delete_course(course_id):
    if current_user.user_type != 'skill_provider':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    
    course = Course.query.get(course_id)
    if course and course.provider_id == current_user.id:
        try:
            db.session.delete(course)
            db.session.commit()
            flash('Course deleted successfully!', 'success')
        except Exception as e:
            db.session.rollback()
            flash(f'Error deleting course: {str(e)}', 'danger')
    else:
        flash('Course not found or access denied.', 'danger')
    
    return redirect(url_for('skill_provider_dashboard'))



@app.route('/dashboard/client', methods=['GET'])
@login_required
def client_dashboard():
    if current_user.user_type != 'client':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))

    search_query = request.args.get('search', '').lower()
    skill_level_filter = request.args.get('skill_level', '')

    courses_query = Course.query
    if search_query:
        courses_query = courses_query.filter(Course.course_name.ilike(f"%{search_query}%"))
    if skill_level_filter:
        courses_query = courses_query.filter_by(skill_level=skill_level_filter)

    courses = courses_query.all()

    # Get all reviews
    all_reviews = Review.query.all()
    reviews_by_course = defaultdict(list)
    avg_rating_by_course = {}

    for review in all_reviews:
        reviews_by_course[review.course_id].append(review)

    # Calculate average rating
    avg_ratings = db.session.query(
        Review.course_id,
        func.avg(Review.rating).label('avg_rating')
    ).group_by(Review.course_id).all()
    avg_rating_by_course = {}

    for course_id, avg in avg_ratings:
        avg_rating_by_course[course_id] = round(avg, 1) 
    print(avg_rating_by_course)

     # Keep one decimal if you want

    return render_template(
    'client_dashboard.html',
    user=current_user,
    courses=courses,
    reviews_by_course=reviews_by_course,
    avg_rating_by_course=avg_rating_by_course  # ← this is essential
    )

@app.route('/material/<int:material_id>/access')
@login_required
def access_material(material_id):
    if current_user.user_type != 'client':
        flash('Access denied.', 'danger')
        return redirect(url_for('client_dashboard'))

    material = CourseMaterial.query.get_or_404(material_id)

    access_record = MaterialAccess.query.filter_by(
        material_id=material_id,
        client_id=current_user.id
    ).first()

    if not access_record:
        # First access, create the record
        access_record = MaterialAccess(
            material_id=material_id,
            client_id=current_user.id,
            remaining_accesses=3  # Use 1 now, so set to 2
        )
        db.session.add(access_record)
        db.session.commit()
    else:
        if access_record.remaining_accesses <= 0:
            return render_template('access_denied.html', course=material.course)
        else:
            access_record.remaining_accesses -= 1
            db.session.commit()

    # Render material (or redirect to its actual content, like PDF/video)
    return render_template('view_material.html', material=material)




@app.route('/dashboard/client/add_to_wishlist/<int:course_id>', methods=['POST'])
@login_required
def add_to_wishlist(course_id):
    if current_user.user_type != 'client':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    
    course = Course.query.get(course_id)
    if course:
        existing_entry = Wishlist.query.filter_by(client_id=current_user.id, course_id=course_id).first()
        if not existing_entry:
            wishlist_entry = Wishlist(client_id=current_user.id, course_id=course_id)
            db.session.add(wishlist_entry)
            try:
                db.session.commit()
                flash(f'Course "{course.course_name}" added to wishlist!', 'success')
            except Exception as e:
                db.session.rollback()
                flash(f'Error adding to wishlist: {str(e)}', 'danger')
        else:
            flash('Course is already in your wishlist.', 'info')
    else:
        flash('Course not found.', 'danger')

    return redirect(url_for('client_dashboard'))


@app.route('/dashboard/client/wishlist')
@login_required
def view_wishlist():
    if current_user.user_type != 'client':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    
    try:
        # Get wishlist items with course details and average ratings
        wishlist_items = db.session.query(
            Wishlist,
            Course,
            func.coalesce(func.avg(Review.rating), 0).label('avg_rating'),
            func.count(Review.id).label('review_count')
        ).join(
            Course, Wishlist.course_id == Course.id
        ).outerjoin(
            Review, Review.course_id == Course.id
        ).filter(
            Wishlist.client_id == current_user.id
        ).group_by(
            Wishlist.id,
            Course.id
        ).all()

        return render_template(
            'wishlist.html',
            wishlist_items=wishlist_items,
            now=datetime.utcnow()  # Useful for displaying timestamps
        )
    except Exception as e:
        app.logger.error(f"Error fetching wishlist: {str(e)}")
        flash('Error loading your wishlist. Please try again.', 'danger')
        return redirect(url_for('client_dashboard'))

@app.route('/dashboard/client/remove_from_wishlist/<int:course_id>', methods=['POST'])
@login_required
def remove_from_wishlist(course_id):
    if current_user.user_type != 'client':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    
    try:
        # Get the wishlist item
        wishlist_item = Wishlist.query.filter_by(
            client_id=current_user.id,
            course_id=course_id
        ).first()
        
        if wishlist_item:
            course_name = wishlist_item.course.course_name
            db.session.delete(wishlist_item)
            db.session.commit()
            flash(f'"{course_name}" removed from your wishlist', 'success')
        else:
            flash('Course not found in your wishlist', 'info')
            
    except Exception as e:
        db.session.rollback()
        app.logger.error(f"Error removing from wishlist: {str(e)}")
        flash('Error removing course from wishlist', 'danger')
    
    # Return to the previous page or wishlist
    referrer = request.referrer or url_for('view_wishlist')
    return redirect(referrer)

@app.route('/course/<int:course_id>')
@login_required
def course_details(course_id):
    course = Course.query.get_or_404(course_id)
    provider = User.query.get(course.provider_id)
    
    # Check if current user has purchased this course
    purchased = PurchasedCourse.query.filter_by(
        client_id=current_user.id,
        course_id=course_id
    ).first() is not None
    
    # Check if in wishlist
    in_wishlist = Wishlist.query.filter_by(
        client_id=current_user.id,
        course_id=course_id
    ).first() is not None
    
    # Get reviews and average rating
    reviews = Review.query.filter_by(course_id=course_id).all()
    avg_rating = db.session.query(
        func.avg(Review.rating)
    ).filter_by(course_id=course_id).scalar() or 0
    
    return render_template(
        'course_details.html',
        course=course,
        provider=provider,
        purchased=purchased,
        in_wishlist=in_wishlist,
        reviews=reviews,
        avg_rating=round(avg_rating, 1) if avg_rating else None
    )


@app.route('/dashboard/client/buy_course/<int:course_id>', methods=['POST'])
@login_required
def buy_course(course_id):
    if current_user.user_type != 'client':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    
    # Check if the course exists and hasn't already been purchased
    course = Course.query.get(course_id)
    if not course:
        flash('Course not found.', 'danger')
        return redirect(url_for('client_dashboard'))

    existing_purchase = PurchasedCourse.query.filter_by(client_id=current_user.id, course_id=course_id).first()
    if existing_purchase:
        flash('You have already purchased this course.', 'info')
        return redirect(url_for('client_dashboard'))

    # Add the course to the purchased list
    purchased_course = PurchasedCourse(client_id=current_user.id, course_id=course_id)
    db.session.add(purchased_course)
    try:
        db.session.commit()
        flash(f'You have successfully bought the course: {course.course_name}', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error purchasing course: {str(e)}', 'danger')

    return redirect(url_for('client_dashboard'))
@app.route('/dashboard/client/your_courses', methods=['GET'])
@login_required
def your_courses():
    if current_user.user_type != 'client':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))

    purchased_courses = PurchasedCourse.query.filter_by(client_id=current_user.id).all()
    return render_template('your_courses.html', purchased_courses=purchased_courses)
@app.route('/course/<int:course_id>/chat')
@login_required
def course_chat(course_id):
    return render_template('course_chat.html', course_id=course_id)


@app.route('/dashboard/client/delete_course/<int:course_id>', methods=['POST'])
@login_required
def delete_purchased_course(course_id):
    # First check if user is logged in (handled by @login_required)
    # Then verify they are a client
    if current_user.user_type != 'client':
        app.logger.warning(f"User {current_user.id} (type: {current_user.user_type}) attempted to delete purchased course")
        flash('Only clients can manage purchased courses.', 'danger')
        return redirect(url_for('dashboard'))

    try:
        # Get the purchase record with course information
        purchase = db.session.query(PurchasedCourse, Course)\
            .join(Course, PurchasedCourse.course_id == Course.id)\
            .filter(
                PurchasedCourse.client_id == current_user.id,
                PurchasedCourse.course_id == course_id
            ).first()

        if not purchase:
            flash('Course not found in your purchased list.', 'warning')
            return redirect(url_for('your_courses'))

        purchased_course, course = purchase

        # Delete the record
        db.session.delete(purchased_course)
        db.session.commit()

        flash(f'Successfully removed "{course.course_name}" from your courses.', 'success')
        app.logger.info(f"Client {current_user.id} removed course {course_id}")

    except Exception as e:
        db.session.rollback()
        app.logger.error(f"Error deleting course {course_id} for user {current_user.id}: {str(e)}")
        flash('An error occurred while removing the course. Please try again.', 'danger')

    return redirect(url_for('your_courses'))

@app.route('/course/<int:course_id>/review', methods=['GET', 'POST'])
@login_required
def submit_review(course_id):
    if current_user.user_type != 'client':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))

    purchased_course = PurchasedCourse.query.filter_by(client_id=current_user.id, course_id=course_id).first()
    if not purchased_course:
        flash('You can only review courses you have purchased.', 'danger')
        return redirect(url_for('client_dashboard'))

    if request.method == 'POST':
        try:
            rating = int(request.form.get('rating'))
            if rating < 1 or rating > 5:
                flash('Rating must be between 1 and 5.', 'warning')
                return redirect(request.url)
        except (ValueError, TypeError):
            flash('Invalid rating value.', 'warning')
            return redirect(request.url)

        review = request.form.get('review', '').strip()

        existing_review = Review.query.filter_by(client_id=current_user.id, course_id=course_id).first()
        if existing_review:
            flash('You have already reviewed this course.', 'info')
            return redirect(url_for('your_courses'))

        new_review = Review(course_id=course_id, client_id=current_user.id, rating=rating, review=review)
        db.session.add(new_review)
        try:
            db.session.commit()
            return redirect(url_for('review_thank_you'))
        except Exception as e:
            db.session.rollback()
            app.logger.error(f"Error submitting review: {str(e)}")
            flash('Error submitting review. Please try again later.', 'danger')

        return redirect(url_for('your_courses'))

    course = Course.query.get_or_404(course_id)
    return render_template('submit_review.html', course=course)
@app.route('/review/thank-you')
@login_required
def review_thank_you():
    return render_template('review_thank_you.html')


@app.route('/logout', methods=['POST'])
@login_required
def logout():
    session.clear()
    logout_user()
    flash('You have been logged out.', 'success')
    return redirect(url_for('home'))

@app.after_request
def add_header(response):
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response


if __name__ == '__main__':
    with app.app_context():
        db.create_all()  # Creates the database tables within the application context
    app.run(debug=True)
