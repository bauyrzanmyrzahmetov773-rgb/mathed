"""Authenticated website adapter for the existing tutor bot."""
import importlib.util
import os
from pathlib import Path
import secrets
import sqlite3
import threading
from flask import Blueprint, current_app, jsonify, render_template, request, session
from flask_login import current_user, login_required

DEFAULT_BOT_DIR = Path(__file__).resolve().parent / 'tutor'

def init_chat(app):
    directory = Path(os.environ.get('MATHED_BOT_DIR', DEFAULT_BOT_DIR))
    spec = importlib.util.spec_from_file_location('mathed_tutor_bot', directory / 'bot.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    locks = [threading.Lock() for _ in range(64)]
    bp = Blueprint('tutor_chat', __name__)

    def bot():
        config = dict(provider=os.environ.get('AI_PROVIDER','gemini'),model=os.environ.get('OPENAI_MODEL','gpt-4.1-mini'),gemini_model=os.environ.get('GEMINI_MODEL','gemini-3.1-flash-lite'))
        for field, env in [('gemini_api_key', 'GEMINI_API_KEY'), ('openai_api_key', 'OPENAI_API_KEY')]:
            config[field] = os.environ.get(env) or config.get(field, '')
        Path(current_app.instance_path).mkdir(parents=True, exist_ok=True)
        return module.Bot(config, Path(current_app.instance_path) / 'website_chat.sqlite3')

    def identity():
        return 'website:' + str(current_user.id)

    @bp.route('/chat')
    @login_required
    def page():
        session.setdefault('chat_csrf', secrets.token_urlsafe(32))
        return render_template('chat.html', csrf=session['chat_csrf'])

    @bp.route('/api/chat', methods=['GET', 'POST', 'DELETE'])
    @login_required
    def messages():
        if request.method != 'GET':
            token = session.get('chat_csrf', '')
            if not token or not secrets.compare_digest(token, request.headers.get('X-Chat-CSRF', '')):
                return jsonify(error='Бетті жаңартып, қайта көріңіз.'), 403
        text = ''
        if request.method == 'POST':
            if request.content_length and request.content_length > 30000:
                return jsonify(error='Хабарлама тым ұзын.'), 413
            data = request.get_json(silent=True)
            text = data.get('message') if isinstance(data, dict) else None
            if not isinstance(text, str) or not text.strip() or len(text) > 6000:
                return jsonify(error='1–6000 таңбадан тұратын сұрақ жазыңыз.'), 400
            text = text.strip()
        lock = locks[int(current_user.id) % len(locks)]
        if not lock.acquire(blocking=False):
            return jsonify(error='Алдыңғы жауапты күтіңіз.'), 429
        tutor = None
        try:
            tutor = bot()
            key = identity()
            if request.method == 'GET':
                return jsonify(messages=tutor.history(key), provider='Google Gemini' if tutor.config.get('provider') == 'gemini' else 'OpenAI')
            if request.method == 'DELETE':
                with tutor.db:
                    tutor.db.execute('DELETE FROM history WHERE chat=?', (key,))
                return jsonify(ok=True)
            import time
            now = time.time()
            if now - tutor.get('last:' + key, 0) < 3:
                return jsonify(error='Бірнеше секундтан кейін қайталаңыз.'), 429
            tutor.set('last:' + key, now)
            answer = tutor.generate(key, text)
            tutor.remember(key, text, answer)
            return jsonify(answer=answer)
        except (OSError, ValueError, RuntimeError, KeyError, sqlite3.Error):
            return jsonify(error='Қазір жауап дайындау мүмкін болмады. Сәл кейінірек қайталаңыз.'), 503
        finally:
            if tutor:
                tutor.db.close()
            lock.release()

    app.register_blueprint(bp)
