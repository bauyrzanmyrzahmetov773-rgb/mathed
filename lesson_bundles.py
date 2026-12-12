from request_security import require_csrf as verify_csrf
import json
"""Video lessons with attached slides and a topic-specific question selection."""
from pathlib import Path
from uuid import uuid4
import secrets
import imghdr
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, session
from flask_login import login_required
from material_editor import youtube_embed
from grade_access import GRADES


def init_lesson_bundles(app, core):
    class Bundle(core.db.Model):
        __tablename__ = 'lesson_bundle'
        material_id = core.db.Column(core.db.Integer, core.db.ForeignKey('material.id'), primary_key=True)
        question_ids = core.db.Column(core.db.JSON, nullable=False, default=list)

    core.Material.bundle = core.db.relationship(Bundle, uselist=False, cascade='all, delete-orphan')
    with app.app_context():
        core.db.create_all()
    bp = Blueprint('lesson_bundles', __name__)
    root = Path(app.config['UPLOAD_FOLDER']).resolve()

    def csrf():
        verify_csrf(allow_header=True)

    def lesson(mid):
        item = core.Material.query.filter_by(id=mid).first_or_404()
        if item.file_type not in ('video', 'link'):
            abort(404)
        return item

    def questions(item):
        ids = item.bundle.question_ids if item.bundle else []
        found = {q.id: q for q in core.Question.query.filter(core.Question.id.in_(ids), core.Question.category == item.category).all()}
        return [found[qid] for qid in ids if qid in found]

    def unlocked(item):
        return session.get('is_curator') or str(item.id) in session.get('finished_videos', [])

    def test_context(mid):
        item = lesson(mid)
        if not unlocked(item):
            abort(403, description='Алдымен бейнесабақты соңына дейін көріңіз.')
        return item, questions(item)

    app.extensions['lesson_bundle_test'] = test_context

    @app.context_processor
    def context():
        return dict(bundle_questions=questions, bundle_unlocked=unlocked)

    @bp.post('/api/lesson/<int:mid>/video-finished')
    @login_required
    def finished(mid):
        csrf()
        lesson(mid)
        ids = session.get('finished_videos', [])
        session['finished_videos'] = (ids + [str(mid)])[-100:] if str(mid) not in ids else ids
        return jsonify(ok=True)

    @bp.route('/curator/lesson/new', methods=['GET', 'POST'])
    @bp.route('/curator/lesson/<int:mid>/edit', methods=['GET', 'POST'])
    def edit(mid=None):
        if not session.get('is_curator'):
            return redirect('/curator-login')
        item = lesson(mid) if mid else None
        slides = core.Material.query.filter_by(parent_id=mid).filter(core.Material.file_type.in_(['pdf', 'word'])).all() if mid else []
        values = dict(title=item.title if item else '', category=item.category if item else '',
                      video_kind=item.file_type if item else 'video', link_url=item.file_path if item and item.file_type == 'link' else '')
        selected = item.bundle.question_ids if item and item.bundle else []
        new_rows = []
        error = None
        if request.method == 'POST':
            csrf()
            values = {key: request.form.get(key, '').strip() for key in values}
            selected = request.form.getlist('question_ids')
            pending = []
            try:
                if not 1 <= len(values['title']) <= 200 or values['category'] not in dict(GRADES):
                    raise ValueError('Сабақ атауы мен сыныбын дұрыс толтырыңыз.')
                if values['video_kind'] not in ('video', 'link'):
                    raise ValueError('Видео түрін таңдаңыз.')
                selected = list(dict.fromkeys(int(x) for x in selected))
                valid = core.Question.query.filter(core.Question.id.in_(selected), core.Question.category == values['category']).all()
                if len(valid) != len(selected):
                    raise ValueError('Тест сұрақтары сабақтың сыныбына сәйкес болуы керек.')
                texts = request.form.getlist('new_question')
                options = [request.form.getlist('new_option' + str(n)) for n in range(1, 6)]
                packed = request.form.getlist('new_options')
                correct = request.form.getlist('new_correct')
                if len(texts) > 50 or (len(correct)!=len(texts) or (len(packed)!=len(texts) if packed else any(len(a)!=len(texts) for a in options))):
                    raise ValueError('Тест сұрақтарының пішімі дұрыс емес (ең көбі 50).')
                for i, text in enumerate(texts):
                    try: answers=json.loads(packed[i]) if packed else [a[i] for a in options]
                    except (ValueError,TypeError):raise ValueError('Жауап пішімі дұрыс емес.')
                    if not isinstance(answers,list) or not 2<=len(answers)<=8 or any(not isinstance(x,str) for x in answers):raise ValueError('2–8 жауап енгізіңіз.')
                    row = dict(text=text.strip(), options=[a.strip() for a in answers], correct=correct[i])
                    new_rows.append(row)
                images = request.files.getlist('new_question_image')
                if images and len(images) != len(new_rows):
                    raise ValueError('Суреттер мен сұрақтар саны сәйкес емес.')
                for index, row in enumerate(new_rows):
                    row['image'] = None
                    if images and images[index].filename:
                        image_data = images[index].read(5 * 1024 * 1024 + 1)
                        kind = imghdr.what(None, h=image_data)
                        if len(image_data) > 5 * 1024 * 1024 or kind not in ('png', 'jpeg', 'webp'):
                            raise ValueError('Сурет үшін PNG, JPG немесе WebP таңдаңыз (ең көбі 5 МБ).')
                        row['image'] = (image_data, {'png':'image/png','jpeg':'image/jpeg','webp':'image/webp'}[kind])
                    if not 1 <= len(row['text']) <= 500 or any(not 1 <= len(o) <= 200 for o in row['options']) or row['correct'] not in {str(n) for n in range(1,len(row['options'])+1)}:
                        raise ValueError('Әр сұраққа мәтін, 2–8 жауап және дұрыс жауапты толтырыңыз.')

                def upload(field, allowed, folder, limit):
                    f = request.files.get(field)
                    if not f or not f.filename:
                        return None
                    ext = Path(f.filename).suffix.lower()
                    if ext not in allowed:
                        raise ValueError('Файл түрі қолдау таппайды: ' + ', '.join(sorted(allowed)))
                    f.stream.seek(0, 2)
                    size = f.stream.tell()
                    f.stream.seek(0)
                    if not 0 < size <= limit * 1024 * 1024:
                        raise ValueError(f'Файл бос болмауы және {limit} МБ-тан аспауы керек.')
                    name = uuid4().hex + ext
                    target = root / folder / name
                    pending.append((f, target))
                    return '/uploads/' + folder + '/' + name

                video = upload('video', {'.mp4', '.webm', '.mov', '.m4v'}, 'videos', 100) if values['video_kind'] == 'video' else None
                if values['video_kind'] == 'link':
                    if not youtube_embed(values['link_url']):
                        raise ValueError('Дұрыс YouTube сілтемесін енгізіңіз.')
                    video = values['link_url']
                if not video and (not item or item.file_type != values['video_kind']):
                    raise ValueError('Бейне файлын таңдаңыз.')
                slide_path = upload('slides', {'.pdf', '.ppt', '.pptx'}, 'slides', 20)
                if item and item.category != values['category'] and slides:
                    raise ValueError('Слайдтары бар сабақтың сыныбын осы бетте ауыстыруға болмайды.')
                if not item:
                    item = core.Material()
                    core.db.session.add(item)
                item.title = values['title']
                item.category = values['category']
                item.file_type = values['video_kind']
                if video:
                    item.file_path = video
                core.db.session.flush()
                if slide_path:
                    core.db.session.add(core.Material(title=values['title'] + ' — слайд', category=item.category,
                        file_type='pdf' if slide_path.endswith('.pdf') else 'word', file_path=slide_path, parent_id=item.id))
                for row in new_rows:
                    q = core.Question(category=item.category, question_text=row['text'], correct_answer=int(row['correct']),
                        **{'option' + str(n+1): value for n, value in enumerate((row['options']+['']*5)[:5])})
                    q.choices_record = core.Question.choices_record.property.mapper.class_(options=row['options'])
                    if row.get('image'):
                        image_model = core.Question.image_record.property.mapper.class_
                        q.image_record = image_model(data=row['image'][0], mime=row['image'][1])
                    core.db.session.add(q)
                    core.db.session.flush()
                    selected.append(q.id)
                if not item.bundle:
                    item.bundle = Bundle()
                item.bundle.question_ids = selected
                for f, target in pending:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    f.save(target)
                core.db.session.commit()
                flash('Видео, слайд және тест бір сабаққа сақталды.', 'success')
                return redirect('/lesson/' + str(item.id))
            except ValueError as exc:
                core.db.session.rollback()
                error = str(exc)
            except Exception:
                core.db.session.rollback()
                for _, target in pending:
                    if target.is_file():
                        target.unlink()
                raise
        available = core.Question.query.order_by(core.Question.id).all()
        return render_template('lesson_bundle_edit.html', material=item, values=values, slides=slides,
            selected=[str(x) for x in selected], available=available, new_rows=new_rows, error=error), 400 if error else 200

    @bp.post('/curator/lesson/<int:mid>/delete-test')
    def delete_test(mid):
        if not session.get('is_curator'):abort(403)
        csrf()
        item=lesson(mid)
        if not item.bundle:abort(404)
        ids=list(item.bundle.question_ids or [])
        shared={qid for other in Bundle.query.filter(Bundle.material_id!=mid).all() for qid in (other.question_ids or [])}
        item.bundle.question_ids=[]
        for question in core.Question.query.filter(core.Question.id.in_([qid for qid in ids if qid not in shared]),core.Question.category==item.category).all():
            core.db.session.delete(question)
        core.db.session.commit()
        flash('Сабақтың тесті өшірілді.','success')
        return redirect('/tests?category='+item.category)

    app.register_blueprint(bp)
