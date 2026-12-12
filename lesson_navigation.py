from content_order import content_order
"""Previous/next lessons within one grade and graduate subject."""


def lesson_order(item):
    return content_order(item)


def lesson_navigation(app, core, material):
    placement = app.extensions.get('graduate_placement')

    def eligible(item):
        if item.parent_id is not None:
            return False
        if item.category == 'magistratura':
            return bool(placement and placement(item)[1] == 'lessons')
        return item.file_type in ('video', 'link')

    if not eligible(material):
        return None
    candidates = core.Material.query.filter_by(category=material.category, parent_id=None).all()
    candidates = [item for item in candidates if eligible(item)]
    if material.category == 'magistratura':
        subject = placement(material)[0]
        candidates = [item for item in candidates if placement(item)[0] == subject]
    candidates.sort(key=lesson_order)
    index = next(i for i, item in enumerate(candidates) if item.id == material.id)
    return {
        'previous': candidates[index - 1] if index else None,
        'next': candidates[index + 1] if index + 1 < len(candidates) else None,
    }
