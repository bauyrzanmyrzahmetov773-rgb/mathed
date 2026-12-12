"""Numbered test sets, keeping existing lessons and class access intact."""
from flask import abort, Response
from flask_login import login_required, current_user
from pathlib import Path
from contextlib import closing
import json
import sqlite3


def init_variant_tests(app, core):
    class VariantQuestion(core.db.Model):
        __tablename__ = 'test_variant_question'
        question_id = core.db.Column(core.db.Integer, core.db.ForeignKey('question.id'), primary_key=True)
        source = core.db.Column(core.db.String(80), nullable=False)
        variant = core.db.Column(core.db.Integer, nullable=False)
        position = core.db.Column(core.db.Integer, nullable=False)
        __table_args__ = (core.db.UniqueConstraint('source', 'variant', 'position'),)

    core.Question.variant_record = core.db.relationship(VariantQuestion, uselist=False, cascade='all, delete-orphan')
    class OptionImage(core.db.Model):
        __tablename__ = 'question_option_image'
        question_id = core.db.Column(core.db.Integer, core.db.ForeignKey('question.id'), primary_key=True)
        position = core.db.Column(core.db.Integer, primary_key=True)
        data = core.db.Column(core.db.LargeBinary, nullable=False)
        mime = core.db.Column(core.db.String(30), nullable=False)
    core.Question.option_images = core.db.relationship(OptionImage, cascade='all, delete-orphan')
    core.Question.image_options = property(lambda q: {im.position for im in q.option_images})

    @app.get('/question-option-image/<int:question_id>/<int:position>')
    @login_required
    def question_option_image(question_id, position):
        question=core.Question.query.filter_by(id=question_id).first()
        if not question: abort(404)
        record=OptionImage.query.filter_by(question_id=question_id,position=position).first()
        if not record: abort(404)
        return Response(record.data,mimetype=record.mime,headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})

    with app.app_context():
        core.db.create_all()

    def variant_results(category):
        """Use the most recent submitted result for each user/variant."""
        if not current_user.is_authenticated:
            return {}
        with closing(sqlite3.connect(Path(app.instance_path) / 'learning_workspace.sqlite3')) as con:
            rows = con.execute('''SELECT t.scope, CASE WHEN t.scope IS NULL THEN a.answers END, a.score, a.total
                FROM attempts a LEFT JOIN timed_tests t ON t.nonce=a.nonce AND t.user=a.user
                WHERE a.user=? AND a.category=? ORDER BY a.id DESC''', (current_user.id, category)).fetchall()
            active = con.execute('SELECT scope FROM timed_tests WHERE user=? AND finished=0',
                                 (current_user.id,)).fetchall()
        results = {}
        for scope, answers, score, total in rows:
            try:
                if scope:
                    saved_category, lesson_id, variant = json.loads(scope)
                    if saved_category != category or lesson_id:
                        continue
                else:
                    # Results from before server timers stored the variant with each answer.
                    records = json.loads(answers)
                    variant = records[0].get('variant') if records else None
                if variant is not None and str(variant) not in results:
                    percent = round(score / total * 100) if total else 0
                    results[str(variant)] = dict(completed=True, status='passed' if total and score * 2 > total else 'low', percent=percent)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                continue
        for (scope,) in active:
            try:
                saved_category, lesson_id, variant = json.loads(scope)
                if saved_category == category and not lesson_id and variant is not None:
                    results.setdefault(str(variant), dict(completed=False, status='incomplete', percent=None))
            except (ValueError, TypeError):
                continue
        return results

    def select_questions(category, selection):
        base = core.Question.query.filter_by(category=category)
        if category != 'math-literacy':
            if selection: abort(400)
            return base.order_by(core.Question.id).all(), [], None
        grouped = (core.db.session.query(VariantQuestion.variant, core.db.func.count(VariantQuestion.question_id))
                   .join(core.Question, core.Question.id == VariantQuestion.question_id)
                   .filter(core.Question.category == category)
                   .group_by(VariantQuestion.variant).order_by(VariantQuestion.variant).all())
        variants = [dict(number=n, count=count) for n, count in grouped]
        general = base.filter(~core.Question.id.in_(core.db.session.query(VariantQuestion.question_id)))
        if not variants:
            if selection: abort(404)
            return general.order_by(core.Question.id).all(), [], None
        if general.count(): variants.append(dict(number='general', count=general.count()))
        if not selection:
            results = variant_results(category)
            for variant in variants:
                variant.update(results.get(str(variant['number']), dict(completed=False, status='unstarted', percent=None)))
            return [], variants, None
        if selection == 'general':
            questions = general.order_by(core.Question.id).all()
        else:
            try: number = int(selection)
            except (ValueError, TypeError): abort(404)
            if str(number) != selection or number not in [v['number'] for v in variants]: abort(404)
            questions = (base.join(VariantQuestion, core.Question.id == VariantQuestion.question_id)
                         .filter(VariantQuestion.variant == number).order_by(VariantQuestion.position).all())
        if not questions: abort(404)
        return questions, variants, selection

    app.extensions['variant_questions'] = select_questions
