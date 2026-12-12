"""Private student-to-curator conversations. No third-party messaging service."""
import secrets
from datetime import datetime, timedelta
from flask import Blueprint, request, session, redirect, url_for, render_template, jsonify, abort, flash
from flask_login import current_user
from sqlalchemy import func, case
from sqlalchemy.exc import IntegrityError
from grade_access import GRADES


def init_messaging(app, core):
    if 'messaging' in app.blueprints:
        return
    db = core.db

    class DirectMessage(db.Model):
        __tablename__ = 'direct_message'
        id = db.Column(db.Integer, primary_key=True)
        student_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
        sender = db.Column(db.String(10), nullable=False)
        body = db.Column(db.Text, nullable=False)
        created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
        read_at = db.Column(db.DateTime)
        nonce = db.Column(db.String(80), unique=True, nullable=False)
        student = db.relationship(core.User, backref=db.backref('direct_messages', cascade='all, delete-orphan'))
        __table_args__ = (db.Index('ix_direct_thread_id', 'student_id', 'id'),
                          db.Index('ix_direct_unread', 'student_id', 'sender', 'read_at'))

    app.extensions['messaging_model'] = DirectMessage
    with app.app_context():
        db.create_all()
    bp = Blueprint('messaging', __name__)

    def manager():
        return bool(session.get('is_curator') or (current_user.is_authenticated and current_user.role in ('curator', 'teacher', 'admin')))

    def side():
        return 'curator' if manager() else 'student'

    def unread_count():
        if not current_user.is_authenticated:
            return 0
        query = DirectMessage.query.filter_by(read_at=None)
        if manager():
            query = query.filter_by(sender='student')
        elif current_user.role == 'student':
            query = query.filter_by(student_id=current_user.id, sender='curator')
        else:
            return 0
        return query.count()

    @app.context_processor
    def message_context():
        return dict(message_unread=unread_count)

    @bp.before_request
    def guard():
        if not current_user.is_authenticated:
            if '/api/' in request.path:
                return jsonify(error='Сессия аяқталды. Кабинетке қайта кіріңіз.'), 401
            return redirect(url_for('login', next=request.path))
        if not manager() and current_user.role != 'student':
            abort(403)
        if request.method == 'POST':
            token = request.headers.get('X-CSRF-Token') if request.is_json else request.form.get('csrf_token', '')
            expected = session.get('workspace_csrf', '')
            if not expected or not isinstance(token, str) or not secrets.compare_digest(expected, token):
                abort(403)

    @bp.after_request
    def private(response):
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    @bp.errorhandler(403)
    @bp.errorhandler(404)
    def fail(error):
        message = 'Бұл әңгімеге кіруге рұқсатыңыз жоқ.' if error.code == 403 else 'Оқушы немесе әңгіме табылмады.'
        if '/api/' in request.path or request.is_json:
            return jsonify(error=message), error.code
        return render_template('messages.html', error=message, is_manager=manager(), student=None, rows=[], messages=[], has_more=False, page=1, search='', older=False), error.code

    def student_access(student_id):
        if not manager() and student_id != current_user.id:
            abort(403)
        student = db.session.get(core.User, student_id)
        if not student or student.role != 'student':
            abort(404)
        return student

    def payload(message):
        return dict(id=message.id, text=message.body, mine=message.sender == side(),
                    time=(message.created_at + timedelta(hours=5)).strftime('%d.%m.%Y, %H:%M'),
                    read=message.read_at is not None)

    def number(name, default=0):
        try:
            return max(0, min(int(request.args.get(name, default)), 2147483647))
        except (ValueError, TypeError):
            return default

    @bp.app_template_filter('message_time')
    def message_time(value):
        return (value + timedelta(hours=5)).strftime('%d.%m.%Y, %H:%M') if value else ''

    def inbox():
        search = request.args.get('q', '').strip()[:100]
        page = max(1, number('page', 1))
        summary = db.session.query(DirectMessage.student_id.label('sid'), func.max(DirectMessage.id).label('latest'),
            func.sum(case(((DirectMessage.sender == 'student') & (DirectMessage.read_at.is_(None)), 1), else_=0)).label('unread')).group_by(DirectMessage.student_id).subquery()
        query = db.session.query(core.User, DirectMessage, summary.c.unread).outerjoin(summary, summary.c.sid == core.User.id).outerjoin(DirectMessage, DirectMessage.id == summary.c.latest).filter(core.User.role == 'student')
        if search:
            query = query.filter(core.User.name.contains(search, autoescape=True))
        records = query.order_by(summary.c.latest.desc(), core.User.name, core.User.id).offset((page-1)*40).limit(41).all()
        rows = [dict(student=u, latest=m, unread=n or 0, grade=dict(GRADES).get(u.grade, 'Сынып белгіленбеген')) for u,m,n in records[:40]]
        return rows, len(records)>40, page, search

    @bp.get('/messages')
    @bp.get('/messages/<int:student_id>')
    def page(student_id=None):
        if not manager() and student_id is None:
            return redirect(url_for('.page', student_id=current_user.id))
        student = student_access(student_id) if student_id is not None else None
        rows, has_more, page_no, search = inbox() if manager() else ([], False, 1, '')
        messages = DirectMessage.query.filter_by(student_id=student.id).order_by(DirectMessage.id.desc()).limit(51).all() if student else []
        older = len(messages)>50
        messages = list(reversed(messages[:50]))
        return render_template('messages.html', student=student, is_manager=manager(), rows=rows, has_more=has_more,
                               page=page_no, search=search, messages=messages, older=older, error='',
                               nonce=secrets.token_hex(24), grade=dict(GRADES).get(student.grade, 'Сынып белгіленбеген') if student else '')

    @bp.get('/messages/api/<int:student_id>')
    def updates(student_id):
        student_access(student_id)
        before, after = number('before'), number('after')
        query = DirectMessage.query.filter_by(student_id=student_id)
        if before:
            batch = query.filter(DirectMessage.id < before).order_by(DirectMessage.id.desc()).limit(51).all()
            more = len(batch)>50
            batch = list(reversed(batch[:50]))
        else:
            batch = query.filter(DirectMessage.id > after).order_by(DirectMessage.id).limit(51).all()
            more = len(batch)>50
            batch = batch[:50]
        read_through = db.session.query(func.max(DirectMessage.id)).filter_by(student_id=student_id, sender=side()).filter(DirectMessage.read_at.isnot(None)).scalar() or 0
        return jsonify(messages=[payload(m) for m in batch], more=more, read_through=read_through, unread=unread_count())

    @bp.post('/messages/api/<int:student_id>/read')
    def read(student_id):
        student_access(student_id)
        data = request.get_json(silent=True) if request.is_json else request.form
        if request.is_json and not isinstance(data, dict):
            return jsonify(error='Сұрау пішімі дұрыс емес.'), 400
        try:
            through = int((data or {}).get('through', 0))
        except (ValueError, TypeError):
            return jsonify(error='Хабарлама нөмірі дұрыс емес.'), 400
        last = db.session.get(DirectMessage, through)
        if not last or last.student_id != student_id:
            return jsonify(error='Хабарлама табылмады.'), 400
        DirectMessage.query.filter(DirectMessage.student_id == student_id, DirectMessage.sender != side(), DirectMessage.id <= through, DirectMessage.read_at.is_(None)).update({'read_at':datetime.utcnow()}, synchronize_session=False)
        db.session.commit()
        if not request.is_json:
            return redirect(url_for('.page', student_id=student_id))
        return jsonify(unread=unread_count())

    @bp.post('/messages/<int:student_id>/send')
    def send(student_id):
        student_access(student_id)
        data = (request.get_json(silent=True) or {}) if request.is_json else request.form
        if request.is_json and not isinstance(data, dict):
            return jsonify(error='Сұрау пішімі дұрыс емес.'), 400
        text, nonce = data.get('body', ''), data.get('nonce', '')
        def invalid(message, code=400):
            if request.is_json:
                return jsonify(error=message), code
            flash(message, 'error')
            return redirect(url_for('.page', student_id=student_id))
        if not isinstance(text,str) or not 1<=len(text.strip())<=3000:
            return invalid('Хабарлама жазыңыз. Ең көбі 3000 таңба.')
        if not isinstance(nonce,str) or not 16<=len(nonce)<=80 or not all(c.isalnum() or c=='-' for c in nonce):
            return invalid('Бетті жаңартып, хабарламаны қайта жіберіңіз.')
        existing = DirectMessage.query.filter_by(nonce=nonce).first()
        if existing:
            if existing.student_id != student_id or existing.sender != side():
                return invalid('Хабарламаны қайта жіберіп көріңіз.',409)
            if request.is_json:
                return jsonify(message=payload(existing))
            return redirect(url_for('.page', student_id=student_id))
        recent = DirectMessage.query.filter_by(student_id=student_id,sender=side()).filter(DirectMessage.created_at>datetime.utcnow()-timedelta(minutes=1)).count()
        if recent>=30:
            return invalid('Хабарламалар тым жиі жіберілді. Бір минуттан кейін қайталаңыз.',429)
        message = DirectMessage(student_id=student_id,sender=side(),body=text.strip(),nonce=nonce)
        db.session.add(message)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            existing=DirectMessage.query.filter_by(nonce=nonce).first()
            if not existing or existing.student_id!=student_id or existing.sender!=side():
                return invalid('Хабарлама сақталмады. Қайта жіберіп көріңіз.',409)
            message=existing
        if request.is_json:
            return jsonify(message=payload(message)),201
        return redirect(url_for('.page', student_id=student_id))

    app.register_blueprint(bp)
