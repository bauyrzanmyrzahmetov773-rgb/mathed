from word_materials import is_docx
from material_navigation import material_neighbors, material_order
"""Student slide library; existing material records and uploads stay unchanged."""
from pathlib import PurePosixPath
from urllib.parse import urlparse
from flask import Blueprint, abort, render_template, request
from flask_login import login_required


def is_slide(item):
    extension = PurePosixPath(urlparse(item.file_path or '').path).suffix.lower()
    return is_docx(item) or item.file_type == 'pdf' or (item.file_type not in ('video', 'link') and extension in ('.pdf', '.ppt', '.pptx'))


def safe_slide_path(item):
    value = item.file_path or ''
    parsed = urlparse(value)
    return value if value.startswith('/uploads/') or parsed.scheme in ('https', 'http') else ''


def init_student_materials(app, core):
    bp = Blueprint('student_materials', __name__)

    def allowed_query():
        query = core.Material.query
        access = app.extensions.get('student_grade_access')
        grade = access() if access else None
        if grade is not None:
            query = query.filter_by(category=grade or '__unassigned__')
        return query

    @bp.get('/materials')
    @login_required
    def index():
        category = request.args.get('category', 'all')
        subject = request.args.get('subject', 'all')
        search = request.args.get('q', '').strip()[:100]
        items = allowed_query().order_by(core.Material.id.desc()).all()
        placement = app.extensions.get('graduate_placement')
        items = [item for item in items if is_slide(item)
                 and (category == 'all' or item.category == category)
                 and (not search or search.casefold() in item.title.casefold())
                 and (subject == 'all' or (item.category == 'magistratura' and placement and placement(item)[0] == subject))]
        items.sort(key=material_order)
        return render_template('student_materials.html', materials=items, selected_category=category, selected_subject=subject, query=search)

    @bp.get('/materials/<int:material_id>')
    @login_required
    def detail(material_id):
        item = allowed_query().filter_by(id=material_id).first_or_404()
        if not is_slide(item):
            abort(404)
        parent = allowed_query().filter_by(id=item.parent_id).first() if item.parent_id else None
        if parent and parent.file_type not in ('video', 'link'):
            parent = None
        candidates = [other for other in allowed_query().filter_by(category=item.category).all() if is_slide(other)]
        navigation = material_neighbors(app, item, candidates)
        return render_template('student_material_detail.html', material_nav=navigation, material=item, safe_path=safe_slide_path(item),
                               is_pdf=item.file_type == 'pdf' or urlparse(item.file_path or '').path.lower().endswith('.pdf'), parent=parent)

    app.register_blueprint(bp)
