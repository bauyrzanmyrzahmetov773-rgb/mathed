from request_security import require_csrf as verify_csrf
"""Magistratura methodology: five document-based, multi-answer tests."""
from contextlib import contextmanager
from functools import wraps
from pathlib import Path
import json
import secrets
import sqlite3
import time
from flask import Blueprint, abort, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

TITLE = 'Математика оқыту әдістемесі'


def init_methodology_tests(app, core):
    if 'methodology' in app.blueprints:
        return
    bank = json.loads((Path(__file__).parent / 'methodology_questions.json').read_text(encoding='utf8'))['questions']
    assert [q['number'] for q in bank] == list(range(1, 101))
    assert all(q['text'] and 2 <= len(q['options']) <= 8 and
               all(type(n) is int and 1 <= n <= len(q['options']) for n in q['correct']) for q in bank)
    from methodology_extra import extend_methodology_bank
    bank, extra_titles = extend_methodology_bank(bank)
    total_variants = len(bank) // 20
    path = Path(app.instance_path) / 'learning_workspace.sqlite3'
    bp = Blueprint('methodology', __name__, url_prefix='/magistratura/methodology')

    @contextmanager
    def connection():
        con = sqlite3.connect(path, timeout=15)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    with connection() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS methodology_edits(number INTEGER PRIMARY KEY, content TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS methodology_hidden(variant INTEGER PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS methodology_attempts(
          id INTEGER PRIMARY KEY, user INTEGER NOT NULL, variant INTEGER NOT NULL,
          nonce TEXT NOT NULL UNIQUE, started REAL NOT NULL, deadline REAL NOT NULL,
          questions TEXT NOT NULL, answers TEXT NOT NULL DEFAULT '{}',
          finished REAL, score INTEGER, total INTEGER NOT NULL DEFAULT 20);
        CREATE UNIQUE INDEX IF NOT EXISTS methodology_one_active
          ON methodology_attempts(user,variant) WHERE finished IS NULL;
        ''')

    def manager():
        return session.get('is_curator') or (current_user.is_authenticated and current_user.role in ('admin', 'curator'))

    def access(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            if not manager() and (current_user.role != 'student' or current_user.grade != 'magistratura'):
                abort(403, description='Бұл бөлім тек Магистратура сыныбына қолжетімді.')
            return fn(*args, **kwargs)
        return wrapped

    def csrf():
        verify_csrf(allow_header=False)

    def questions_for(variant):
        if not 1 <= variant <= total_variants:
            abort(404)
        with connection() as con:
            if con.execute('SELECT 1 FROM methodology_hidden WHERE variant=?',(variant,)).fetchone():abort(404)
            overrides={row['number']:json.loads(row['content']) for row in con.execute('SELECT * FROM methodology_edits')}
        return [dict(overrides.get(q['number'],q)) for q in bank[(variant-1)*20:variant*20]]

    def selection(form, questions):
        answers = {}
        valid_fields = {f'q_{q["number"]}' for q in questions}
        if any(key.startswith('q_') and key not in valid_fields for key in form):
            abort(400)
        for q in questions:
            chosen = form.getlist(f'q_{q["number"]}')
            if any(value not in {str(i) for i in range(1, len(q['options'])+1)} for value in chosen):
                abort(400)
            values = sorted(set(map(int, chosen)))
            if len(q['correct']) == 1 and len(values) > 1:
                abort(400)
            answers[str(q['number'])] = values
        return answers

    def owned(con, attempt_id):
        row = con.execute('SELECT * FROM methodology_attempts WHERE id=? AND user=?', (attempt_id, current_user.id)).fetchone()
        if not row:
            abort(404)
        return row

    def finish(con, row, answers):
        questions = json.loads(row['questions'])
        score = sum(set(answers.get(str(q['number']), [])) == set(q['correct']) for q in questions)
        con.execute('UPDATE methodology_attempts SET answers=?,score=?,finished=? WHERE id=? AND finished IS NULL',
                    (json.dumps(answers), score, time.time(), row['id']))

    @bp.route('/<int:variant>/manage',methods=['GET','POST'])
    @access
    def manage(variant):
        if not manager():abort(403)
        questions=questions_for(variant)
        error=None
        if request.method=='POST':
            csrf()
            if request.form.get('action')=='delete':
                with connection() as con:con.execute('INSERT OR IGNORE INTO methodology_hidden VALUES(?)',(variant,))
                return redirect(url_for('.index'))
            try:
                payload=json.loads(request.form.get('questions','[]'))
                if not isinstance(payload,list) or len(payload)!=len(questions):raise ValueError()
                for old,new in zip(questions,payload):
                    if not isinstance(new,dict) or not isinstance(new.get('text'),str) or not 1<=len(new['text'].strip())<=3000:raise ValueError()
                    opts=new.get('options');correct=new.get('correct')
                    if not isinstance(opts,list) or not 2<=len(opts)<=8 or any(not isinstance(o,str) or not 1<=len(o.strip())<=1000 for o in opts):raise ValueError()
                    if not isinstance(correct,list) or not correct or any(type(c)!=int or not 1<=c<=len(opts) for c in correct):raise ValueError()
                    old.update(text=new['text'].strip(),options=[o.strip() for o in opts],correct=sorted(set(correct)),multiple=len(set(correct))>1)
                with connection() as con:
                    for q in questions:con.execute('INSERT OR REPLACE INTO methodology_edits VALUES(?,?)',(q['number'],json.dumps(q,ensure_ascii=False)))
                return redirect(url_for('.index'))
            except (ValueError,TypeError,KeyError):error='Сұрақтарды, жауаптарды және дұрыс жауап белгілерін толықтырыңыз.'
        return render_template('methodology_manage.html',questions=questions,variant=variant,error=error),400 if error else 200

    @bp.get('')
    @access
    def index():
        with connection() as con:
            rows = con.execute('SELECT id,variant,deadline,finished,score,total FROM methodology_attempts WHERE user=? ORDER BY id DESC', (current_user.id,)).fetchall()
        recent = {}
        for row in rows:
            recent.setdefault(row['variant'], dict(row))
        cards = []
        with connection() as con:hidden={row[0] for row in con.execute('SELECT variant FROM methodology_hidden')}
        for number in range(1, total_variants + 1):
            if number in hidden:continue
            last = recent.get(number)
            status = 'unstarted' if not last else ('incomplete' if last['finished'] is None else ('passed' if last['score']*2 > last['total'] else 'low'))
            cards.append(dict(label=extra_titles.get(number, ''), number=number, start=(number-1)*20+1, end=number*20, last=last,
                              status=status, ready=all(q['correct'] for q in questions_for(number))))
        return render_template('methodology_index.html', title=TITLE, cards=cards, manager=manager(), question_count=len(bank))

    @bp.post('/<int:variant>/start')
    @access
    def start(variant):
        csrf()
        questions = questions_for(variant)
        if not all(q['correct'] for q in questions):
            abort(409, description='Бұл тесттің жауап кілті толықтырылып жатыр.')
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT * FROM methodology_attempts WHERE user=? AND variant=? AND finished IS NULL', (current_user.id, variant)).fetchone()
            if row and row['deadline'] <= time.time():
                finish(con, row, json.loads(row['answers']))
                return redirect(url_for('.result', attempt_id=row['id']))
            if not row:
                now = time.time()
                attempt_id = con.execute('INSERT INTO methodology_attempts(user,variant,nonce,started,deadline,questions) VALUES(?,?,?,?,?,?)',
                    (current_user.id, variant, secrets.token_urlsafe(24), now, now+2700, json.dumps(questions, ensure_ascii=False))).lastrowid
            else:
                attempt_id = row['id']
        return redirect(url_for('.take', attempt_id=attempt_id))

    @bp.get('/attempt/<int:attempt_id>')
    @access
    def take(attempt_id):
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            row = owned(con, attempt_id)
            if row['finished'] is not None:
                return redirect(url_for('.result', attempt_id=attempt_id))
            if row['deadline'] <= time.time():
                finish(con, row, json.loads(row['answers']))
                return redirect(url_for('.result', attempt_id=attempt_id))
        # Never render the answer key or its '+' markers into a live test.
        questions = [dict(number=q['number'], source_number=q.get('source_number',q['number']), text=q['text'], options=q['options'], multiple=len(q['correct']) > 1)
                     for q in json.loads(row['questions'])]
        return render_template('methodology_take.html', title=TITLE, attempt=row, questions=questions,
                               answers=json.loads(row['answers']), remaining=max(0, row['deadline']-time.time()))

    @bp.post('/attempt/<int:attempt_id>/save')
    @access
    def save(attempt_id):
        csrf()
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            row = owned(con, attempt_id)
            if row['finished'] is not None or row['deadline'] <= time.time():
                return jsonify(expired=True), 409
            answers = selection(request.form, json.loads(row['questions']))
            con.execute('UPDATE methodology_attempts SET answers=? WHERE id=?', (json.dumps(answers), attempt_id))
        return jsonify(saved=True)

    @bp.post('/attempt/<int:attempt_id>/submit')
    @access
    def submit(attempt_id):
        csrf()
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            row = owned(con, attempt_id)
            if row['finished'] is None:
                answers = selection(request.form, json.loads(row['questions'])) if row['deadline'] > time.time() else json.loads(row['answers'])
                finish(con, row, answers)
        return redirect(url_for('.result', attempt_id=attempt_id))

    @bp.get('/result/<int:attempt_id>')
    @access
    def result(attempt_id):
        with connection() as con:
            row = owned(con, attempt_id)
        if row['finished'] is None:
            return redirect(url_for('.take', attempt_id=attempt_id))
        answers = json.loads(row['answers'])
        questions = json.loads(row['questions'])
        for q in questions:
            q['selected'] = answers.get(str(q['number']), [])
            q['ok'] = set(q['selected']) == set(q['correct'])
        return render_template('methodology_result.html', title=TITLE, attempt=row, questions=questions,
                               percent=round(row['score']/row['total']*100))

    @bp.after_request
    def no_cache(response):
        response.headers['Cache-Control'] = 'private, no-store'
        response.headers['Vercel-CDN-Cache-Control'] = 'no-store'
        return response

    app.register_blueprint(bp)
