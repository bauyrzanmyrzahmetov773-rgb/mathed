"""Shared CSRF verification; callers keep their existing accepted token sources."""
import secrets
from flask import abort, request, session


def require_csrf(*, allow_header=False):
    expected=session.get('workspace_csrf','')
    supplied=(request.headers.get('X-CSRF-Token') if allow_header else None) or request.form.get('csrf_token','')
    if not expected or not supplied or not secrets.compare_digest(expected,supplied):
        abort(403)
