"""Class assignment and server-side learning-content authorization."""
from flask import abort, has_request_context, request, session, redirect, flash
from flask_login import current_user
from sqlalchemy import event
from sqlalchemy.orm import with_loader_criteria
from werkzeug.security import generate_password_hash

GRADES = [(f'{n}-класс', f'{n} сынып') for n in range(5, 12)] + [('math-literacy', 'Математикалық сауаттылық')] + [('magistratura', 'Магистратура')]

def init_grade_access(app, core):
    class StudentGrade(core.db.Model):
        __tablename__ = 'student_grade'
        user_id = core.db.Column(core.db.Integer, core.db.ForeignKey('user.id'), primary_key=True)
        category = core.db.Column(core.db.String(50), nullable=False)
    core.User.grade_record = core.db.relationship(StudentGrade, uselist=False, cascade='all, delete-orphan')
    def get_grade(user):
        return user.grade_record.category if user.grade_record else ''
    def set_grade(user, value):
        if value not in dict(GRADES): raise ValueError('Invalid grade')
        if user.grade_record: user.grade_record.category=value
        else: user.grade_record=StudentGrade(category=value)
    core.User.grade=property(get_grade,set_grade)
    with app.app_context(): core.db.create_all()

    def student():
        return current_user.is_authenticated and current_user.role=='student' and not session.get('is_curator')
    app.extensions['student_grade_access']=lambda: current_user.grade if student() else None

    @event.listens_for(core.db.session, 'do_orm_execute')
    def restrict_content(execute_state):
        if not execute_state.is_select or not has_request_context():return
        protected=(core.Material,core.Question,core.CourseModule,core.TestResult)
        entities={d.get('entity') for d in execute_state.statement.column_descriptions} if hasattr(execute_state.statement,'column_descriptions') else set()
        if not entities.intersection(protected) or not student():return
        grade=current_user.grade or '__unassigned__'
        for model in protected:
            execute_state.statement=execute_state.statement.options(with_loader_criteria(model,model.category==grade,include_aliases=True))

    @app.context_processor
    def grade_context():
        data={'student_grades':GRADES,'assigned_grade': current_user.grade if student() else None}
        if student(): data['categories']=[pair for pair in GRADES if pair[0]==current_user.grade]
        return data

    @app.before_request
    def check_content_access():
        if request.method=='POST' and session.get('is_curator') and request.endpoint in ('add_material','add_question'):
            if request.form.get('category') not in dict(GRADES) and request.form.get('category')!='math-literacy':abort(400)
            parent=request.form.get('parent_id')
            if parent:
                try: item=core.db.session.get(core.Material,int(parent))
                except ValueError:abort(400)
                if not item or item.category!=request.form.get('category'):abort(400)
        if not student():return
        if request.endpoint=='uploaded_file':
            filename=request.view_args['filename']
            if '\\' in filename or '..' in filename.split('/') or not core.Material.query.filter_by(file_path='/uploads/'+filename).first():abort(403)
        if request.endpoint in ('tests','submit_test'):
            category=request.values.get('category')
            if not current_user.grade or (category and category!=current_user.grade):abort(403,description='Тек өз сыныбыңыздың тесттері қолжетімді.')

    def add_student():
        if not session.get('is_curator'):return redirect('/curator-login')
        grade=request.form.get('grade','')
        name=request.form.get('name','').strip();login=request.form.get('username','').strip();password=request.form.get('password','')
        if grade not in dict(GRADES) or not 1<=len(name)<=100 or not 3<=len(login)<=120 or not 6<=len(password)<=255:
            flash('Аты-жөні, логин, құпиясөз және сыныпты дұрыс толтырыңыз.','error');return redirect('/curator#add-student')
        if core.User.query.filter_by(email=login).first():
            flash('Бұл логин бос емес.','error');return redirect('/curator#add-student')
        user=core.User(name=name,email=login,password=generate_password_hash(password),role='student');user.grade=grade
        core.db.session.add(user);core.db.session.flush()
        core.db.session.add(core.StudentStats(user_id=user.id,xp=0,level=1,streak=0));core.db.session.commit()
        flash('Оқушы сыныбына тіркелді.','success');return redirect('/curator#students')
    app.view_functions['add_student']=add_student
