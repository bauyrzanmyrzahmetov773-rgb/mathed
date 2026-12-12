from request_security import require_csrf as verify_csrf
"""Private, per-account profile photos stored outside the application code."""
from contextlib import closing
from io import BytesIO
from pathlib import Path
import secrets
import sqlite3
import warnings
from flask import Blueprint, abort, flash, g, redirect, request, send_file, session, url_for
from flask_login import current_user, login_required
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 5 * 1024 * 1024

def init_profile_photos(app, core):
    if 'profile_photos' in app.blueprints:
        return
    bp = Blueprint('profile_photos', __name__)
    path = Path(app.instance_path) / 'profile_photos.sqlite3'
    with closing(sqlite3.connect(path)) as con:
        con.execute('CREATE TABLE IF NOT EXISTS photos (user_id INTEGER PRIMARY KEY, image BLOB NOT NULL, version TEXT NOT NULL)')
        con.commit()

    def csrf():
        verify_csrf(allow_header=False)

    def avatar_url():
        if not current_user.is_authenticated:
            return None
        if not hasattr(g, 'profile_photo_url'):
            with closing(sqlite3.connect(path)) as con:
                row = con.execute('SELECT version FROM photos WHERE user_id=?', (current_user.id,)).fetchone()
            g.profile_photo_url = url_for('profile_photos.photo', v=row[0]) if row else None
        return g.profile_photo_url

    @app.context_processor
    def context():
        return {'profile_photo_url': avatar_url}

    @bp.get('/profile/photo')
    @login_required
    def photo():
        with closing(sqlite3.connect(path)) as con:
            row = con.execute('SELECT image FROM photos WHERE user_id=?', (current_user.id,)).fetchone()
        if not row:
            abort(404)
        response = send_file(BytesIO(row[0]), mimetype='image/png', download_name='profile.png')
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    @bp.post('/profile/photo')
    @login_required
    def save_photo():
        csrf()
        upload = request.files.get('photo')
        try:
            if not upload or Path(upload.filename or '').suffix.lower() not in {'.jpg', '.jpeg', '.png', '.webp'}:
                raise ValueError('JPG, PNG немесе WebP суретін таңдаңыз.')
            raw = upload.stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError('Суреттің көлемі 5 МБ-тан аспауы керек.')
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(BytesIO(raw)) as source:
                    if source.format not in {'JPEG', 'PNG', 'WEBP'} or source.width * source.height > 20_000_000:
                        raise ValueError('Сурет тым үлкен немесе пішімі қолдау таппайды. 20 мегапиксельге дейінгі суретті таңдаңыз.')
                    source.load()
                    clean = ImageOps.exif_transpose(source).convert('RGB')
                    clean = ImageOps.fit(clean, (512, 512), method=Image.Resampling.LANCZOS)
                    output = BytesIO()
                    clean.save(output, format='PNG')
        except ValueError as error:
            flash(str(error), 'error')
            return redirect('/profile')
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            flash('Сурет ашылмады. Басқа суретті жүктеп көріңіз.', 'error')
            return redirect('/profile')
        with closing(sqlite3.connect(path, timeout=15)) as con:
            con.execute('INSERT OR REPLACE INTO photos VALUES (?, ?, ?)', (current_user.id, output.getvalue(), secrets.token_hex(12)))
            con.commit()
        flash('Профиль суреті сақталды.', 'success')
        return redirect('/profile')

    @bp.post('/profile/photo/remove')
    @login_required
    def remove_photo():
        csrf()
        with closing(sqlite3.connect(path, timeout=15)) as con:
            con.execute('DELETE FROM photos WHERE user_id=?', (current_user.id,))
            con.commit()
        flash('Профиль суреті өшірілді.', 'success')
        return redirect('/profile')

    @bp.post('/profile/sign-out')
    @login_required
    def sign_out():
        csrf()
        return app.view_functions['logout']()

    @login_required
    def update_profile():
        csrf()
        name = request.form.get('name', '').strip()
        if not name or len(name) > 100:
            flash('Аты-жөніңізді жазыңыз. Ең көбі — 100 таңба.', 'error')
        else:
            current_user.name = name
            core.db.session.commit()
            flash('Профиль деректері сақталды.', 'success')
        return redirect('/profile')

    app.view_functions['update_profile'] = update_profile
    app.register_blueprint(bp)
