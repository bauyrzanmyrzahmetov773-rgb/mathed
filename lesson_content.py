"""Video-only lesson lists and slides belonging to a video."""
import re
from urllib.parse import urlparse


def video_lessons(items):
    return [item for item in items if item.file_type in ('video', 'link') and item.parent_id is None]


def title_key(title):
    return re.sub(r'[\s\W_]+', '', (title or '').casefold())


def lesson_materials(app, core, material):
    related = core.Material.query.filter_by(parent_id=material.id, category=material.category).order_by(core.Material.id).all()
    if material.file_type not in ('video', 'link'):
        return related
    # Recover unlinked legacy slides only when the full title has one exact match.
    items = core.Material.query.filter_by(category=material.category).all()
    placement = app.extensions.get('graduate_placement')
    def same_subject(item):
        return material.category != 'magistratura' or (placement and placement(item)[0] == placement(material)[0])
    videos = [item for item in video_lessons(items) if same_subject(item)]
    for slide in items:
        if slide.parent_id is not None or slide.file_type not in ('pdf', 'word', 'document') or not same_subject(slide):
            continue
        base = re.sub(r'\s*[-–—:]?\s*слайд(?:тар)?\s*$', '', slide.title or '', flags=re.I)
        if base == slide.title:
            continue
        matches = [item for item in videos if title_key(item.title) == title_key(base)]
        if len(matches) == 1 and matches[0].id == material.id:
            related.append(slide)
    return sorted(related, key=lambda item: item.id)


def slide_source(item):
    raw = item.file_path or ''
    parsed = urlparse(raw)
    return raw if (raw.startswith('/uploads/') or parsed.scheme in ('https', 'http')) else ''
