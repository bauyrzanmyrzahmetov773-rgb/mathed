from request_security import require_csrf as verify_csrf
from lesson_content import video_lessons, lesson_materials, slide_source
from lesson_navigation import lesson_navigation
from video_embed import youtube_embed
"""MathEd learning workspace. Existing course/user tables stay unchanged."""
from contextlib import contextmanager
from datetime import datetime, date
from pathlib import Path
import json
import secrets
import sqlite3
from urllib.parse import urlparse
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

CATEGORIES = [(f'{n}-класс', f'{n} сынып') for n in range(5, 12)] + [('math-literacy', 'Математикалық сауаттылық')] + [('magistratura', 'Магистратура')]

def init_platform(app, core):
    bp = Blueprint('workspace', __name__)
    path = Path(app.instance_path) / 'learning_workspace.sqlite3'
    path.parent.mkdir(parents=True, exist_ok=True)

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
        CREATE TABLE IF NOT EXISTS lessons(user INTEGER NOT NULL, material INTEGER NOT NULL,
          completed INTEGER NOT NULL DEFAULT 0, saved INTEGER NOT NULL DEFAULT 0,
          note TEXT NOT NULL DEFAULT '', visited TEXT, PRIMARY KEY(user,material));
        CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, user INTEGER NOT NULL,
          title TEXT NOT NULL, due TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY, user INTEGER NOT NULL,
          category TEXT NOT NULL, score INTEGER NOT NULL, total INTEGER NOT NULL,
          answers TEXT NOT NULL, created TEXT NOT NULL, nonce TEXT NOT NULL UNIQUE);
        ''')

    def csrf():
        session.setdefault('workspace_csrf', secrets.token_urlsafe(32))
        return session['workspace_csrf']

    def require_csrf():
        verify_csrf(allow_header=True)

    def state():
        with connection() as con:
            return {r['material']: dict(r) for r in con.execute('SELECT * FROM lessons WHERE user=?', (current_user.id,))}

    def performance():
        grouped = {}
        for result in core.TestResult.query.filter_by(user_id=current_user.id).order_by(core.TestResult.id.desc()).all():
            if result.total and result.category not in grouped:
                grouped[result.category] = dict(category=result.category, topic=dict(CATEGORIES).get(result.category, result.category), accuracy=round(result.score / result.total * 100), correct=result.score, total=result.total)
        return sorted(grouped.values(), key=lambda v: v['accuracy'])

    @app.context_processor
    def common():
        return dict(categories=CATEGORIES, slide_source=slide_source, workspace_csrf=csrf, today=date.today().isoformat())

    @app.after_request
    def private_pages(response):
        if current_user.is_authenticated and response.mimetype == 'text/html':
            response.headers['Cache-Control'] = 'no-store'
        return response

    @login_required
    def dashboard():
        saved_state = state()
        all_materials = core.Material.query.order_by(core.Material.id.desc()).all()
        completed = sum(bool(saved_state.get(m.id, {}).get('completed')) for m in all_materials)
        recent = sorted([m for m in all_materials if saved_state.get(m.id, {}).get('visited')], key=lambda m: saved_state[m.id]['visited'], reverse=True)[:3]
        stats = core.StudentStats.query.filter_by(user_id=current_user.id).first()
        results = core.TestResult.query.filter_by(user_id=current_user.id).order_by(core.TestResult.id.desc()).limit(5).all()
        with connection() as con:
            tasks = con.execute('SELECT * FROM tasks WHERE user=? AND done=0 ORDER BY due,id LIMIT 4', (current_user.id,)).fetchall()
        return render_template('dashboard.html', stats=stats, completed=completed, material_count=len(all_materials), saved_count=sum(bool(v['saved']) for v in saved_state.values()), recent=recent, results=results, tasks=tasks, performance=performance(), notifications=core.Notification.query.order_by(core.Notification.id.desc()).limit(2).all())

    @login_required
    def lessons():
        category = request.args.get('category', 'all')
        query = request.args.get('q', '').strip()[:100]
        kind = 'video'
        only_saved = request.args.get('saved') == '1'
        materials = video_lessons(core.Material.query.order_by(core.Material.id.desc()).all())
        saved_state = state()
        materials = [m for m in materials if (category == 'all' or m.category == category) and (not query or query.casefold() in m.title.casefold()) and (kind == 'all' or (kind == 'video' and m.file_type in ('video','link')) or m.file_type == kind) and (not only_saved or saved_state.get(m.id, {}).get('saved'))]
        return render_template('lessons.html', materials=materials, selected_category=category, query=query, kind=kind, only_saved=only_saved, lesson_state=saved_state)

    @bp.route('/lesson/<int:material_id>')
    @login_required
    def lesson(material_id):
        material = core.db.session.get(core.Material, material_id)
        if not material: abort(404)
        with connection() as con:
            con.execute('INSERT INTO lessons(user,material,visited) VALUES(?,?,?) ON CONFLICT(user,material) DO UPDATE SET visited=excluded.visited', (current_user.id, material_id, datetime.now().isoformat()))
            record = dict(con.execute('SELECT * FROM lessons WHERE user=? AND material=?', (current_user.id, material_id)).fetchone())
        raw = material.file_path or ''
        parsed = urlparse(raw)
        safe_path = raw if (raw.startswith('/uploads/') or parsed.scheme in ('https', 'http')) else ''
        youtube = youtube_embed(raw)
        related = lesson_materials(app, core, material)
        return render_template('lesson_detail.html', material=material, record=record, safe_path=safe_path, youtube=youtube, related=related, lesson_nav=lesson_navigation(app, core, material))

    @bp.route('/api/learning/lesson/<int:material_id>', methods=['POST'])
    @login_required
    def update_lesson(material_id):
        require_csrf()
        if not core.db.session.get(core.Material, material_id): abort(404)
        data = request.get_json(silent=True)
        if not isinstance(data, dict): return jsonify(error='Дерек пішімі дұрыс емес.'), 400
        field = data.get('field')
        value = data.get('value')
        if field not in ('completed', 'saved', 'note'): abort(400)
        if field == 'note':
            if not isinstance(value, str) or len(value) > 10000: abort(400)
        elif not isinstance(value, bool): abort(400)
        with connection() as con:
            con.execute('INSERT OR IGNORE INTO lessons(user,material) VALUES(?,?)', (current_user.id, material_id))
            con.execute(f'UPDATE lessons SET {field}=? WHERE user=? AND material=?', (value, current_user.id, material_id))
        return jsonify(ok=True, value=value)

    @bp.route('/planner', methods=['GET', 'POST'])
    @login_required
    def planner():
        if request.method == 'POST':
            require_csrf()
            title = request.form.get('title', '').strip()
            due = request.form.get('due', '')
            try: date.fromisoformat(due)
            except ValueError: abort(400)
            if not 1 <= len(title) <= 200: abort(400)
            with connection() as con:
                con.execute('INSERT INTO tasks(user,title,due) VALUES(?,?,?)', (current_user.id, title, due))
            return redirect(url_for('workspace.planner'))
        with connection() as con:
            tasks = con.execute('SELECT * FROM tasks WHERE user=? ORDER BY done,due,id', (current_user.id,)).fetchall()
        items = performance()
        return render_template('planner.html', tasks=tasks, performance=items, weak=[item for item in items if item['accuracy'] < 70])

    @bp.route('/api/learning/task/<int:task_id>', methods=['POST'])
    @login_required
    def task(task_id):
        require_csrf()
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get('done'), bool): abort(400)
        with connection() as con:
            result = con.execute('UPDATE tasks SET done=? WHERE id=? AND user=?', (data['done'], task_id, current_user.id))
            if not result.rowcount: abort(404)
        return jsonify(ok=True)

    @login_required
    def learning_plan():
        return redirect(url_for('workspace.planner') + '#recommendations')

    @login_required
    def courses():
        saved_state = state()
        modules = core.CourseModule.query.order_by(core.CourseModule.order_number).all()
        cards = []
        for module in modules:
            lessons = core.CourseLesson.query.filter_by(module_id=module.id).order_by(core.CourseLesson.order_number).all()
            materials = [core.db.session.get(core.Material, lesson.material_id) for lesson in lessons if lesson.material_id]
            materials = [m for m in materials if m]
            cards.append(dict(module=module, materials=materials, completed=sum(bool(saved_state.get(m.id, {}).get('completed')) for m in materials)))
        return render_template('courses.html', cards=cards)

    @login_required
    def tests():
        category = request.args.get('category') or (app.extensions['student_grade_access']() if 'student_grade_access' in app.extensions else None) or '5-класс'
        session.setdefault('test_nonce', secrets.token_urlsafe(24))
        lesson_id = request.args.get('lesson_id', type=int)
        lesson_item = None
        questions = core.Question.query.filter_by(category=category).all()
        if lesson_id:
            lesson_item, questions = app.extensions['lesson_bundle_test'](lesson_id)
            category = lesson_item.category
        variants, selected_variant = [], None
        if not lesson_id:
            questions, variants, selected_variant = app.extensions['variant_questions'](category, request.args.get('variant'))
        timer = app.extensions['test_timer_start'](category, lesson_id, selected_variant) if questions else None
        return render_template('tests.html', selected_category=category, questions=questions, nonce=timer['nonce'] if timer else '', lesson_item=lesson_item, variants=variants, selected_variant=selected_variant, timer=timer)


    @login_required
    def submit_test():
        require_csrf()
        nonce = request.form.get('nonce', '')
        if not nonce: abort(400)
        category = request.form.get('category', '')
        lesson_id = request.form.get('lesson_id', type=int)
        questions = core.Question.query.filter_by(category=category).all()
        if lesson_id:
            lesson_item, questions = app.extensions['lesson_bundle_test'](lesson_id)
            if category != lesson_item.category: abort(400)
        selected_variant = request.form.get('variant') or None
        if not lesson_id:
            questions, _, _ = app.extensions['variant_questions'](category, selected_variant)
        if not questions: abort(400)
        submitted = app.extensions['test_timer_answers'](nonce, category, lesson_id, selected_variant, request.form)
        answers = []
        for question in questions:
            selected = submitted.get(f'question_{question.id}', '')
            options = question.answer_options
            if selected and selected not in [str(n) for n in range(1, len(options)+1)]: abort(400)
            answers.append(dict(variant=selected_variant, question=question.question_text, question_id=question.id, has_image=bool(question.image_record), selected=options[int(selected)-1] if selected else 'Жауап берілмеді', selected_index=int(selected) if selected else 0, correct_index=question.correct_answer, option_image_positions=list(question.image_options), correct=options[question.correct_answer-1], ok=bool(selected) and int(selected)==question.correct_answer))
        score = sum(a['ok'] for a in answers)
        with connection() as con:
            con.execute('BEGIN IMMEDIATE')
            duplicate = con.execute('SELECT id FROM attempts WHERE nonce=? AND user=?', (nonce,current_user.id)).fetchone()
            if duplicate: return redirect(url_for('workspace.review', attempt_id=duplicate['id']))
            rewarded = con.execute('SELECT 1 FROM attempts WHERE user=? AND category=? AND created>=?', (current_user.id,category,date.today().isoformat())).fetchone()
            attempt = con.execute('INSERT INTO attempts(user,category,score,total,answers,created,nonce) VALUES(?,?,?,?,?,?,?)', (current_user.id,category,score,len(questions),json.dumps(answers,ensure_ascii=False),datetime.now().isoformat(),nonce)).lastrowid
        core.db.session.add(core.TestResult(user_id=current_user.id,category=category,score=score,total=len(questions)))
        core.db.session.commit()
        reward = 0 if rewarded else (50 if score==len(questions) else 20)
        if reward: core.add_xp(current_user.id,reward,'Тест тапсырғаны үшін')
        stats = core.update_streak(current_user.id)
        core.give_badge(current_user.id,'First Test','Алғашқы тестті тапсырдыңыз!','🥉')
        if score==len(questions): core.give_badge(current_user.id,'Perfect Score','Тесттен 100% нәтиже көрсеттіңіз!','🏆')
        if stats.streak >= 7: core.give_badge(current_user.id,'7 Day Streak','7 күн қатарынан оқыдыңыз!','🔥')
        if core.TestResult.query.filter_by(user_id=current_user.id).count() >= 10: core.give_badge(current_user.id,'Test Master','10 немесе одан да көп тест тапсырдыңыз!','🎓')
        if stats.xp >= 500: core.give_badge(current_user.id,'500 XP','500 XP жинадыңыз!','⭐')
        app.extensions['test_timer_finish'](nonce)
        session.pop('test_nonce',None)
        flash(f'Тест сақталды. +{reward} XP.' if reward else 'Тест сақталды. Бұл сынып үшін бүгінгі XP берілген.', 'success')
        return redirect(url_for('workspace.review', attempt_id=attempt))

    @bp.route('/results/<int:attempt_id>')
    @login_required
    def review(attempt_id):
        with connection() as con:
            attempt = con.execute('SELECT * FROM attempts WHERE id=? AND user=?', (attempt_id,current_user.id)).fetchone()
        if not attempt: abort(404)
        grade=app.extensions['student_grade_access']() if 'student_grade_access' in app.extensions else None
        if grade is not None and attempt['category']!=grade: abort(403)
        answers = json.loads(attempt['answers'])
        retry_args = dict(category=attempt['category'])
        with connection() as con:
            timed = con.execute('SELECT scope FROM timed_tests WHERE nonce=? AND user=?', (attempt['nonce'],current_user.id)).fetchone()
        if timed:
            category, lesson_id, variant = json.loads(timed['scope'])
            if category == attempt['category']:
                if lesson_id: retry_args['lesson_id'] = lesson_id
                elif variant: retry_args['variant'] = variant
        elif answers and answers[0].get('variant'):
            retry_args['variant'] = answers[0]['variant']
        unanswered = sum(a.get('selected_index') == 0 or a.get('selected') == 'Жауап берілмеді' for a in answers)
        return render_template('review.html', attempt=attempt, answers=answers,
                               unanswered=unanswered, wrong=max(0,attempt['total']-attempt['score']-unanswered),
                               retry_url=url_for('tests', **retry_args), retry_variant=retry_args.get('variant'))

    @bp.route('/results')
    @login_required
    def results():
        with connection() as con:
            attempts = con.execute('SELECT * FROM attempts WHERE user=? ORDER BY id DESC LIMIT 100', (current_user.id,)).fetchall()
        grade=app.extensions['student_grade_access']() if 'student_grade_access' in app.extensions else None
        if grade is not None: attempts=[a for a in attempts if a['category']==grade]
        old_results = core.TestResult.query.filter_by(user_id=current_user.id).order_by(core.TestResult.id.desc()).limit(100).all()
        return render_template('results.html', attempts=attempts, old_results=old_results)

    app.register_blueprint(bp)
    for endpoint, view in dict(dashboard=dashboard, lessons=lessons, courses=courses, learning_plan=learning_plan, tests=tests, submit_test=submit_test).items():
        app.view_functions[endpoint] = view
    app.config['TEMPLATES_AUTO_RELOAD'] = True
