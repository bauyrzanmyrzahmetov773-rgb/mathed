import hashlib
import math
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from flask import Blueprint, abort, before_render_template, jsonify, request, session
from flask_login import current_user, login_required
from content_order import content_order, title_order


def init_learning_catalog(app, core):
    if 'learning_catalog' in app.blueprints:
        return
    path = Path(app.instance_path) / 'video_positions.sqlite3'
    path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def db():
        con = sqlite3.connect(path, timeout=15)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    with db() as con:
        con.execute('CREATE TABLE IF NOT EXISTS positions (user INTEGER NOT NULL, material INTEGER NOT NULL, source TEXT NOT NULL, position REAL NOT NULL, duration REAL NOT NULL, PRIMARY KEY(user,material))')

    def arrange(sender, template, context, **extra):
        if template.name in ('lessons.html', 'graduate.html', 'student_materials.html'):
            context['materials'] = sorted(context.get('materials', []), key=content_order)
        if template.name == 'tests.html' and context.get('variants'):
            context['variants'] = sorted(context['variants'], key=lambda v: title_order(str(v['number'])))
        if template.name == 'methodology_index.html':
            context['cards'] = sorted(context.get('cards', []), key=lambda c: title_order(str(c['number'])))
    before_render_template.connect(arrange, app, weak=False)
    bp = Blueprint('learning_catalog', __name__)

    @bp.route('/api/learning/video/<int:mid>', methods=['GET', 'POST'])
    @login_required
    def video_position(mid):
        item = core.Material.query.filter_by(id=mid).first_or_404()
        if item.file_type not in ('video', 'link'):
            abort(400)
        access = app.extensions.get('student_grade_access')
        grade = access() if access else None
        if grade is not None and (not grade or grade != item.category):
            abort(403)
        source = hashlib.sha256((item.file_path or '').encode()).hexdigest()
        if request.method == 'GET':
            with db() as con:
                row = con.execute('SELECT position,duration FROM positions WHERE user=? AND material=? AND source=?', (current_user.id, mid, source)).fetchone()
            response = jsonify(position=row['position'] if row else 0, duration=row['duration'] if row else 0, source=source)
            response.headers['Cache-Control'] = 'no-store'
            return response
        token = request.headers.get('X-CSRF-Token', '')
        if not session.get('workspace_csrf') or not secrets.compare_digest(token, session['workspace_csrf']):
            abort(403)
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or data.get('source') != source:
            abort(409)
        values = [data.get('position'), data.get('duration')]
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in values):
            abort(400)
        position, duration = values
        if not 0 <= position <= duration <= 604800 or duration <= 0:
            abort(400)
        with db() as con:
            con.execute('INSERT INTO positions VALUES(?,?,?,?,?) ON CONFLICT(user,material) DO UPDATE SET source=excluded.source,position=excluded.position,duration=excluded.duration', (current_user.id, mid, source, position, duration))
        return jsonify(ok=True)

    app.register_blueprint(bp)
