"""Class-scoped homework, private uploads and teacher assessment."""
import io
import json
import secrets
import zipfile
import imghdr
from datetime import datetime, timedelta
from pathlib import Path
from flask import Blueprint, request, session, redirect, url_for, render_template, flash, send_file, abort
from flask_login import current_user
from sqlalchemy.exc import IntegrityError
from grade_access import GRADES

ASSESSMENTS = {'low': 'Төмен', 'average': 'Орташа', 'good': 'Жақсы', 'excellent': 'Өте жақсы'}


def init_homework(app, core):
    if 'homework' in app.blueprints:
        return
    db = core.db

    class HomeworkTask(db.Model):
        __tablename__ = 'homework_task'
        id = db.Column(db.Integer, primary_key=True)
        category = db.Column(db.String(50), nullable=False, index=True)
        title = db.Column(db.String(200), nullable=False)
        instructions = db.Column(db.Text, nullable=False)
        due_at = db.Column(db.DateTime, nullable=False)
        created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
        quiz = db.Column(db.Text, nullable=False, default='[]')
        archived = db.Column(db.Boolean, nullable=False, default=False)
        attachments = db.relationship('HomeworkAttachment', cascade='all, delete-orphan', lazy='select')

    class HomeworkAttachment(db.Model):
        __tablename__ = 'homework_attachment'
        id = db.Column(db.Integer, primary_key=True)
        task_id = db.Column(db.Integer, db.ForeignKey('homework_task.id'), nullable=False, index=True)
        name = db.Column(db.String(200), nullable=False)
        mime = db.Column(db.String(100), nullable=False)
        data = db.deferred(db.Column(db.LargeBinary, nullable=False))

    class HomeworkSubmission(db.Model):
        __tablename__ = 'homework_submission'
        __table_args__ = (db.UniqueConstraint('task_id', 'user_id'),)
        id = db.Column(db.Integer, primary_key=True)
        task_id = db.Column(db.Integer, db.ForeignKey('homework_task.id'), nullable=False, index=True)
        user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
        created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
        comment = db.Column(db.Text, nullable=False, default='')
        answers = db.Column(db.Text, nullable=False, default='[]')
        score = db.Column(db.Integer)
        grade = db.Column(db.String(20))
        feedback = db.Column(db.Text, nullable=False, default='')
        graded_at = db.Column(db.DateTime)
        student = db.relationship(core.User, backref=db.backref('homework_submissions', cascade='all, delete-orphan'))
        photos = db.relationship('HomeworkPhoto', cascade='all, delete-orphan', lazy='select')

    class HomeworkPhoto(db.Model):
        __tablename__ = 'homework_photo'
        id = db.Column(db.Integer, primary_key=True)
        submission_id = db.Column(db.Integer, db.ForeignKey('homework_submission.id'), nullable=False, index=True)
        mime = db.Column(db.String(30), nullable=False)
        data = db.deferred(db.Column(db.LargeBinary, nullable=False))

    app.extensions['homework_models'] = (HomeworkTask, HomeworkAttachment, HomeworkSubmission, HomeworkPhoto)
    with app.app_context():
        db.create_all()
    bp = Blueprint('homework', __name__)

    def manager():
        return bool(session.get('is_curator') or (current_user.is_authenticated and current_user.role in ('teacher', 'curator', 'admin')))

    @bp.before_request
    def guard():
        if not manager() and not current_user.is_authenticated:
            return redirect(url_for('login', next=request.path))
        if not manager() and current_user.role != 'student':
            abort(403)
        if request.method == 'POST':
            token = session.get('workspace_csrf', '')
            if not token or not secrets.compare_digest(token, request.form.get('csrf_token', '')):
                abort(403, description='Қауіпсіздік тексеруі аяқталмады. Бетті жаңартып, қайта жіберіңіз.')

    @bp.after_request
    def private(response):
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    @bp.errorhandler(403)
    @bp.errorhandler(404)
    @bp.errorhandler(413)
    def error_page(error):
        messages = {403: 'Бұл тапсырманы ашуға рұқсатыңыз жоқ. Сыныбыңызды немесе кіру деректеріңізді тексеріңіз.', 404: 'Тапсырма немесе файл табылмады.', 413: 'Файлдар көлемі тым үлкен. Кішірек файлдарды таңдаңыз.'}
        return render_template('homework/error.html', message=messages.get(error.code), is_manager=manager()), error.code

    @bp.app_template_filter('homework_date')
    def local_date(value):
        return (value + timedelta(hours=5)).strftime('%d.%m.%Y, %H:%M') if value else ''

    def task_access(task_id):
        task = db.session.get(HomeworkTask, task_id)
        if not task:
            abort(404)
        if not manager() and (not current_user.grade or current_user.grade != task.category or task.archived):
            abort(403)
        return task

    def render(name, **kwargs):
        return render_template('homework/' + name + '.html', is_manager=manager(), grades=GRADES,
                               assessments=ASSESSMENTS, now=datetime.utcnow(), **kwargs)

    @bp.get('/homework')
    def index():
        selected = request.args.get('category', '') if manager() else current_user.grade
        tasks = HomeworkTask.query
        if not manager():
            tasks = tasks.filter_by(category=selected or '__unassigned__', archived=False)
        elif selected in dict(GRADES):
            tasks = tasks.filter_by(category=selected)
        tasks = tasks.order_by(HomeworkTask.archived, HomeworkTask.due_at.desc(), HomeworkTask.id.desc()).all()
        query = HomeworkSubmission.query
        if not manager():
            query = query.filter_by(user_id=current_user.id)
        subs = query.filter(HomeworkSubmission.task_id.in_([t.id for t in tasks])).all() if tasks else []
        own = {s.task_id: s for s in subs}
        counts = {t.id: sum(s.task_id == t.id for s in subs) for t in tasks}
        pending = sum(not s.grade for s in subs)
        return render('index', tasks=tasks, own=own, counts=counts, pending=pending, selected=selected)

    def parse_quiz(raw):
        try:
            questions = json.loads(raw)
            if not isinstance(questions, list) or len(questions) > 50:
                raise ValueError()
            clean = []
            for q in questions:
                text = q['text'].strip()
                options = [s.strip() for s in q['options']]
                correct = q['correct']
                if not (1 <= len(text) <= 3000 and 2 <= len(options) <= 5 and all(1 <= len(s) <= 1000 for s in options)
                        and type(correct) is int and 0 <= correct < len(options)):
                    raise ValueError()
                clean.append(dict(text=text, options=options, correct=correct))
            return clean
        except (ValueError, TypeError, KeyError, AttributeError):
            raise ValueError('Әр сұрақтың мәтінін, 2–5 жауап нұсқасын толтырып, бір дұрыс жауапты белгілеңіз.')

    def documents():
        files = [f for f in request.files.getlist('documents') if f.filename]
        if len(files) > 3:
            raise ValueError('Ең көбі 3 құжат тіркеуге болады.')
        result = []
        for f in files:
            ext = Path(f.filename).suffix.lower()
            data = f.read(10 * 1024 * 1024 + 1)
            valid = False
            if ext == '.pdf':
                valid = data.startswith(b'%PDF-')
            elif ext == '.doc':
                valid = data.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1')
            elif ext == '.docx':
                try:
                    with zipfile.ZipFile(io.BytesIO(data)) as z:
                        valid = '[Content_Types].xml' in z.namelist() and 'word/document.xml' in z.namelist()
                except (zipfile.BadZipFile, ValueError):
                    pass
            if not valid or len(data) > 10 * 1024 * 1024:
                raise ValueError('PDF, DOC немесе DOCX құжатын таңдаңыз. Әр құжат 10 МБ-тан аспауы керек.')
            name = f.filename.replace('\\', '/').split('/')[-1]
            name = ''.join(c for c in name if c.isprintable())[:180]
            mime = {'.pdf': 'application/pdf', '.doc': 'application/msword', '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}[ext]
            result.append(HomeworkAttachment(name=name, mime=mime, data=data))
        return result

    @bp.route('/homework/new', methods=['GET', 'POST'])
    def create():
        if not manager():
            abort(403)
        error, quiz = '', []
        if request.method == 'POST':
            try:
                title = request.form.get('title', '').strip()
                instructions = request.form.get('instructions', '').strip()
                category = request.form.get('category', '')
                if not 1 <= len(title) <= 200 or not 1 <= len(instructions) <= 20000 or category not in dict(GRADES):
                    raise ValueError('Тапсырма атауын, нұсқаулығын және сыныбын толтырыңыз.')
                try:
                    due = datetime.strptime(request.form.get('due_at', ''), '%Y-%m-%dT%H:%M') - timedelta(hours=5)
                    if due <= datetime.utcnow():
                        raise ValueError()
                except ValueError:
                    raise ValueError('Орындалу мерзімін алдағы күн мен уақытқа белгілеңіз.')
                quiz = parse_quiz(request.form.get('quiz', '[]'))
                attached = documents()
                task = HomeworkTask(title=title, instructions=instructions, category=category, due_at=due, quiz=json.dumps(quiz, ensure_ascii=False), attachments=attached)
                db.session.add(task)
                db.session.commit()
                flash('Үй тапсырмасы жарияланды. Оны таңдалған сыныптың оқушылары көре алады.', 'success')
                return redirect(url_for('.detail', task_id=task.id))
            except ValueError as exc:
                error = str(exc)
                try:
                    quiz = parse_quiz(request.form.get('quiz', '[]'))
                except ValueError:
                    quiz = []
        return render('create', error=error, values=request.form, quiz=quiz)

    @bp.route('/homework/<int:task_id>', methods=['GET', 'POST'])
    def detail(task_id):
        task = task_access(task_id)
        questions = json.loads(task.quiz)
        submission = None if manager() else HomeworkSubmission.query.filter_by(task_id=task.id, user_id=current_user.id).first()
        error = ''
        if request.method == 'POST':
            if manager():
                abort(403)
            if submission:
                flash('Бұл тапсырма жіберілген. Мұғалімнің бағасын осы жерден көре аласыз.', 'success')
                return redirect(url_for('.detail', task_id=task.id))
            try:
                comment = request.form.get('comment', '').strip()
                if len(comment) > 5000:
                    raise ValueError('Пікір 5000 таңбадан аспауы керек.')
                answers = []
                for i, q in enumerate(questions):
                    try:
                        answer = int(request.form.get('answer_' + str(i), ''))
                        if not 0 <= answer < len(q['options']):
                            raise ValueError()
                    except ValueError:
                        raise ValueError('Тесттің барлық сұрағына жауап беріңіз.')
                    answers.append(answer)
                files = [f for f in request.files.getlist('photos') if f.filename]
                if not questions and not files:
                    raise ValueError('Орындалған жұмыстың кемінде бір суретін тіркеңіз.')
                if len(files) > 5:
                    raise ValueError('Ең көбі 5 сурет жіберуге болады.')
                photos = []
                for f in files:
                    data = f.read(5 * 1024 * 1024 + 1)
                    kind = imghdr.what(None, h=data)
                    if Path(f.filename).suffix.lower() not in ('.png', '.jpg', '.jpeg') or kind not in ('png', 'jpeg') or len(data) > 5 * 1024 * 1024:
                        raise ValueError('PNG немесе JPG суретін таңдаңыз. Әр сурет 5 МБ-тан аспауы керек.')
                    photos.append(HomeworkPhoto(data=data, mime='image/png' if kind == 'png' else 'image/jpeg'))
                submission = HomeworkSubmission(task_id=task.id, user_id=current_user.id, comment=comment,
                    answers=json.dumps(answers), score=sum(a == q['correct'] for a, q in zip(answers, questions)) if questions else None, photos=photos)
                db.session.add(submission)
                db.session.commit()
                flash('Жұмысыңыз мұғалімге жіберілді!', 'success')
                return redirect(url_for('.detail', task_id=task.id))
            except ValueError as exc:
                error = str(exc)
                submission = None
            except IntegrityError:
                db.session.rollback()
                return redirect(url_for('.detail', task_id=task.id))
        subs = HomeworkSubmission.query.filter_by(task_id=task.id).order_by(HomeworkSubmission.created_at.desc()).all() if manager() else []
        # Only expose answer keys to staff or to the student after submission.
        shown_questions = questions if manager() or submission else [{k: v for k, v in q.items() if k != 'correct'} for q in questions]
        return render('detail', task=task, questions=shown_questions, submission=submission, submissions=subs,
                      answers=json.loads(submission.answers) if submission else [], error=error)

    @bp.get('/homework/document/<int:file_id>')
    def document(file_id):
        file = db.session.get(HomeworkAttachment, file_id)
        if not file:
            abort(404)
        task_access(file.task_id)
        return send_file(io.BytesIO(file.data), mimetype=file.mime, as_attachment=True, download_name=file.name, max_age=0)

    @bp.get('/homework/photo/<int:photo_id>')
    def photo(photo_id):
        image = db.session.get(HomeworkPhoto, photo_id)
        if not image:
            abort(404)
        submission = db.session.get(HomeworkSubmission, image.submission_id)
        task_access(submission.task_id)
        if not manager() and submission.user_id != current_user.id:
            abort(403)
        return send_file(io.BytesIO(image.data), mimetype=image.mime, max_age=0)

    @bp.route('/homework/submission/<int:submission_id>', methods=['GET', 'POST'])
    def review(submission_id):
        if not manager():
            abort(403)
        submission = db.session.get(HomeworkSubmission, submission_id)
        if not submission:
            abort(404)
        task = task_access(submission.task_id)
        error = ''
        if request.method == 'POST':
            grade, feedback = request.form.get('grade', ''), request.form.get('feedback', '').strip()
            if grade not in ASSESSMENTS or len(feedback) > 5000:
                error = 'Бағалау деңгейін таңдаңыз. Пікір 5000 таңбадан аспауы керек.'
            else:
                submission.grade, submission.feedback, submission.graded_at = grade, feedback, datetime.utcnow()
                db.session.commit()
                flash('Баға мен пікір сақталды. Оқушы оларды өз бөлімінен көре алады.', 'success')
                return redirect(url_for('.review', submission_id=submission.id))
        return render('review', task=task, submission=submission, questions=json.loads(task.quiz), answers=json.loads(submission.answers), error=error)

    @bp.post('/homework/<int:task_id>/archive')
    def archive(task_id):
        if not manager():
            abort(403)
        task = task_access(task_id)
        task.archived = request.form.get('archived') == '1'
        db.session.commit()
        flash('Тапсырма мұрағатқа көшірілді.' if task.archived else 'Тапсырма қайта жарияланды.', 'success')
        return redirect(url_for('.detail', task_id=task.id))

    app.register_blueprint(bp)
