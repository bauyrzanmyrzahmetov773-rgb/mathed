from content_order import content_order


def material_order(item):
    return content_order(item)


def material_neighbors(app, item, candidates):
    candidates = [other for other in candidates if other.category == item.category]
    placement = app.extensions.get('graduate_placement')
    if item.category == 'magistratura':
        if not placement:
            return {'previous': None, 'next': None}
        candidates = [other for other in candidates if placement(other)[0] == placement(item)[0]]
    candidates.sort(key=material_order)
    position = next(index for index, other in enumerate(candidates) if other.id == item.id)
    return {'previous': candidates[position - 1] if position else None,
            'next': candidates[position + 1] if position + 1 < len(candidates) else None}
