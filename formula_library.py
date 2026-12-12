"""Grade-scoped formula topics, with curator editing and protected images."""
import imghdr
import secrets
from functools import wraps
from flask import Blueprint, abort, flash, redirect, render_template, request, session, Response, url_for
from flask_login import current_user
from grade_access import GRADES


def init_formula_library(app, core):
    if 'formula_library' in app.blueprints:
        return
    db = core.db

    class FormulaTopic(db.Model):
        __tablename__ = 'formula_topic'
        id = db.Column(db.Integer, primary_key=True)
        category = db.Column(db.String(50), nullable=False, index=True)
        title = db.Column(db.String(200), nullable=False)
        body = db.Column(db.Text, nullable=False, default='')
        position = db.Column(db.Integer, nullable=False, default=0)
        source_key = db.Column(db.String(120), unique=True)
        source_label = db.Column(db.String(200), nullable=False, default='')
        archived = db.Column(db.Boolean, nullable=False, default=False)
        images = db.relationship('FormulaImage', cascade='all, delete-orphan', order_by='FormulaImage.position')

    class FormulaImage(db.Model):
        __tablename__ = 'formula_image'
        id = db.Column(db.Integer, primary_key=True)
        topic_id = db.Column(db.Integer, db.ForeignKey('formula_topic.id'), nullable=False)
        position = db.Column(db.Integer, nullable=False, default=0)
        data = db.Column(db.LargeBinary, nullable=False)
        mime = db.Column(db.String(30), nullable=False)

    app.extensions['formula_models'] = (FormulaTopic, FormulaImage)
    with app.app_context():
        db.create_all()
    bp = Blueprint('formula_library', __name__)

    def curator():
        return bool(session.get('is_curator'))

    def protected(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated and not curator():
                return redirect(url_for('login', next=request.path))
            return fn(*args, **kwargs)
        return wrapped

    def curator_only(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not curator():
                abort(403)
            if request.method == 'POST':
                token = session.get('workspace_csrf', '')
                if not token or not secrets.compare_digest(token, request.form.get('csrf_token', '')):
                    abort(403)
            return fn(*args, **kwargs)
        return wrapped

    def category():
        grade = app.extensions['student_grade_access']()
        selected = request.args.get('category', grade or 'math-literacy')
        if grade is not None and (not grade or selected != grade):
            abort(403)
        if selected not in dict(GRADES):
            abort(400)
        return selected

    @bp.get('/formulas')
    @protected
    def library():
        selected = category()
        topics = FormulaTopic.query.filter_by(category=selected, archived=False).order_by(FormulaTopic.position, FormulaTopic.id).all()
        return render_template('formulas.html', topics=topics, selected=selected, grades=GRADES,
                               is_manager=curator(), manage=False)

    @bp.get('/formula-image/<int:image_id>')
    @protected
    def image(image_id):
        item = db.session.get(FormulaImage, image_id)
        if not item:
            abort(404)
        topic = db.session.get(FormulaTopic, item.topic_id)
        grade = app.extensions['student_grade_access']()
        if (grade is not None and topic.category != grade) or (topic.archived and not curator()):
            abort(403)
        return Response(item.data, mimetype=item.mime, headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})

    @bp.get('/curator/formulas')
    @curator_only
    def manage():
        selected = category()
        topics = FormulaTopic.query.filter_by(category=selected).order_by(FormulaTopic.archived, FormulaTopic.position, FormulaTopic.id).all()
        return render_template('formulas.html', topics=topics, selected=selected, grades=GRADES,
                               is_manager=True, manage=True)

    @bp.route('/curator/formulas/new', methods=['GET', 'POST'])
    @bp.route('/curator/formulas/<int:topic_id>/edit', methods=['GET', 'POST'])
    @curator_only
    def edit(topic_id=None):
        topic = db.session.get(FormulaTopic, topic_id) if topic_id else None
        if topic_id and topic is None:
            abort(404)
        error = ''
        values = request.form if request.method == 'POST' else (topic or {'category': request.args.get('category', ''), 'position': 0})
        if request.method == 'POST':
            title = request.form.get('title', '').strip()
            body = request.form.get('body', '').strip()
            grade = request.form.get('category', '')
            try:
                position = int(request.form.get('position', '0'))
                if not 0 <= position <= 10000:
                    raise ValueError()
            except ValueError:
                position = 0
                error = 'Реттік нөмір 0–10000 аралығында болуы керек.'
            remove_images = request.form.get('remove_images') == '1'
            images = []
            files = [f for f in request.files.getlist('images') if f.filename]
            if len(files) > 6:
                error = 'Бір ретте ең көбі 6 сурет қосуға болады.'
            for f in files[:6]:
                data = f.read(5 * 1024 * 1024 + 1)
                kind = imghdr.what(None, h=data)
                if len(data) > 5 * 1024 * 1024 or kind not in ('png', 'jpeg', 'webp'):
                    error = 'PNG, JPG немесе WebP суретін таңдаңыз. Әр файл 5 МБ-тан аспауы керек.'
                    break
                images.append((data, {'png': 'image/png', 'jpeg': 'image/jpeg', 'webp': 'image/webp'}[kind]))
            if grade not in dict(GRADES) or not 1 <= len(title) <= 200 or len(body) > 30000:
                error = 'Сыныпты таңдаңыз және тақырыпты дұрыс толтырыңыз (ең көбі 200 таңба). Мәтін: ең көбі 30 000 таңба.'
            if not body and not images and not (topic and topic.images and not remove_images):
                error = 'Формула мәтінін жазыңыз немесе сурет қосыңыз.'
            if not error:
                if topic is None:
                    topic = FormulaTopic()
                    db.session.add(topic)
                topic.category, topic.title, topic.body, topic.position = grade, title, body, position
                if remove_images:
                    topic.images.clear()
                start = max((im.position for im in topic.images), default=-1) + 1
                for i, (data, mime) in enumerate(images):
                    topic.images.append(FormulaImage(position=start+i, data=data, mime=mime))
                db.session.commit()
                flash('Формула сақталды.', 'success')
                return redirect(url_for('.manage', category=grade, _anchor='topic-'+str(topic.id)))
        return render_template('formula_edit.html', topic=topic, values=values, grades=GRADES, error=error)

    @bp.post('/curator/formulas/<int:topic_id>/visibility')
    @curator_only
    def visibility(topic_id):
        topic = db.session.get(FormulaTopic, topic_id)
        if not topic:
            abort(404)
        topic.archived = request.form.get('archived') == '1'
        db.session.commit()
        flash('Формула жасырылды.' if topic.archived else 'Формула қайта жарияланды.', 'success')
        return redirect(url_for('.manage', category=topic.category))

    app.register_blueprint(bp)
