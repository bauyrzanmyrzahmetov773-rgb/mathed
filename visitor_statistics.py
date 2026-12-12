"""Daily aggregate visits. No IP addresses, URLs or personal details stored."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import hmac
import secrets
import sqlite3

from flask import request, session
from flask_login import current_user


def init_visitor_statistics(app):
    path = Path(app.instance_path) / 'visitor_statistics.sqlite3'
    path.parent.mkdir(parents=True, exist_ok=True)
    def connect():
        return sqlite3.connect(path, timeout=5)
    def today():
        return datetime.now(timezone(timedelta(hours=5))).date()
    with closing(connect()) as con:
        con.execute('CREATE TABLE IF NOT EXISTS visits(day TEXT NOT NULL, visitor TEXT NOT NULL, kind TEXT NOT NULL, views INTEGER NOT NULL, PRIMARY KEY(day, visitor))')
        con.execute('CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        con.execute('INSERT OR IGNORE INTO metadata VALUES (?,?)', ('started', today().isoformat()))
        con.commit()

    @app.after_request
    def record(response):
        if (request.method != 'GET' or response.status_code != 200
                or response.mimetype != 'text/html' or not request.endpoint
                or request.path.startswith(('/static/', '/curator', '/api/'))
                or session.get('is_curator')
                or (current_user.is_authenticated and getattr(current_user, 'role', '') == 'curator')
                or any(x in request.user_agent.string.lower() for x in ('bot', 'crawler', 'spider', 'preview'))):
            return response
        if current_user.is_authenticated:
            raw = 'account:' + str(current_user.get_id())
            kind = 'account'
        else:
            session.setdefault('visitor_statistics_id', secrets.token_hex(16))
            raw = 'browser:' + session['visitor_statistics_id']
            kind = 'guest'
        key = str(app.secret_key).encode()
        visitor = hmac.new(key, raw.encode(), hashlib.sha256).hexdigest()
        try:
            with closing(connect()) as con:
                con.execute('INSERT INTO visits VALUES (?,?,?,1) ON CONFLICT(day,visitor) DO UPDATE SET views=views+1', (today().isoformat(), visitor, kind))
                con.commit()
        except sqlite3.Error:
            app.logger.warning('Visitor statistics write unavailable')
        return response

    def statistics():
        if not session.get('is_curator'):
            return None
        with closing(connect()) as con:
            cards = []
            for days, label in ((1, 'Бүгін'), (7, 'Соңғы 7 күн'), (30, 'Соңғы 30 күн')):
                start = (today() - timedelta(days=days-1)).isoformat()
                row = con.execute('SELECT COUNT(DISTINCT CASE WHEN kind="account" THEN visitor END), COUNT(DISTINCT CASE WHEN kind="guest" THEN visitor END), COALESCE(SUM(views),0) FROM visits WHERE day>=?', (start,)).fetchone()
                cards.append(dict(label=label, accounts=row[0], guests=row[1], views=row[2]))
            rows = dict((r[0], r[1:]) for r in con.execute('SELECT day, COUNT(DISTINCT CASE WHEN kind="account" THEN visitor END), COUNT(DISTINCT CASE WHEN kind="guest" THEN visitor END), SUM(views) FROM visits WHERE day>=? GROUP BY day', ((today()-timedelta(days=29)).isoformat(),)))
            daily = []
            for offset in range(30):
                day = (today()-timedelta(days=offset)).isoformat()
                daily.append((day, *rows.get(day, (0,0,0))))
            started = con.execute('SELECT value FROM metadata WHERE key="started"').fetchone()[0]
        return dict(cards=cards, daily=daily, started=started)

    @app.context_processor
    def context():
        return {'visitor_statistics': statistics}
