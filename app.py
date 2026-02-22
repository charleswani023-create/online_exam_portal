from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
from functools import wraps
import random
import csv
import io
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///online_exam.db'
# --- UPLOAD CONFIGURATION ---
app.config['UPLOAD_FOLDER'] = 'static/profile_pics'
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024  # 2MB Limit
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)

login_manager = LoginManager(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# --- MODELS ---
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_number = db.Column(db.String(20), unique=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(200))
    is_admin = db.Column(db.Boolean, default=False)
    # New Field for Profile Picture
    profile_pic = db.Column(db.String(200), default='default.png')

class Exam(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200))
    duration = db.Column(db.Integer, default=30)
    start_time = db.Column(db.DateTime)
    questions = db.relationship('Question', backref='exam', cascade="all, delete-orphan")

    @property
    def is_expired(self):
        if self.start_time:
            expiry_time = self.start_time + timedelta(minutes=self.duration)
            return datetime.now() > expiry_time
        return False

class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    text = db.Column(db.String(500))
    option_a = db.Column(db.String(200))
    option_b = db.Column(db.String(200))
    option_c = db.Column(db.String(200))
    option_d = db.Column(db.String(200))
    correct_answer = db.Column(db.String(1))
    exam_id = db.Column(db.Integer, db.ForeignKey('exam.id'))

class Announcement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    message = db.Column(db.String(500), nullable=False)
    date = db.Column(db.DateTime, default=datetime.utcnow)
    replies = db.relationship('Reply', backref='announcement', cascade="all, delete-orphan")

class Reply(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.String(500), nullable=False)
    date = db.Column(db.DateTime, default=datetime.utcnow)
    announcement_id = db.Column(db.Integer, db.ForeignKey('announcement.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    student = db.relationship('User', backref='student_replies')

class Result(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    score = db.Column(db.Integer)
    total = db.Column(db.Integer)
    student_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    exam_id = db.Column(db.Integer, db.ForeignKey('exam.id'))
    student = db.relationship('User', backref='results')
    exam_rel = db.relationship('Exam')
    answers = db.relationship('StudentAnswer', backref='result', cascade="all, delete-orphan")

class StudentAnswer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    result_id = db.Column(db.Integer, db.ForeignKey('result.id'), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey('question.id'), nullable=False)
    chosen_option = db.Column(db.String(1))
    is_correct = db.Column(db.Boolean)
    question = db.relationship('Question')

# --- CUSTOM DECORATOR ---
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            flash("Admin access required.", "danger")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- GENERAL ROUTES ---
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('admin_dashboard' if current_user.is_admin else 'student_dashboard'))
    return redirect(url_for('login'))

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        hashed_pw = generate_password_hash(request.form.get('password'))
        new_user = User(
            name=request.form.get('name'),
            email=request.form.get('email'),
            student_number=request.form.get('student_number'),
            password=hashed_pw
        )
        db.session.add(new_user)
        db.session.commit()
        flash("Account created! Please login.", "success")
        return redirect(url_for('login'))
    return render_template('student_signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(email=request.form.get('email')).first()
        if user and check_password_hash(user.password, request.form.get('password')):
            login_user(user)
            return redirect(url_for('admin_dashboard' if user.is_admin else 'student_dashboard'))
        flash("Invalid credentials", "danger")
    return render_template('student_login.html')

@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('login'))

# --- PROFILE EDIT FEATURE (STUDENT) ---
@app.route('/edit_profile', methods=['GET', 'POST'])
@login_required
def edit_profile():
    if request.method == 'POST':
        current_user.name = request.form.get('name')
        current_user.email = request.form.get('email')
        
        file = request.files.get('profile_pic')
        if file and file.filename != '':
            filename = secure_filename(f"user_{current_user.id}_{file.filename}")
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            current_user.profile_pic = filename
            
        db.session.commit()
        flash("Profile updated!", "success")
        return redirect(url_for('student_dashboard'))
    return render_template('edit_profile.html')

# --- ADMIN VIEW STUDENT PROFILE ---
@app.route('/admin/student_profile/<int:student_id>')
@login_required
@admin_required
def view_student_profile(student_id):
    student = db.session.get(User, student_id)
    if not student:
        flash("Student not found", "danger")
        return redirect(url_for('admin_dashboard'))
    results = Result.query.filter_by(student_id=student.id).all()
    return render_template('admin_view_student.html', student=student, results=results)

# --- ADMIN ROUTES ---
@app.route('/admin_dashboard')
@login_required
@admin_required
def admin_dashboard():
    exams = Exam.query.all()
    results = Result.query.all()
    students = User.query.filter_by(is_admin=False).all()
    announcements = Announcement.query.order_by(Announcement.date.desc()).all()
    return render_template('admin_dashboard.html', exams=exams, results=results, students=students, announcements=announcements)

@app.route('/admin/upload_questions/<int:exam_id>', methods=['POST'])
@login_required
@admin_required
def upload_questions(exam_id):
    file = request.files.get('file')
    if file and file.filename.endswith('.csv'):
        stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
        csv_input = csv.DictReader(stream)
        count = 0
        try:
            for row in csv_input:
                new_q = Question(
                    text=row['text'], option_a=row['option_a'], option_b=row['option_b'],
                    option_c=row['option_c'], option_d=row['option_d'],
                    correct_answer=row['correct_answer'].upper(), exam_id=exam_id
                )
                db.session.add(new_q)
                count += 1
            db.session.commit()
            flash(f"Uploaded {count} questions!", "success")
        except Exception as e:
            flash(f"Error: {e}", "danger")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/post_announcement', methods=['POST'])
@login_required
@admin_required
def post_announcement():
    message = request.form.get('message')
    if message:
        db.session.add(Announcement(message=message))
        db.session.commit()
        flash("Announcement posted!", "success")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/delete_student/<int:student_id>')
@login_required
@admin_required
def delete_student(student_id):
    student = db.session.get(User, student_id)
    if student:
        db.session.delete(student)
        db.session.commit()
        flash("Student removed.", "warning")
    return redirect(url_for('admin_dashboard'))

# --- STUDENT DASHBOARD ---
@app.route('/student_dashboard')
@login_required
def student_dashboard():
    announcements = Announcement.query.order_by(Announcement.date.desc()).all()
    student_results = Result.query.filter_by(student_id=current_user.id).all()
    all_exams = Exam.query.all()
    return render_template('student_dashboard.html', exams=all_exams, announcements=announcements, results=student_results, now=datetime.now(), timedelta=timedelta)

@app.route('/reply_announcement/<int:ann_id>', methods=['POST'])
@login_required
def reply_announcement(ann_id):
    content = request.form.get('content')
    if content:
        db.session.add(Reply(content=content, announcement_id=ann_id, student_id=current_user.id))
        db.session.commit()
    return redirect(url_for('student_dashboard'))

@app.route('/take_exam/<int:exam_id>')
@login_required
def take_exam(exam_id):
    exam = db.session.get(Exam, exam_id)
    if not exam or not exam.questions:
        flash("Exam not ready!")
        return redirect(url_for('student_dashboard'))
    
    existing = Result.query.filter_by(student_id=current_user.id, exam_id=exam_id).first()
    if existing:
        flash("Already completed.", "info")
        return redirect(url_for('student_dashboard'))
    
    shuffled_questions = random.sample(exam.questions, len(exam.questions))
    end_time = datetime.now() + timedelta(minutes=exam.duration)
    return render_template('take_exam.html', exam=exam, questions=shuffled_questions, end_time=end_time.isoformat())

@app.route('/submit_exam/<int:exam_id>', methods=['POST'])
@login_required
def submit_exam(exam_id):
    exam = db.session.get(Exam, exam_id)
    score = 0
    res = Result(score=0, total=len(exam.questions), student_id=current_user.id, exam_id=exam_id)
    db.session.add(res)
    db.session.flush() 
    for q in exam.questions:
        user_choice = request.form.get(f'q{q.id}')
        is_correct = (user_choice == q.correct_answer)
        if is_correct: score += 1
        db.session.add(StudentAnswer(result_id=res.id, question_id=q.id, chosen_option=user_choice, is_correct=is_correct))
    res.score = score
    db.session.commit()
    return redirect(url_for('view_result', result_id=res.id))

@app.route('/view_result/<int:result_id>')
@login_required
def view_result(result_id):
    result = db.session.get(Result, result_id)
    percentage = (result.score / result.total * 100) if result.total > 0 else 0
    return render_template('view_result.html', result=result, percentage=percentage)

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(email='admin@gmail.com').first():
            db.session.add(User(name="Admin", email="admin@gmail.com", 
                                password=generate_password_hash("admin123"), is_admin=True, student_number="ADM01"))
            db.session.commit()
    app.run(debug=True)