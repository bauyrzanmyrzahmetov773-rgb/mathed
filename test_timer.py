"""45-minute attempts with server deadlines and saved answers."""
from contextlib import contextmanager
import json
import secrets
import sqlite3
import time
from pathlib import Path
from flask import abort, request, session, jsonify
from flask_login import current_user, login_required


def init_test_timer(app):
    path = Path(app.instance_path) / 'learning_workspace.sqlite3'

    @contextmanager
    def connect():
        con = sqlite3.connect(path, timeout=15)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    with connect() as con:
        con.execute('CREATE TABLE IF NOT EXISTS timed_tests(nonce TEXT PRIMARY KEY, user INTEGER NOT NULL, scope TEXT NOT NULL, deadline REAL NOT NULL, answers TEXT NOT NULL DEFAULT "{}", finished INTEGER NOT NULL DEFAULT 0)')
        con.execute('CREATE UNIQUE INDEX IF NOT EXISTS timed_test_active ON timed_tests(user,scope) WHERE finished=0')

    def scope(category, lesson_id, variant):
        return json.dumps([category, lesson_id, variant])

    def start(category, lesson_id, variant):
        key = scope(category, lesson_id, variant)
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT * FROM timed_tests WHERE user=? AND scope=? AND finished=0', (current_user.id,key)).fetchone()
            if not row:
                nonce = secrets.token_urlsafe(24)
                con.execute('INSERT INTO timed_tests(nonce,user,scope,deadline) VALUES(?,?,?,?)', (nonce,current_user.id,key,time.time()+2700))
                row = con.execute('SELECT * FROM timed_tests WHERE nonce=?', (nonce,)).fetchone()
        return dict(nonce=row['nonce'], remaining=max(0,row['deadline']-time.time()), answers=json.loads(row['answers']))

    def get_attempt(con, nonce):
        row=con.execute('SELECT * FROM timed_tests WHERE nonce=? AND user=? AND finished=0',(nonce,current_user.id)).fetchone()
        if not row: abort(400)
        return row

    def selections(form):
        return {k:v for k,v in form.items() if k.startswith('question_') and k[9:].isdigit() and v in ('1','2','3','4','5','6','7','8')}

    def final_answers(nonce, category, lesson_id, variant, form):
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            row=get_attempt(con,nonce)
            if row['scope'] != scope(category,lesson_id,variant): abort(400)
            if time.time() <= row['deadline']:
                answers=selections(form)
                con.execute('UPDATE timed_tests SET answers=? WHERE nonce=?',(json.dumps(answers),nonce))
            else:
                answers=json.loads(row['answers'])
        return answers

    def finish(nonce):
        with connect() as con:
            con.execute('UPDATE timed_tests SET finished=1 WHERE nonce=? AND user=?',(nonce,current_user.id))

    @app.post('/tests/save-answers')
    @login_required
    def save_test_answers():
        csrf=request.form.get('csrf_token','')
        if not csrf or not secrets.compare_digest(csrf,session.get('workspace_csrf','')): abort(403)
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            row=get_attempt(con,request.form.get('nonce',''))
            if time.time() > row['deadline']: return jsonify(expired=True),409
            con.execute('UPDATE timed_tests SET answers=? WHERE nonce=?',(json.dumps(selections(request.form)),row['nonce']))
        return jsonify(saved=True)

    app.extensions['test_timer_start']=start
    app.extensions['test_timer_answers']=final_answers
    app.extensions['test_timer_finish']=finish
