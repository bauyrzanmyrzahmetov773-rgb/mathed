"""Curator-only material preview and editing, preserving existing lesson IDs."""
from functools import wraps
from pathlib import Path
import secrets
from uuid import uuid4
from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, session, url_for
from werkzeug.utils import secure_filename

from video_embed import youtube_embed

def init_material_editor(app, core):
    bp=Blueprint('material_editor',__name__)
    types={'video':{'.mp4','.webm','.mov','.m4v'},'pdf':{'.pdf'},'word':{'.doc','.docx'}}
    categories={f'{n}-класс' for n in range(5,12)}|{'math-literacy'} | {'magistratura'}
    root=(Path(app.root_path)/app.config.get('UPLOAD_FOLDER','uploads')).resolve()

    def curator_only(view):
        @wraps(view)
        def wrapped(*args,**kwargs):
            if not session.get('is_curator'):return redirect(url_for('curator_login'))
            return view(*args,**kwargs)
        return wrapped

    def material(mid):
        item=core.db.session.get(core.Material,mid)
        if item is None:abort(404)
        return item

    def file_path(item):
        raw=item.file_path or ''
        if not raw.startswith('/uploads/'):abort(404)
        path=(root/raw[len('/uploads/'):]).resolve()
        if not path.is_relative_to(root) or not path.is_file():abort(404)
        return path

    @bp.route('/curator/material/<int:mid>')
    @curator_only
    def preview(mid):
        item=material(mid)
        return render_template('material_preview.html',material=item,embed=youtube_embed(item.file_path or ''))

    @bp.route('/curator/material/<int:mid>/file')
    @curator_only
    def file(mid):
        item=material(mid)
        path=file_path(item)
        mimetype='video/mp4' if item.file_type=='video' and not path.suffix else None
        return send_file(path,conditional=True,as_attachment=request.args.get('download')=='1' or item.file_type not in ('video','pdf'),mimetype=mimetype)

    @bp.route('/curator/material/<int:mid>/edit',methods=['GET','POST'])
    @curator_only
    def edit(mid):
        item=material(mid)
        session.setdefault('material_edit_csrf',secrets.token_urlsafe(32))
        error=None
        values={'title':item.title,'category':item.category,'file_type':item.file_type,'parent_id':str(item.parent_id or ''),'link_url':item.file_path if item.file_type=='link' else ''}
        if request.method=='POST':
            if not secrets.compare_digest(session['material_edit_csrf'],request.form.get('csrf_token','')):abort(403)
            values={key:request.form.get(key,'').strip() for key in values}
            title,category,kind=values['title'],values['category'],values['file_type']
            parent=None
            upload=request.files.get('file')
            if not 1<=len(title)<=200:error='Атауы 1–200 таңбадан тұруы керек.'
            elif category not in categories:error='Сыныпты таңдаңыз.'
            elif kind not in (*types,'link'):error='Материал түрі дұрыс емес.'
            if not error and values['parent_id']:
                try:parent=core.db.session.get(core.Material,int(values['parent_id']))
                except ValueError:parent=None
                if not parent or parent.id==mid or parent.file_type not in ('video','link') or parent.category!=category:error='Осы сыныптағы басқа бейнесабақты таңдаңыз.'
                else:
                    seen={mid};cursor=parent
                    while cursor:
                        if cursor.id in seen:error='Сабақтар бір-біріне тәуелді болмауы керек.';break
                        seen.add(cursor.id);cursor=core.db.session.get(core.Material,cursor.parent_id) if cursor.parent_id else None
            replacement=None
            new_path=item.file_path
            if not error:
                if kind=='link':
                    if not youtube_embed(values['link_url']):error='Дұрыс HTTPS YouTube сілтемесін енгізіңіз.'
                    else:new_path=values['link_url']
                elif upload and upload.filename:
                    suffix=Path(upload.filename).suffix.lower()
                    if suffix not in types[kind]:error='Файл кеңейтімі таңдалған материал түріне сәйкес емес.'
                    else:
                        folder={'video':'videos','pdf':'pdf','word':'documents'}[kind]
                        name=uuid4().hex+'_'+(secure_filename(Path(upload.filename).stem)[:70] or 'material')+suffix
                        replacement=root/folder/name
                        new_path=f'/uploads/{folder}/{name}'
                elif kind!=item.file_type:error='Материал түрін өзгерткенде жаңа файлды таңдаңыз.'
            if not error:
                try:
                    if replacement:
                        replacement.parent.mkdir(parents=True,exist_ok=True)
                        upload.save(replacement)
                    item.title=title;item.category=category;item.file_type=kind
                    item.parent_id=parent.id if parent else None;item.file_path=new_path
                    core.db.session.commit()
                except Exception:
                    core.db.session.rollback()
                    if replacement and replacement.is_file():replacement.unlink()
                    raise
                flash('Материал өзгерістері сақталды.','success')
                return redirect(url_for('material_editor.preview',mid=mid))
        parents=core.Material.query.filter(core.Material.id!=mid,core.Material.file_type.in_(['video','link'])).all()
        return render_template('material_edit.html',material=item,values=values,parents=parents,error=error,csrf=session['material_edit_csrf']),400 if error else 200

    app.register_blueprint(bp)
