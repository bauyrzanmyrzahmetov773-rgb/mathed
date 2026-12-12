from lesson_content import video_lessons
"""Graduate subject navigation and additive content placement metadata."""
from functools import wraps
from flask import Blueprint, abort, g, has_request_context, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required
from sqlalchemy import event

SUBJECTS = {'english': 'Ағылшын', 'mathematics': 'Математика', 'methodology': 'Математика оқыту әдістемесі'}
SECTIONS = {'lessons': 'Сабақ', 'materials': 'Материал', 'tests': 'Тест'}


def init_graduate_sections(app, core):
    bp = Blueprint('graduate', __name__, url_prefix='/magistratura')

    class MaterialPlacement(core.db.Model):
        __tablename__ = 'graduate_material_placement'
        material_id = core.db.Column(core.db.Integer, core.db.ForeignKey('material.id'), primary_key=True)
        subject = core.db.Column(core.db.String(30), nullable=False)
        section = core.db.Column(core.db.String(30), nullable=False)

    class QuestionPlacement(core.db.Model):
        __tablename__ = 'graduate_question_placement'
        question_id = core.db.Column(core.db.Integer, core.db.ForeignKey('question.id'), primary_key=True)
        subject = core.db.Column(core.db.String(30), nullable=False)

    core.Material.graduate_placement = core.db.relationship(MaterialPlacement, uselist=False, cascade='all, delete-orphan')
    core.Question.graduate_placement = core.db.relationship(QuestionPlacement, uselist=False, cascade='all, delete-orphan')

    def placement(item):
        record = getattr(item, 'graduate_placement', None) if item else None
        if record:
            return record.subject, getattr(record, 'section', 'tests')
        return 'mathematics', ('tests' if isinstance(item, core.Question) else 'lessons' if item and item.file_type in ('video', 'link') else 'materials')

    with app.app_context():
        core.db.create_all()
        # Preserve IDs, attachments and results. Old unlabelled content defaults to mathematics.
        for model, mapping in ((core.Material, MaterialPlacement), (core.Question, QuestionPlacement)):
            for item in model.query.filter_by(category='magistratura').all():
                if not item.graduate_placement:
                    subject, section = placement(item)
                    title = getattr(item, 'title', '') or ''
                    if 'әдістеме' in title.casefold(): subject = 'methodology'
                    elif 'ағылшын' in title.casefold(): subject = 'english'
                    item.graduate_placement = mapping(subject=subject, **({'section': section} if model is core.Material else {}))
        core.db.session.commit()

    def access(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if not session.get('is_curator') and current_user.role not in ('admin', 'curator') and current_user.grade != 'magistratura':
                abort(403, description='Бұл бөлім тек Магистратура сыныбына қолжетімді.')
            return view(*args, **kwargs)
        return wrapped

    def catalog_data():
        """Load graduate relationships once per request, without per-lesson queries."""
        from sqlalchemy.orm import selectinload
        if has_request_context() and hasattr(g, 'graduate_catalog_data'):
            return g.graduate_catalog_data
        materials=core.Material.query.filter_by(category='magistratura').options(
            selectinload(core.Material.bundle),selectinload(core.Material.graduate_placement)).all()
        questions=core.Question.query.filter_by(category='magistratura').options(
            selectinload(core.Question.graduate_placement)).all()
        data=(materials,questions)
        if has_request_context():g.graduate_catalog_data=data
        return data

    def lesson_tests(subject):
        from content_order import content_order
        materials,questions=catalog_data()
        valid_ids={q.id for q in questions}
        items=sorted((m for m in materials if m.file_type in ('video','link')
                      and placement(m)[0]==subject and m.bundle),key=content_order)
        return [dict(material=m,count=len(valid_ids.intersection(m.bundle.question_ids or [])))
                for m in items if valid_ids.intersection(m.bundle.question_ids or [])]

    def subject_questions(subject):
        materials,questions=catalog_data()
        attached={qid for m in materials if m.bundle for qid in (m.bundle.question_ids or [])}
        return sorted((q for q in questions if placement(q)[0]==subject and q.id not in attached),key=lambda q:q.id)

    @app.context_processor
    def context():
        return dict(graduate_subjects=SUBJECTS, graduate_sections=SECTIONS, graduate_placement=placement,
                    graduate_lesson_tests=lesson_tests, graduate_question_count=lambda subject: len(subject_questions(subject)))

    @bp.get('')
    @access
    def index():
        section=request.args.get('section','lessons')
        if section not in SECTIONS:abort(404)
        return render_template('graduate.html', subject=None, section=section, materials=[])

    old_methodology = app.view_functions['methodology.index']

    @bp.get('/<subject>/<section>')
    @access
    def section(subject, section):
        if subject not in SUBJECTS or section not in SECTIONS: abort(404)
        if subject == 'methodology' and section == 'tests':
            return old_methodology()
        items = [m for m in core.Material.query.filter_by(category='magistratura').order_by(core.Material.id.desc()).all() if placement(m) == (subject, section)] if section != 'tests' else []
        if section == 'lessons': items = video_lessons(items)
        return render_template('graduate.html', subject=subject, section=section, materials=items,
                               question_count=len(subject_questions(subject)) if section == 'tests' else 0)

    # Keep old links usable while removing the old separate tab.
    @access
    def old_index():
        return redirect(url_for('graduate.section', subject='methodology', section='tests'))
    app.view_functions['methodology.index'] = old_index

    old_questions = app.extensions['variant_questions']
    def questions(category, selection):
        if category != 'magistratura': return old_questions(category, selection)
        if not selection: return old_questions(category, selection)  # existing attempts remain valid
        if not selection.startswith('graduate-') or selection[9:] not in SUBJECTS: abort(400)
        return subject_questions(selection[9:]), [], selection
    app.extensions['variant_questions'] = questions

    @app.before_request
    def navigation_and_validation():
        if request.method == 'GET' and current_user.is_authenticated:
            grade = app.extensions['student_grade_access']()
            cat = request.args.get('category')
            if request.endpoint in ('lessons', 'tests') and not request.args.get('lesson_id') and not request.args.get('variant') and not request.args.get('saved'):
                if cat == 'magistratura' or (grade == 'magistratura' and cat in (None, 'all')):
                    return redirect(url_for('graduate.index',section='tests' if request.endpoint=='tests' else 'lessons'))
        if request.method != 'POST' or not session.get('is_curator'): return
        endpoint = request.endpoint
        editable = endpoint in ('add_material', 'add_question', 'material_editor.edit', 'lesson_bundles.edit') or (endpoint == 'curator_management.edit' and request.view_args.get('kind') == 'questions')
        if not editable: return
        g.graduate_edit = True
        if request.form.get('category') != 'magistratura': return
        subject = request.form.get('graduate_subject')
        section = request.form.get('graduate_section')
        is_question = endpoint == 'add_question' or endpoint == 'curator_management.edit'
        bundle = endpoint == 'lesson_bundles.edit'
        allowed = ('tests',) if is_question else ('lessons',) if bundle else ('lessons', 'materials')
        if subject not in SUBJECTS or section not in allowed:
            abort(400, description='Магистратура пәні мен бөлімін таңдаңыз.')
        g.graduate_destination = (subject, section)
        parent_id = request.form.get('parent_id')
        if parent_id:
            try: parent = core.db.session.get(core.Material, int(parent_id))
            except ValueError: abort(400)
            if not parent or parent.category != 'magistratura' or placement(parent)[0] != subject:
                abort(400, description='Байланыстырылатын сабақ сол пәнге тиесілі болуы керек.')
        if bundle:
            for qid in request.form.getlist('question_ids'):
                try: q = core.db.session.get(core.Question, int(qid))
                except ValueError: abort(400)
                if not q or q.category != 'magistratura' or placement(q)[0] != subject:
                    abort(400, description='Тест сұрақтары таңдалған пәнге тиесілі болуы керек.')
        # Prevent silently leaving children or linked questions under another subject.
        mid = (request.view_args or {}).get('mid')
        if mid and not is_question:
            item = core.db.session.get(core.Material, mid)
            if item and item.category == 'magistratura' and placement(item)[0] != subject:
                children = core.Material.query.filter_by(parent_id=mid).all()
                if any(placement(child)[0] != subject for child in children):
                    abort(400, description='Алдымен осы сабақтың тіркелген материалдарын жаңа пәнге ауыстырыңыз.')
                linked = item.bundle.question_ids if item.bundle else []
                if endpoint != 'lesson_bundles.edit' and any(placement(q)[0] != subject for q in core.Question.query.filter(core.Question.id.in_(linked)).all()):
                    abort(400, description='Алдымен сабаққа байланыстырылған тест сұрақтарын ажыратыңыз.')
        if mid and is_question:
            for material in core.Material.query.filter_by(category='magistratura').all():
                if material.bundle and mid in material.bundle.question_ids and placement(material)[0] != subject:
                    abort(400, description='Сұрақты басқа пәнге ауыстырмас бұрын сабақтан ажыратыңыз.')

    @event.listens_for(core.db.session, 'before_flush')
    def save_placement(db, context, instances):
        if not has_request_context() or not getattr(g, 'graduate_edit', False): return
        for item in list(db.new) + list(db.dirty):
            if not isinstance(item, (core.Material, core.Question)): continue
            if item.category != 'magistratura':
                item.graduate_placement = None
                continue
            subject, section = g.graduate_destination
            if isinstance(item, core.Question):
                if not item.graduate_placement: item.graduate_placement = QuestionPlacement(subject=subject)
                else: item.graduate_placement.subject = subject
            else:
                if request.endpoint == 'lesson_bundles.edit' and item.parent_id: section = 'materials'
                if not item.graduate_placement: item.graduate_placement = MaterialPlacement(subject=subject, section=section)
                else: item.graduate_placement.subject, item.graduate_placement.section = subject, section

    app.extensions['graduate_placement'] = placement
    app.register_blueprint(bp)
