"""Two registered browsers, one active browser, and third-device warnings."""
import hashlib
import secrets
import sqlite3
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from flask import Blueprint, request, session, g, redirect, render_template, jsonify, flash, abort, url_for
from flask_login import current_user, login_user, logout_user
from werkzeug.security import check_password_hash

COOKIE = 'mathed_student_device'
WARNING = 'Бұл аккаунтқа екі құрылғы бекітілген. Қосымша құрылғыдан кіру әрекеті анықталды. Бұрын кірген екі құрылғының бірін пайдаланыңыз. Қайталанған әрекеттер аккаунттың бұғатталуына әкеледі.'


def init_device_access(app, core):
    if 'device_access' in app.blueprints:
        return
    db = core.db

    class StudentDevice(db.Model):
        __tablename__ = 'student_device_access'
        user_id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
        device_hash = db.Column(db.String(64))
        second_device_hash = db.Column(db.String(64))
        second_bound_at = db.Column(db.String(30))
        active_device_hash = db.Column(db.String(64))
        epoch = db.Column(db.Integer, nullable=False, default=1)
        banned = db.Column(db.Boolean, nullable=False, default=False, index=True)
        bound_at = db.Column(db.String(30))
        banned_at = db.Column(db.String(30))
        reset_at = db.Column(db.String(30))
        warning_count = db.Column(db.Integer, nullable=False, default=0)
        last_warning_at = db.Column(db.String(30))
        user = db.relationship(core.User, backref=db.backref('device_access', uselist=False, cascade='all, delete-orphan'))

    class DeviceAttempt(db.Model):
        __tablename__ = 'student_device_attempt'
        user_id = db.Column(db.Integer, db.ForeignKey('user.id'), primary_key=True)
        nonce = db.Column(db.String(64), primary_key=True)
        epoch = db.Column(db.Integer, nullable=False)
        user = db.relationship(core.User, backref=db.backref('device_attempts', cascade='all, delete-orphan'))

    with app.app_context():
        db.create_all()
        database = Path(db.engine.url.database)
        # Upgrade existing installations without resetting any ban or binding.
        with sqlite3.connect(database, timeout=15) as con:
            con.execute('BEGIN IMMEDIATE')
            columns = {r[1] for r in con.execute('PRAGMA table_info(student_device_access)')}
            if 'warning_count' not in columns:
                con.execute('ALTER TABLE student_device_access ADD COLUMN warning_count INTEGER NOT NULL DEFAULT 0')
            if 'last_warning_at' not in columns:
                con.execute('ALTER TABLE student_device_access ADD COLUMN last_warning_at VARCHAR(30)')
            for name, kind in (('second_device_hash', 'VARCHAR(64)'), ('second_bound_at', 'VARCHAR(30)'), ('active_device_hash', 'VARCHAR(64)')):
                if name not in columns:
                    con.execute(f'ALTER TABLE student_device_access ADD COLUMN {name} {kind}')
                    if name == 'active_device_hash':
                        con.execute('UPDATE student_device_access SET active_device_hash=device_hash')
    app.extensions['student_device_model'] = StudentDevice
    bp = Blueprint('device_access', __name__)

    def manager():
        return bool(session.get('is_curator') or (current_user.is_authenticated and current_user.role in ('admin','curator')))

    def fingerprint():
        value = request.cookies.get(COOKIE, '')
        if len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
            return None
        return hashlib.sha256(value.encode('ascii')).hexdigest()

    def transaction(user_id, device_hash, epoch=None, attempt_id=None):
        """BEGIN IMMEDIATE serializes concurrent logins across workers/processes.

        epoch=None is credential-verified login; otherwise an existing session.
        A stale session can never rebind or reban an account after curator reset.
        """
        now = datetime.utcnow().isoformat(timespec='seconds')
        with sqlite3.connect(database, timeout=15) as con:
            con.row_factory = sqlite3.Row
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT * FROM student_device_access WHERE user_id=?',(user_id,)).fetchone()
            if row and row['banned']:
                return 'banned', row['epoch']
            if epoch is not None:
                if row and row['active_device_hash'] and device_hash and not secrets.compare_digest(row['active_device_hash'],device_hash):
                    return 'replaced', None
                if not row or not row['device_hash'] or row['epoch'] != epoch:
                    return 'stale', None
            if not device_hash:
                return 'missing', None
            previous = None
            if row and attempt_id:
                previous = con.execute('SELECT epoch FROM student_device_attempt WHERE user_id=? AND nonce=?',(user_id,attempt_id)).fetchone()
                if previous and previous['epoch'] != row['epoch']:
                    return 'stale', row['epoch']
            if not row:
                con.execute('INSERT INTO student_device_access(user_id,device_hash,active_device_hash,epoch,banned,bound_at,warning_count) VALUES(?,?,?,1,0,?,0)',(user_id,device_hash,device_hash,now))
                return 'ok',1
            if not row['device_hash']:
                con.execute('UPDATE student_device_access SET device_hash=?,active_device_hash=?,bound_at=? WHERE user_id=?',(device_hash,device_hash,now,user_id))
                return 'ok',row['epoch']
            known = any(value and secrets.compare_digest(value, device_hash)
                        for value in (row['device_hash'], row['second_device_hash']))
            if not known:
                # Pulses/page loads never spend a strike. Only a fresh,
                # credential-verified login form may do so, once per nonce.
                if epoch is not None or not attempt_id:
                    return 'mismatch',row['epoch']
                if previous:
                    return 'warning',row['epoch']
                if not row['second_device_hash']:
                    con.execute('UPDATE student_device_access SET second_device_hash=?,second_bound_at=?,active_device_hash=?,epoch=epoch+1 WHERE user_id=?',(device_hash,now,device_hash,user_id))
                    return 'ok',row['epoch']+1
                count=min(3,row['warning_count']+1)
                con.execute('INSERT INTO student_device_attempt(user_id,nonce,epoch) VALUES(?,?,?)',(user_id,attempt_id,row['epoch']))
                con.execute('UPDATE student_device_access SET warning_count=?,last_warning_at=?,banned=?,banned_at=? WHERE user_id=?',(count,now,int(count>=3),now if count>=3 else None,user_id))
                return ('banned' if count>=3 else 'warning'),row['epoch']
            if epoch is None and row['active_device_hash'] != device_hash:
                con.execute('UPDATE student_device_access SET active_device_hash=?,epoch=epoch+1 WHERE user_id=?',(device_hash,user_id))
                return 'ok',row['epoch']+1
            return 'ok',row['epoch']

    # Exposed for deterministic multi-worker race tests; not a public endpoint.
    app.extensions['device_access_transaction'] = transaction

    def block(user_id):
        logout_user()
        session.pop('student_device_epoch',None)
        session['blocked_student_id'] = user_id
        if request.path == '/device-access/pulse' or request.is_json or '/api/' in request.path:
            return jsonify(error='Аккаунт бұғатталды. Баннан шығу үшін кураторға хабарласыңыз.',code='account_banned',redirect='/account-blocked'),403
        return redirect('/account-blocked')

    def require_relogin():
        logout_user()
        session.pop('student_device_epoch',None)
        if request.path == '/device-access/pulse' or request.is_json or '/api/' in request.path:
            return jsonify(error='Кабинетке қайта кіріңіз.',code='login_required',redirect='/login'),401
        flash('Құрылғыны растау үшін кабинетке қайта кіріңіз.','error')
        return redirect('/login')

    def session_ended():
        logout_user()
        session.pop('student_device_epoch',None)
        session['device_session_ended']=True
        if request.path == '/device-access/pulse' or request.is_json or '/api/' in request.path:
            return jsonify(code='session_replaced',redirect='/device-session-ended'),401
        return redirect('/device-session-ended')

    def enforce():
        if request.endpoint in ('static','login','logout','curator_login','curator_logout','device_access.blocked','device_access.warning','device_access.ended'):
            return
        if session.get('is_curator'):
            return
        if current_user.is_authenticated and current_user.role == 'student':
            uid=current_user.id
            epoch=session.get('student_device_epoch')
            # Existing sessions from before installation must sign in once.
            if type(epoch) is not int:
                record=db.session.get(StudentDevice,uid)
                if record and record.banned:
                    return block(uid)
                return require_relogin()
            result,_=transaction(uid,fingerprint(),epoch)
            if result=='banned':
                return block(uid)
            if result=='replaced':
                return session_ended()
            if result!='ok':
                return require_relogin()
        elif session.get('blocked_student_id'):
            record=db.session.get(StudentDevice,session['blocked_student_id'])
            if record and record.banned:
                return block(record.user_id)
            session.pop('blocked_student_id',None)
    # Must run before routes/hooks that could read or mutate student data.
    app.before_request_funcs.setdefault(None,[]).insert(0,enforce)

    original_login = app.view_functions['login']

    @wraps(original_login)
    def guarded_login():
        if request.method=='GET':
            session['device_login_nonce']=secrets.token_hex(32)
            if not fingerprint():
                g.new_student_device=secrets.token_hex(32)
            return original_login()
        user=core.User.query.filter_by(email=request.form.get('username','').strip()).first()
        password=request.form.get('password','')
        # A wrong password must never ban someone else's account.
        if not user or user.role!='student' or not check_password_hash(user.password,password):
            return original_login()
        expected=session.get('workspace_csrf','')
        token=request.form.get('csrf_token','')
        if not expected or not secrets.compare_digest(expected,token):
            flash('Бетті жаңартып, қайта кіріңіз.','error')
            return redirect('/login')
        nonce=request.form.get('device_login_nonce','')
        expected_nonce=session.get('device_login_nonce','')
        if not expected_nonce or not secrets.compare_digest(expected_nonce,nonce):
            flash('Кіру бетін жаңартып, қайта көріңіз.','error')
            return redirect('/login')
        result,epoch=transaction(user.id,fingerprint(),attempt_id=nonce)
        if result=='banned':
            return block(user.id)
        if result=='warning':
            logout_user()
            session.pop('student_device_epoch',None)
            session['warning_student_id']=user.id
            session['warning_device_epoch']=epoch
            return redirect('/device-warning')
        if result!='ok':
            flash('Браузерде cookie сақтауға рұқсат беріп, кіру бетін қайта ашыңыз.','error')
            return redirect('/login')
        logout_user()
        session.pop('is_curator',None)
        session.pop('blocked_student_id',None)
        session.pop('warning_student_id',None)
        session.pop('warning_device_epoch',None)
        session.pop('device_login_nonce',None)
        session.pop('device_session_ended',None)
        login_user(user)
        session['student_device_epoch']=epoch
        return redirect(url_for('dashboard'))
    app.view_functions['login']=guarded_login

    @app.after_request
    def cookie_and_privacy(response):
        if getattr(g,'new_student_device',None):
            response.set_cookie(COOKIE,g.new_student_device,max_age=365*24*3600,httponly=True,
                                secure=bool(app.config.get('SESSION_COOKIE_SECURE') or request.is_secure),samesite='Lax',path='/')
        if current_user.is_authenticated or session.get('blocked_student_id') or request.path in ('/login','/account-blocked','/device-warning','/device-session-ended','/device-access/pulse'):
            response.headers['Cache-Control']='private, no-store'
            response.headers['Vercel-CDN-Cache-Control']='no-store'
        return response

    @bp.get('/account-blocked')
    def blocked():
        uid=session.get('blocked_student_id')
        if current_user.is_authenticated and current_user.role=='student':
            uid=current_user.id
        record=db.session.get(StudentDevice,uid) if type(uid) is int else None
        if not record or not record.banned:
            session.pop('blocked_student_id',None)
            return redirect('/login')
        return render_template('account_blocked.html'),403

    @bp.get('/device-access/pulse')
    def pulse():
        if not current_user.is_authenticated:
            return jsonify(code='login_required',redirect='/login'),401
        record=db.session.get(StudentDevice,current_user.id)
        warning=None
        if record and record.warning_count and not record.banned:
            warning=dict(message=WARNING,key=f'{current_user.id}:{record.epoch}:{record.warning_count}')
        return jsonify(ok=True,warning=warning)

    @bp.get('/device-warning')
    def warning():
        uid=session.get('warning_student_id')
        record=db.session.get(StudentDevice,uid) if type(uid) is int else None
        if not record or record.epoch!=session.get('warning_device_epoch') or not record.warning_count:
            return redirect('/login')
        if record.banned:
            return block(uid)
        return render_template('device_warning.html',warning_message=WARNING),403

    @bp.get('/device-session-ended')
    def ended():
        if not session.get('device_session_ended'):
            return redirect('/login')
        return render_template('device_session_ended.html'),401

    @bp.get('/curator/devices')
    def listing():
        if not manager():
            abort(403)
        q=request.args.get('q','').strip()[:100]
        query=db.session.query(core.User,StudentDevice).outerjoin(StudentDevice,StudentDevice.user_id==core.User.id).filter(core.User.role=='student')
        if q:
            query=query.filter(core.User.name.contains(q,autoescape=True) | core.User.email.contains(q,autoescape=True))
        return render_template('curator_devices.html',records=query.order_by(StudentDevice.banned.desc(),core.User.name).all(),search=q)

    @bp.post('/curator/devices/<int:user_id>/unban')
    def unban(user_id):
        if not manager():
            abort(403)
        expected=session.get('workspace_csrf','')
        if not expected or not secrets.compare_digest(expected,request.form.get('csrf_token','')):
            abort(403)
        student=db.session.get(core.User,user_id)
        if not student or student.role!='student':
            abort(404)
        try:
            epoch=int(request.form.get('epoch',''))
        except ValueError:
            abort(400)
        now=datetime.utcnow().isoformat(timespec='seconds')
        with sqlite3.connect(database,timeout=15) as con:
            con.execute('BEGIN IMMEDIATE')
            changed=con.execute('UPDATE student_device_access SET banned=0,device_hash=NULL,second_device_hash=NULL,second_bound_at=NULL,active_device_hash=NULL,epoch=epoch+1,bound_at=NULL,banned_at=NULL,warning_count=0,last_warning_at=NULL,reset_at=? WHERE user_id=? AND banned=1 AND epoch=?',(now,user_id,epoch)).rowcount
        flash('Оқушы баннан шығарылды. Ескертулер нөлден басталады. Енді өз құрылғысынан қайта кірсін.' if changed else 'Бұл жазба өзгерген. Ағымдағы күйін тексеріңіз.','success' if changed else 'error')
        return redirect(url_for('.listing'))

    @bp.app_template_filter('device_time')
    def device_time(value):
        return (datetime.fromisoformat(value)+timedelta(hours=5)).strftime('%d.%m.%Y, %H:%M') if value else '—'

    app.register_blueprint(bp)
