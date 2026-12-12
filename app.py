from flask import (
    Flask,
    render_template,
    redirect,
    url_for,
    request,
    flash,
    session
)

from flask_sqlalchemy import SQLAlchemy

from flask_login import (
    LoginManager,
    UserMixin,
    login_user,
    login_required,
    logout_user,
    current_user
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from werkzeug.utils import secure_filename

from flask import send_from_directory

import os
from datetime import datetime, timedelta




# =========================================================
# FLASK APP & CONFIG
# =========================================================

from pathlib import Path
DATA_ROOT = Path(os.environ.get('MATHED_DATA_DIR', str(Path(__file__).resolve().parent / 'data'))).resolve()
DATA_ROOT.mkdir(parents=True, exist_ok=True)
app = Flask(__name__, instance_path=str(DATA_ROOT))

app.config["SECRET_KEY"] = os.environ['SECRET_KEY']

app.config["SQLALCHEMY_DATABASE_URI"] = 'sqlite:///' + (DATA_ROOT / 'database.db').as_posix()

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False


# =========================================================
# UPLOAD FOLDER
# =========================================================

UPLOAD_FOLDER = str(DATA_ROOT / 'uploads')

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


os.makedirs(
    os.path.join(UPLOAD_FOLDER, "videos"),
    exist_ok=True
)

os.makedirs(
    os.path.join(UPLOAD_FOLDER, "pdf"),
    exist_ok=True
)

os.makedirs(
    os.path.join(UPLOAD_FOLDER, "documents"),
    exist_ok=True
)


# =========================================================
# DATABASE
# =========================================================

db = SQLAlchemy(app)


# =========================================================
# LOGIN MANAGER
# =========================================================

login_manager = LoginManager()

login_manager.init_app(app)

login_manager.login_view = "login"


# =========================================================
# USER MODEL
# =========================================================

class User(UserMixin, db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    name = db.Column(
        db.String(100),
        nullable=False
    )

    email = db.Column(
        db.String(120),
        unique=True,
        nullable=False
    )

    password = db.Column(
        db.String(255),
        nullable=False
    )

    role = db.Column(
        db.String(20),
        default="student"
    )


# =========================================================
# MATERIAL MODEL
# =========================================================

class Material(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    title = db.Column(
        db.String(200),
        nullable=False
    )

    category = db.Column(
        db.String(50),
        nullable=False
    )

    file_type = db.Column(
        db.String(20),
        nullable=False
    )

    file_path = db.Column(
        db.String(300),
        nullable=True
    )

    parent_id = db.Column(
        db.Integer,
        db.ForeignKey("material.id"),
        nullable=True
    )


# =========================================================
# QUESTION MODEL
# =========================================================

class Question(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    category = db.Column(
        db.String(50),
        nullable=False
    )

    question_text = db.Column(
        db.String(500),
        nullable=False
    )

    option1 = db.Column(
        db.String(200),
        nullable=False
    )

    option2 = db.Column(
        db.String(200),
        nullable=False
    )

    option3 = db.Column(
        db.String(200),
        nullable=False
    )

    option5 = db.Column(db.String(200), nullable=False, default='')

    option4 = db.Column(
        db.String(200),
        nullable=False
    )

    correct_answer = db.Column(
        db.Integer,
        nullable=False
    )


# =========================================================
# TEST RESULT MODEL
# =========================================================

class TestResult(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    category = db.Column(
        db.String(50),
        nullable=False
    )

    score = db.Column(
        db.Integer,
        nullable=False
    )

    total = db.Column(
        db.Integer,
        nullable=False
    )


# =========================================================
# COURSE MODULE MODEL
# =========================================================

class CourseModule(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    title = db.Column(
        db.String(200),
        nullable=False
    )

    description = db.Column(
        db.String(500),
        nullable=True
    )

    category = db.Column(
        db.String(50),
        nullable=False
    )

    order_number = db.Column(
        db.Integer,
        default=1
    )


# =========================================================
# COURSE LESSON MODEL
# =========================================================

class CourseLesson(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    module_id = db.Column(
        db.Integer,
        db.ForeignKey("course_module.id"),
        nullable=False
    )

    title = db.Column(
        db.String(200),
        nullable=False
    )

    material_id = db.Column(
        db.Integer,
        db.ForeignKey("material.id"),
        nullable=True
    )

    order_number = db.Column(
        db.Integer,
        default=1
    )


# =========================================================
# STUDENT STATS MODEL
# =========================================================

class StudentStats(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        unique=True,
        nullable=False
    )

    xp = db.Column(
        db.Integer,
        default=0,
        nullable=False
    )

    level = db.Column(
        db.Integer,
        default=1,
        nullable=False
    )

    streak = db.Column(
        db.Integer,
        default=0,
        nullable=False
    )

    last_activity = db.Column(
        db.String(20),
        nullable=True
    )


# =========================================================
# BADGE MODEL
# =========================================================

class Badge(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    name = db.Column(
        db.String(100),
        nullable=False
    )

    description = db.Column(
        db.String(300),
        nullable=True
    )

    icon = db.Column(
        db.String(20),
        nullable=True
    )

    created_at = db.Column(
        db.String(30),
        nullable=True
    )


# =========================================================
# XP TRANSACTION MODEL
# Апталық рейтинг үшін
# =========================================================

class XPTransaction(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    amount = db.Column(
        db.Integer,
        nullable=False
    )

    reason = db.Column(
        db.String(200),
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.now
    )


# =========================================================
# NOTIFICATION MODEL
# =========================================================

class Notification(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    title = db.Column(
        db.String(200),
        nullable=False
    )

    message = db.Column(
        db.String(500),
        nullable=False
    )

    date = db.Column(
        db.String(50),
        nullable=False
    )


# =========================================================
# LOGIN USER LOADER
# =========================================================

@login_manager.user_loader
def load_user(user_id):

    return db.session.get(
        User,
        int(user_id)
    )


# =========================================================
# XP SYSTEM
# =========================================================

def get_student_stats(user_id):

    stats = StudentStats.query.filter_by(
        user_id=user_id
    ).first()

    if not stats:

        stats = StudentStats(
            user_id=user_id,
            xp=0,
            level=1,
            streak=0
        )

        db.session.add(stats)

        db.session.commit()

    return stats


# =========================================================
# LEVEL CALCULATION
# =========================================================

def calculate_level(xp):

    if xp >= 5000:
        return 10

    elif xp >= 4000:
        return 9

    elif xp >= 3000:
        return 8

    elif xp >= 2200:
        return 7

    elif xp >= 1500:
        return 6

    elif xp >= 1000:
        return 5

    elif xp >= 650:
        return 4

    elif xp >= 350:
        return 3

    elif xp >= 100:
        return 2

    return 1


# =========================================================
# ADD XP
# =========================================================

def add_xp(
    user_id,
    amount,
    reason="Оқу белсенділігі"
):

    stats = get_student_stats(
        user_id
    )

    stats.xp += amount

    stats.level = calculate_level(
        stats.xp
    )

    transaction = XPTransaction(
        user_id=user_id,
        amount=amount,
        reason=reason
    )

    db.session.add(transaction)

    db.session.commit()

    return stats


# =========================================================
# DAILY STREAK
# =========================================================

def update_streak(user_id):

    stats = get_student_stats(
        user_id
    )

    today = datetime.now().date()

    today_string = today.strftime(
        "%Y-%m-%d"
    )

    # Бір күнде бірнеше рет жаңартпау
    if stats.last_activity:

        last_date = datetime.strptime(
            stats.last_activity,
            "%Y-%m-%d"
        ).date()

        if last_date == today:

            return stats

        if last_date == today - timedelta(days=1):

            stats.streak += 1

        else:

            stats.streak = 1

    else:

        stats.streak = 1

    stats.last_activity = today_string

    db.session.commit()

    return stats


# =========================================================
# BADGE SYSTEM
# =========================================================

def give_badge(
    user_id,
    name,
    description,
    icon
):

    existing = Badge.query.filter_by(
        user_id=user_id,
        name=name
    ).first()

    if existing:

        return

    badge = Badge(
        user_id=user_id,
        name=name,
        description=description,
        icon=icon,
        created_at=datetime.now().strftime(
            "%Y-%m-%d"
        )
    )

    db.session.add(badge)

    db.session.commit()


# =========================================================
# AI MATH ASSISTANT
# =========================================================

def generate_math_answer(question):

    question = question.strip()

    if not question:
        return "Сұрақ жазыңыз."

    # Қазір тест ретінде қарапайым жауаптар
    # Кейін мұның орнына нақты AI API қосамыз.

    if "2x + 5 = 15" in question:

        return """
        2x + 5 = 15

        1-қадам:
        5 санын оң жаққа өткіземіз.

        2x = 15 - 5

        2-қадам:
        2x = 10

        3-қадам:
        Екі жақты 2-ге бөлеміз.

        x = 5

        Жауабы: x = 5
        """

    return """
    Бұл есепті талдау үшін AI жүйесі қажет.

    Қазір MathEd AI Assistant тест режимінде жұмыс істеп тұр.
    Келесі қадамда нақты AI моделін қосамыз.
    """


# =========================================================
# HOME
# =========================================================

@app.route("/")
def home():

    return render_template(
        "index.html"
    )



# =========================================================
# PUBLIC REGISTRATION IS DISABLED
# =========================================================

@app.route(
    "/register",
    methods=["GET", "POST"]
)
def register():
    # Бұл маршрут бұрыннан сақталды, бірақ ол енді ешқашан
    # пайдаланушы жасамайды. Аккаунтты тек куратор қоса алады.
    flash(
        "Оқушы аккаунтын тек куратор жасайды. Логин мен парольді куратордан алыңыз.",
        "error"
    )

    return redirect(
        url_for("login")
    )


# =========================================================
# LOGIN
# =========================================================

@app.route(
    "/login",
    methods=["GET", "POST"]
)
def login():

    if request.method == "POST":

        username = request.form.get(
            "username",
            ""
        ).strip()

        password = request.form.get(
            "password"
        )

        user = User.query.filter_by(
            # Дерекқордың бар құрылымын бұзбау үшін логин
            # бұрыннан бар email өрісінде сақталады.
            email=username
        ).first()

        if user and check_password_hash(
            user.password,
            password
        ):

            login_user(user)

            if user.role == "admin":

                return redirect(
                    url_for("admin")
                )

            elif user.role == "curator":

                return redirect(
                    url_for("curator")
                )

            else:

                return redirect(
                    url_for("dashboard")
                )

        flash(
            "Логин немесе пароль қате!",
            "error"
        )

    return render_template(
        "login.html"
    )


# =========================================================
# DASHBOARD
# =========================================================

@app.route("/dashboard")
@login_required
def dashboard():

    # The maintained handler is installed by run_with_chat.py.
    from flask import abort
    abort(503, description="Application modules are not initialized.")


# =========================================================
# ADMIN
# =========================================================

@app.route("/admin")
@login_required
def admin():

    if current_user.role != "admin":

        flash(
            "Бұл бөлімге кіруге рұқсатыңыз жоқ!",
            "error"
        )

        return redirect(
            url_for("dashboard")
        )

    students_count = User.query.filter_by(
        role="student"
    ).count()

    curators_count = User.query.filter_by(
        role="curator"
    ).count()

    materials_count = Material.query.count()

    questions_count = Question.query.count()

    return render_template(
        "admin.html",
        students_count=students_count,
        curators_count=curators_count,
        materials_count=materials_count,
        questions_count=questions_count
    )


# =========================================================
# LESSONS
# =========================================================

@app.route("/lessons")
@login_required
def lessons():

    # The maintained handler is installed by run_with_chat.py.
    from flask import abort
    abort(503, description="Application modules are not initialized.")


# =========================================================
# COURSES
# =========================================================

@app.route("/courses")
@login_required
def courses():

    # The maintained handler is installed by run_with_chat.py.
    from flask import abort
    abort(503, description="Application modules are not initialized.")


# =========================================================
# PROFILE
# =========================================================

@app.route("/profile")
@login_required
def profile():

    return render_template(
        "profile.html"
    )


# =========================================================
# STUDENT STATISTICS
# =========================================================

@app.route("/stats")
@login_required
def stats():

    student_stats = get_student_stats(
        current_user.id
    )

    level_limits = {
        1: 100,
        2: 350,
        3: 650,
        4: 1000,
        5: 1500,
        6: 2200,
        7: 3000,
        8: 4000,
        9: 5000,
        10: 5000
    }

    level_starts = {
        1: 0,
        2: 100,
        3: 350,
        4: 650,
        5: 1000,
        6: 1500,
        7: 2200,
        8: 3000,
        9: 4000,
        10: 5000
    }

    next_level_xp = level_limits.get(
        student_stats.level,
        5000
    )

    current_level_start = level_starts.get(
        student_stats.level,
        0
    )

    if next_level_xp > current_level_start:

        progress_percent = (
            (
                student_stats.xp
                - current_level_start
            )
            /
            (
                next_level_xp
                - current_level_start
            )
        ) * 100

    else:

        progress_percent = 100

    progress_percent = max(
        0,
        min(
            100,
            progress_percent
        )
    )

    badges = Badge.query.filter_by(
        user_id=current_user.id
    ).all()

    return render_template(
        "stats.html",
        stats=student_stats,
        next_level_xp=next_level_xp,
        progress_percent=progress_percent,
        badges=badges
    )


# =========================================================
# LOGOUT
# =========================================================

@app.route("/logout")
@login_required
def logout():

    logout_user()

    return redirect(
        url_for("home")
    )


# =========================================================
# CURATOR LOGIN
# =========================================================

@app.route(
    "/curator-login",
    methods=["GET", "POST"]
)
def curator_login():

    if request.method == "POST":

        username = request.form.get(
            "username"
        )

        password = request.form.get(
            "password"
        )

        if (
            username == os.environ['CURATOR_LOGIN']
            and password == os.environ['CURATOR_PASSWORD']
        ):

            session["is_curator"] = True

            flash(
                "Куратор кабинетіне қош келдіңіз!",
                "success"
            )

            return redirect(
                url_for("curator")
            )

        flash(
            "Логин немесе пароль қате!",
            "error"
        )

    return render_template(
        "curator_login.html"
    )


# =========================================================
# CURATOR
# =========================================================

@app.route("/curator")
def curator():

    if not session.get(
        "is_curator"
    ):

        return redirect(
            url_for("curator_login")
        )

    students = User.query.filter_by(
        role="student"
    ).all()

    materials = Material.query.all()

    return render_template(
        "curator.html",
        students=students,
        materials=materials
    )


# =========================================================
# CURATOR LOGOUT
# =========================================================

@app.route("/curator-logout")
def curator_logout():

    session.pop(
        "is_curator",
        None
    )

    return redirect(
        url_for("home")
    )


# =========================================================
# ADD STUDENT (CURATOR ONLY)
# =========================================================

@app.route(
    "/add-student",
    methods=["POST"]
)
def add_student():

    if not session.get(
        "is_curator"
    ):

        return redirect(
            url_for("curator_login")
        )

    name = request.form.get(
        "name",
        ""
    ).strip()

    username = request.form.get(
        "username",
        ""
    ).strip()

    password = request.form.get(
        "password",
        ""
    )

    if not name or not username or not password:

        flash(
            "Аты-жөні, логин және пароль міндетті.",
            "error"
        )

        return redirect(
            url_for("curator")
        )

    if len(username) < 3:

        flash(
            "Логин кемінде 3 таңбадан тұруы керек.",
            "error"
        )

        return redirect(
            url_for("curator")
        )

    if len(password) < 6:

        flash(
            "Пароль кемінде 6 таңбадан тұруы керек.",
            "error"
        )

        return redirect(
            url_for("curator")
        )

    existing_user = User.query.filter_by(
        email=username
    ).first()

    if existing_user:

        flash(
            "Бұл логин бос емес. Басқа логин таңдаңыз.",
            "error"
        )

        return redirect(
            url_for("curator")
        )

    new_student = User(
        name=name,
        # Қазіргі базада жеке username бағаны жоқ. Сол себепті
        # логин email өрісінде сақталады, ал экранда тек "Логин" деп көрсетіледі.
        email=username,
        password=generate_password_hash(
            password
        ),
        role="student"
    )

    db.session.add(
        new_student
    )

    # Оқушы ID-сін commit жасамай-ақ аламыз және екі жазбаны
    # бір транзакциямен сақтаймыз.
    db.session.flush()

    db.session.add(
        StudentStats(
            user_id=new_student.id,
            xp=0,
            level=1,
            streak=0
        )
    )

    db.session.commit()

    flash(
        f"{name} оқушысы сәтті қосылды.",
        "success"
    )

    return redirect(
        url_for("curator")
    )


# =========================================================
# DELETE STUDENT
# =========================================================

@app.route(
    "/delete-student/<int:id>",
    methods=["POST"]
)
def delete_student(id):

    if not session.get(
        "is_curator"
    ):

        return redirect(
            url_for("curator_login")
        )

    student = User.query.filter_by(
        id=id,
        role="student"
    ).first()

    if student:

        # Статистиканы өшіру
        student_stats = StudentStats.query.filter_by(
            user_id=id
        ).first()

        if student_stats:

            db.session.delete(
                student_stats
            )

        # Badge өшіру
        badges = Badge.query.filter_by(
            user_id=id
        ).all()

        for badge in badges:

            db.session.delete(
                badge
            )

        # XP тарихын өшіру
        xp_transactions = XPTransaction.query.filter_by(
            user_id=id
        ).all()

        for transaction in xp_transactions:

            db.session.delete(
                transaction
            )

        # Test нәтижелерін өшіру
        results = TestResult.query.filter_by(
            user_id=id
        ).all()

        for result in results:

            db.session.delete(
                result
            )

        db.session.delete(
            student
        )

        db.session.commit()

        flash(
            "Оқушы сәтті өшірілді!",
            "success"
        )

    return redirect(
        url_for("curator")
    )


# =========================================================
# ADD MATERIAL
# =========================================================

@app.route(
    "/add-material",
    methods=["POST"]
)
def add_material():

    if not session.get(
        "is_curator"
    ):

        return redirect(
            url_for("curator_login")
        )

    title = request.form.get(
        "title"
    )

    category = request.form.get(
        "category"
    )

    file_type = request.form.get(
        "file_type"
    )

    parent_id = request.form.get(
        "parent_id"
    )

    file_path = ""

    if file_type == "link":

        file_path = request.form.get(
            "link_url"
        )

    else:

        file = request.files.get(
            "file"
        )

        if file and file.filename != "":

            filename = secure_filename(
                file.filename
            )

            if file_type == "video":

                subfolder = "videos"

            elif file_type == "pdf":

                subfolder = "pdf"

            else:

                subfolder = "documents"

            save_dir = os.path.join(
                app.config["UPLOAD_FOLDER"],
                subfolder
            )

            os.makedirs(
                save_dir,
                exist_ok=True
            )

            file.save(
                os.path.join(
                    save_dir,
                    filename
                )
            )

            file_path = (
                f"/uploads/"
                f"{subfolder}/"
                f"{filename}"
            )

    new_material = Material(
        title=title,
        category=category,
        file_type=file_type,
        file_path=file_path,
        parent_id=(
            int(parent_id)
            if parent_id
            else None
        )
    )

    db.session.add(
        new_material
    )

    db.session.commit()

    flash(
        "Материал сәтті қосылды!",
        "success"
    )

    return redirect(
        url_for("curator")
    )


# =========================================================
# DELETE MATERIAL
# =========================================================

@app.route(
    "/delete-material/<int:id>"
)
def delete_material(id):

    if not session.get(
        "is_curator"
    ):

        return redirect(
            url_for("curator_login")
        )

    material = db.session.get(
        Material,
        id
    )

    if material:

        db.session.delete(
            material
        )

        db.session.commit()

        flash(
            "Материал өшірілді!",
            "success"
        )

    return redirect(
        url_for("curator")
    )


# =========================================================
# ADD QUESTION
# =========================================================

@app.route(
    "/add-question",
    methods=["POST"]
)
def add_question():

    # The maintained handler is installed by run_with_chat.py.
    from flask import abort
    abort(503, description="Application modules are not initialized.")


# =========================================================
# TESTS
# =========================================================

@app.route("/tests")
@login_required
def tests():

    # The maintained handler is installed by run_with_chat.py.
    from flask import abort
    abort(503, description="Application modules are not initialized.")


# =========================================================
# SUBMIT TEST
# =========================================================

@app.route(
    "/submit-test",
    methods=["POST"]
)
@login_required
def submit_test():

    # The maintained handler is installed by run_with_chat.py.
    from flask import abort
    abort(503, description="Application modules are not initialized.")


# =========================================================
# WEEKLY LEADERBOARD
# =========================================================

@app.route("/leaderboard")
@login_required
def leaderboard():

    # Осы аптаның дүйсенбісін анықтау
    today = datetime.now()

    start_of_week = (
        today
        - timedelta(
            days=today.weekday()
        )
    ).replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0
    )

    transactions = XPTransaction.query.filter(
        XPTransaction.created_at >= start_of_week
    ).all()

    weekly_xp = {}

    for transaction in transactions:

        if transaction.user_id not in weekly_xp:

            weekly_xp[
                transaction.user_id
            ] = 0

        weekly_xp[
            transaction.user_id
        ] += transaction.amount

    leaderboard_data = []

    for user_id, xp in weekly_xp.items():

        user = db.session.get(
            User,
            user_id
        )

        stats = StudentStats.query.filter_by(
            user_id=user_id
        ).first()

        if user and stats:

            leaderboard_data.append({
                "user": user,
                "stats": stats,
                "weekly_xp": xp
            })

    # XP бойынша сұрыптау
    leaderboard_data.sort(
        key=lambda x: x["weekly_xp"],
        reverse=True
    )

    return render_template(
        "leaderboard.html",
        leaderboard=leaderboard_data
    )


# =========================================================
# UPLOADED FILES
# =========================================================

@app.route(
    "/uploads/<path:filename>"
)
@login_required
def uploaded_file(filename):

    download = request.args.get(
        "download",
        "false"
    )

    # Кейбір видео файлдар (мысалы, "mp4") кеңейтімсіз жүктелуі
    # мүмкін. Ондай кезде send_from_directory оларды
    # application/octet-stream деп жібереді де, браузер аудионы
    # дұрыс ойнатпауы ықтимал. Материалдың түріне сай MIME береміз.
    material = Material.query.filter_by(
        file_path=f"/uploads/{filename}"
    ).first()

    mimetype = (
        "video/mp4"
        if material and material.file_type == "video"
        else None
    )

    if download.lower() == "true":

        return send_from_directory(
            app.config["UPLOAD_FOLDER"],
            filename,
            as_attachment=True,
            mimetype=mimetype
        )

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        filename,
        mimetype=mimetype
    )


# =========================================================
# ADD NOTIFICATION
# =========================================================

@app.route(
    "/add-notification",
    methods=["POST"]
)
def add_notification():

    if not session.get(
        "is_curator"
    ):

        return redirect(
            url_for("curator_login")
        )

    title = request.form.get(
        "title"
    )

    message = request.form.get(
        "message"
    )

    date = "Бүгін"

    new_notif = Notification(
        title=title,
        message=message,
        date=date
    )

    db.session.add(
        new_notif
    )

    db.session.commit()

    flash(
        "Хабарландыру сәтті жіберілді!",
        "success"
    )

    return redirect(
        url_for("curator")
    )


# =========================================================
# NOTIFICATIONS
# =========================================================

@app.route("/notifications")
@login_required
def notifications():

    notifs = Notification.query.all()

    return render_template(
        "notifications.html",
        notifications=notifs
    )

# =========================================================
# LEARNING PLAN
# =========================================================

@app.route("/learning-plan")
@login_required
def learning_plan():
    # The maintained handler is installed by run_with_chat.py.
    from flask import abort
    abort(503, description="Application modules are not initialized.")

# =========================================================
# UPDATE PROFILE
# =========================================================

@app.route(
    "/update-profile",
    methods=["POST"]
)
@login_required
def update_profile():

    name = request.form.get(
        "name",
        ""
    ).strip()

    if not name:

        flash(
            "Аты-жөні бос болмауы керек.",
            "error"
        )

        return redirect(
            url_for("profile")
        )

    current_user.name = name

    db.session.commit()

    flash(
        "Профиль деректері сәтті өзгертілді!",
        "success"
    )

    return redirect(
        url_for("profile")
    )


# =========================================================
# INITIALIZE DATABASE
# =========================================================

with app.app_context():
    db.create_all()
    from sqlalchemy import inspect, text
    if 'option5' not in {c['name'] for c in inspect(db.engine).get_columns('question')}:
        with db.engine.begin() as connection:
            connection.execute(text("ALTER TABLE question ADD COLUMN option5 VARCHAR(200) NOT NULL DEFAULT ''"))

# RUN APP
# =========================================================

if __name__ == "__main__":

    app.run(
        debug=True
    )
