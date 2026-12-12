from flask import request,session,g,abort,Response,redirect,flash
from flask_login import login_required
from sqlalchemy import event
import imghdr,secrets

LIMIT=5*1024*1024

def init_question_images(app,core):
    class QuestionImage(core.db.Model):
        __tablename__='question_image'
        question_id=core.db.Column(core.db.Integer,core.db.ForeignKey('question.id'),primary_key=True)
        data=core.db.Column(core.db.LargeBinary,nullable=False)
        mime=core.db.Column(core.db.String(30),nullable=False)
    core.Question.image_record=core.db.relationship(QuestionImage,uselist=False,cascade='all, delete-orphan')
    with app.app_context():core.db.create_all()

    @app.before_request
    def capture_image():
        if request.method!='POST' or not (request.endpoint=='add_question' or (request.endpoint=='curator_management.edit' and request.view_args.get('kind')=='questions')):return
        if not session.get('is_curator'):return redirect('/curator-login')
        if not session.get('workspace_csrf') or not secrets.compare_digest(session['workspace_csrf'],request.form.get('csrf_token','')):abort(403)
        upload=request.files.get('question_image')
        g.question_image=None
        g.remove_question_image=request.form.get('remove_image')=='1'
        if upload and upload.filename:
            data=upload.read(LIMIT+1)
            kind=imghdr.what(None,h=data)
            if len(data)>LIMIT or kind not in ('png','jpeg','webp'):
                flash('Сурет сақталмады: PNG, JPG немесе WebP таңдаңыз (ең көбі 5 МБ).','error')
                return redirect(request.path if request.endpoint!='add_question' else '/curator#question')
            g.question_image=(data,{'png':'image/png','jpeg':'image/jpeg','webp':'image/webp'}[kind])

    @event.listens_for(core.db.session,'before_flush')
    def attach_image(db,context,instances):
        from flask import has_request_context
        if not has_request_context():return
        image=getattr(g,'question_image',None);remove=getattr(g,'remove_question_image',False)
        if not image and not remove:return
        for item in list(db.new)+list(db.dirty):
            if isinstance(item,core.Question):
                if image:
                    if item.image_record:item.image_record.data,item.image_record.mime=image
                    else:item.image_record=QuestionImage(data=image[0],mime=image[1])
                elif remove:item.image_record=None

    @app.route('/question-image/<int:question_id>')
    @login_required
    def question_image(question_id):
        item=core.db.session.get(core.Question,question_id)
        if not item or not item.image_record:abort(404)
        return Response(item.image_record.data,mimetype=item.image_record.mime,headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
