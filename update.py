from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from functools import wraps
import random
import csv  # Added for upload feature
import io   # Added for processing file streams

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///online_exam.db'
db = SQLAlchemy(app)

login_manager = LoginManager(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# --- MODELS --- (Kept as per your original)
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_number = db.Column(db.String(20), unique=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(200))
    is_admin = db.Column(db.Boolean, default=False)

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

# NEW FEATURE: Bulk Upload Questions via CSV
@app.route('/admin/upload_questions/<int:exam_id>', methods=['POST'])
@login_required
@admin_required
def upload_questions(exam_id):
    if 'file' not in request.files:
        flash('No file part', 'danger')
        return redirect(url_for('admin_dashboard'))
    
    file = request.files['file']
    if file.filename == '':
        flash('No selected file', 'danger')
        return redirect(url_for('admin_dashboard'))

    if file and file.filename.endswith('.csv'):
        # Read the CSV file
        stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
        csv_input = csv.DictReader(stream)
        
        count = 0
        try:
            for row in csv_input:
                new_q = Question(
                    text=row['text'],
                    option_a=row['option_a'],
                    option_b=row['option_b'],
                    option_c=row['option_c'],
                    option_d=row['option_d'],
                    correct_answer=row['correct_answer'].upper(),
                    exam_id=exam_id
                )
                db.session.add(new_q)
                count += 1
            db.session.commit()
            flash(f"Successfully uploaded {count} questions!", "success")
        except KeyError as e:
            flash(f"CSV Header Error: Missing column {e}", "danger")
        except Exception as e:
            flash(f"Error processing file: {e}", "danger")
            
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/reset_attempt/<int:result_id>')
@login_required
@admin_required
def reset_attempt(result_id):
    result = db.session.get(Result, result_id)
    if result:
        db.session.delete(result)
        db.session.commit()
        flash("Attempt reset successfully.", "success")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/create_exam', methods=['POST'])
@login_required
@admin_required
def create_exam():
    try:
        start_dt = datetime.strptime(request.form.get('start_time'), '%Y-%m-%dT%H:%M')
        new_ex = Exam(title=request.form.get('title'), duration=int(request.form.get('duration')), start_time=start_dt)
        db.session.add(new_ex)
        db.session.commit()
        flash("Exam created successfully!", "success")
    except Exception as e:
        flash(f"Error: {e}", "danger")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/edit_exam/<int:exam_id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_exam(exam_id):
    exam = db.session.get(Exam, exam_id)
    if request.method == 'POST':
        exam.title = request.form.get('title')
        exam.duration = int(request.form.get('duration'))
        exam.start_time = datetime.strptime(request.form.get('start_time'), '%Y-%m-%dT%H:%M')
        db.session.commit()
        flash("Exam updated!", "success")
        return redirect(url_for('admin_dashboard'))
    return render_template('edit_exam.html', exam=exam)

@app.route('/admin/delete_exam/<int:exam_id>')
@login_required
@admin_required
def delete_exam(exam_id):
    exam = db.session.get(Exam, exam_id)
    if exam:
        db.session.delete(exam)
        db.session.commit()
        flash("Exam deleted.", "warning")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/add_question/<int:exam_id>', methods=['POST'])
@login_required
@admin_required
def add_question(exam_id):
    q = Question(text=request.form.get('text'), option_a=request.form.get('a'), 
                 option_b=request.form.get('b'), option_c=request.form.get('c'), 
                 option_d=request.form.get('d'), correct_answer=request.form.get('correct'), 
                 exam_id=exam_id)
    db.session.add(q)
    db.session.commit()
    flash("Question added!", "success")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/post_announcement', methods=['POST'])
@login_required
@admin_required
def post_announcement():
    message = request.form.get('message')
    if message:
        new_ann = Announcement(message=message)
        db.session.add(new_ann)
        db.session.commit()
        flash("Announcement posted!", "success")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/delete_student/<int:student_id>')
@login_required
@admin_required
def delete_student(student_id):
    student = db.session.get(User, student_id)
    if student and not student.is_admin:
        db.session.delete(student)
        db.session.commit()
        flash("Student removed.", "warning")
    return redirect(url_for('admin_dashboard'))

# --- STUDENT ROUTES --- (Kept as per your original)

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
        new_reply = Reply(content=content, announcement_id=ann_id, student_id=current_user.id)
        db.session.add(new_reply)
        db.session.commit()
    return redirect(url_for('student_dashboard'))

@app.route('/take_exam/<int:exam_id>')
@login_required
def take_exam(exam_id):
    exam = db.session.get(Exam, exam_id)
    if not exam or not exam.questions:
        flash("Exam not ready!")
        return redirect(url_for('student_dashboard'))
    if datetime.now() < exam.start_time:
        flash(f"Exam starts at {exam.start_time.strftime('%H:%M')}.", "warning")
        return redirect(url_for('student_dashboard'))
    if exam.is_expired:
        flash("This exam session has closed.", "danger")
        return redirect(url_for('student_dashboard'))
    existing = Result.query.filter_by(student_id=current_user.id, exam_id=exam_id).first()
    if existing:
        flash("You have already completed this exam.", "info")
        return redirect(url_for('student_dashboard'))
    
    shuffled_questions = random.sample(exam.questions, len(exam.questions))
    end_time = datetime.now() + timedelta(minutes=exam.duration)
    return render_template('take_exam.html', exam=exam, questions=shuffled_questions, end_time=end_time.isoformat())

@app.route('/submit_exam/<int:exam_id>', methods=['POST'])
@login_required
def submit_exam(exam_id):
    exam = db.session.get(Exam, exam_id)
    if exam.is_expired:
        flash("Submission failed: Time expired.", "danger")
        return redirect(url_for('student_dashboard'))
    score = 0
    res = Result(score=0, total=len(exam.questions), student_id=current_user.id, exam_id=exam_id)
    db.session.add(res)
    db.session.flush() 
    for q in exam.questions:
        user_choice = request.form.get(f'q{q.id}')
        is_correct = (user_choice == q.correct_answer)
        if is_correct: score += 1
        ans = StudentAnswer(result_id=res.id, question_id=q.id, chosen_option=user_choice, is_correct=is_correct)
        db.session.add(ans)
    res.score = score
    db.session.commit()
    return redirect(url_for('view_result', result_id=res.id))

@app.route('/view_result/<int:result_id>')
@login_required
def view_result(result_id):
    result = db.session.get(Result, result_id)
    if not result or result.student_id != current_user.id:
        return redirect(url_for('student_dashboard'))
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