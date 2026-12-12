from request_security import require_csrf as verify_csrf
"""Curator management access and validated CRUD for existing models."""
from functools import wraps
from datetime import date
from pathlib import Path
import secrets
import sqlite3
from flask import Blueprint, abort, flash, redirect, render_template, request, session
from flask_login import current_user, login_user, logout_user
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

def init_curator_management(app, core):
    bp=Blueprint('curator_management',__name__)
    kinds={
        'students':(core.User,'Оқушылар',[('grade','Сынып','grade',50),('name','Аты-жөні','text',100),('email','Логин','text',120),('password','Жаңа құпиясөз','password',255)]),
        'questions':(core.Question,'Тест сұрақтары',[('category','Сынып','category',50),('question_text','Сұрақ','textarea',500),('option1','A — 1-нұсқа','text',200),('option2','B — 2-нұсқа','text',200),('option3','C — 3-нұсқа','text',200),('option4','D — 4-нұсқа','text',200),('option5','E — 5-нұсқа','text',200),('correct_answer','Дұрыс жауап','number',5)]),
        'notifications':(core.Notification,'Хабарландырулар',[('title','Тақырып','text',200),('message','Мәтін','textarea',500)]),
        'courses':(core.CourseModule,'Курстар',[('title','Курс атауы','text',200),('description','Сипаттама','textarea',500),('category','Сынып','category',50),('order_number','Реттік нөмір','number',10000)]),
        'lessons':(core.CourseLesson,'Курс сабақтары',[('title','Сабақ атауы','text',200),('module_id','Курс','module',0),('material_id','Материал','material',0),('order_number','Реттік нөмір','number',10000)])}
    categories={f'{n}-класс' for n in range(5,12)}|{'math-literacy'} | {'magistratura'}

    def require_curator(view):
        @wraps(view)
        def wrapped(*args,**kwargs):
            if not session.get('is_curator'):return redirect('/curator-login')
            return view(*args,**kwargs)
        return wrapped

    def csrf():
        verify_csrf(allow_header=False)

    @app.before_request
    def curator_identity():
        if session.get('is_curator'):
            # Separate curator account: never borrow an actual student's identity.
            email='__mathed_curator_workspace__'
            if not current_user.is_authenticated or current_user.email!=email:
                user=core.User.query.filter_by(email=email).first()
                if user and user.role!='curator':abort(403)
                if not user:
                    user=core.User(name='Куратор',email=email,password=generate_password_hash(secrets.token_urlsafe(48)),role='curator')
                    core.db.session.add(user);core.db.session.commit()
                login_user(user)
        if request.endpoint in ('add_student','delete_student','add_material','add_question','add_notification') and request.method=='POST':
            if not session.get('is_curator'):return redirect('/curator-login')
            csrf()

    def signout():
        session.pop('is_curator',None)
        logout_user()
        return redirect('/curator-login')
    app.view_functions['curator_logout']=signout
    old_logout=app.view_functions['logout']
    def logout():
        session.pop('is_curator',None)
        return old_logout()
    app.view_functions['logout']=logout

    old_admin=app.view_functions['admin']
    def admin():
        if session.get('is_curator'):
            return render_template('curator_statistics.html',students_count=core.User.query.filter_by(role='student').count(),curators_count=core.User.query.filter_by(role='curator').count(),materials_count=core.Material.query.count(),questions_count=core.Question.query.count())
        return old_admin()
    app.view_functions['admin']=admin

    def config(kind):
        if kind not in kinds:abort(404)
        return kinds[kind]
    def get_item(kind,mid):
        model,_,_=config(kind)
        item=core.db.session.get(model,mid)
        if not item or (kind=='students' and item.role!='student'):abort(404)
        return item

    @bp.route('/curator/manage/<kind>')
    @require_curator
    def listing(kind):
        model,title,fields=config(kind)
        query=model.query
        if kind=='students':query=query.filter_by(role='student')
        records=query.order_by(model.id.desc()).all()
        return render_template('manage_list.html',kind=kind,title=title,records=records)

    @bp.route('/curator/manage/<kind>/new',methods=['GET','POST'])
    @bp.route('/curator/manage/<kind>/<int:mid>/edit',methods=['GET','POST'])
    @require_curator
    def edit(kind,mid=None):
        model,title,fields=config(kind)
        item=get_item(kind,mid) if mid else None
        values={name:('' if fieldtype=='password' else getattr(item,name,'') if item else '') for name,_,fieldtype,_ in fields}
        error=None
        if request.method=='POST':
            csrf();clean={}
            for name,label,fieldtype,limit in fields:
                value=request.form.get(name,'')
                if fieldtype!='password':value=value.strip()
                values[name]='' if fieldtype=='password' else value
                if fieldtype=='password':
                    if item and not value:continue
                    if not 6<=len(value)<=255:error='Құпиясөз 6–255 таңбадан тұруы керек.';break
                    clean[name]=generate_password_hash(value)
                elif fieldtype in ('number','module','material'):
                    try:number=int(value)
                    except (ValueError,TypeError):error=f'{label}: сан таңдаңыз.';break
                    if number<1 or (limit and number>limit):error=f'{label}: мәні дұрыс емес.';break
                    if fieldtype in ('module','material') and not core.db.session.get(core.CourseModule if fieldtype=='module' else core.Material,number):error=f'{label} табылмады.';break
                    clean[name]=number
                else:
                    if (not value and name!='description' and not (name=='option5' and item and not item.option5)) or len(value)>limit:error=f'{label}: өрісті толтырыңыз (ең көбі {limit} таңба).';break
                    if fieldtype=='grade' and value not in categories:error='Оқушының сыныбын таңдаңыз.';break
                    if fieldtype=='category' and value not in categories:error='Сыныпты таңдаңыз.';break
                    if name=='email' and len(value)<3:error='Логин кемінде 3 таңба болуы керек.';break
                    clean[name]=value
            if not error and kind=='lessons':
                module=core.db.session.get(core.CourseModule,clean['module_id'])
                material=core.db.session.get(core.Material,clean['material_id'])
                if module.category!=material.category:error='Курс пен материал бір сыныпқа тиесілі болуы керек.'
            if not error and kind=='students':
                other=core.User.query.filter_by(email=clean['email']).first()
                if other and (not item or other.id!=item.id):error='Бұл логин бос емес.'
            if not error:
                if not item:
                    item=model()
                    if kind=='students':item.role='student'
                    core.db.session.add(item)
                for name,value in clean.items():setattr(item,name,value)
                if kind=='notifications':item.date=date.today().isoformat()
                try:
                    core.db.session.flush()
                    if kind=='students' and not mid:core.db.session.add(core.StudentStats(user_id=item.id,xp=0,level=1,streak=0))
                    core.db.session.commit()
                except IntegrityError:
                    core.db.session.rollback();error='Сақталмады. Логин немесе байланыстырылған деректерді тексеріңіз.'
                if not error:
                    flash('Өзгерістер сақталды.','success')
                    return redirect('/curator/manage/'+kind)
        return render_template('manage_edit.html',kind=kind,title=title,item=item,fields=fields,values=values,error=error,modules=core.CourseModule.query.order_by(core.CourseModule.order_number).all(),materials=core.Material.query.order_by(core.Material.id.desc()).all()),400 if error else 200

    def clear_student_memory(mid):
        for filename,statements in [('learning_workspace.sqlite3',[('DELETE FROM lessons WHERE user=?',(mid,)),('DELETE FROM tasks WHERE user=?',(mid,)),('DELETE FROM attempts WHERE user=?',(mid,))]),('website_chat.sqlite3',[('DELETE FROM history WHERE chat=?',('website:'+str(mid),)),('DELETE FROM state WHERE key=?',('last:website:'+str(mid),))])]:
            path=Path(app.instance_path)/filename
            if path.exists():
                with sqlite3.connect(path) as con:
                    for sql,args in statements:con.execute(sql,args)

    @bp.route('/curator/manage/<kind>/<int:mid>/delete',methods=['POST'])
    @require_curator
    def delete(kind,mid):
        csrf();item=get_item(kind,mid)
        if kind=='students':
            clear_student_memory(mid)
            for cls in (core.StudentStats,core.Badge,core.XPTransaction,core.TestResult):cls.query.filter_by(user_id=mid).delete()
        if kind=='courses':core.CourseLesson.query.filter_by(module_id=mid).delete()
        core.db.session.delete(item);core.db.session.commit()
        flash('Жазба өшірілді.','success')
        return redirect('/curator/manage/'+kind)

    @bp.route('/curator/material/<int:mid>/delete',methods=['POST'])
    @require_curator
    def delete_material(mid):
        csrf();item=core.db.session.get(core.Material,mid)
        if not item:abort(404)
        core.Material.query.filter_by(parent_id=mid).update({'parent_id':None})
        core.CourseLesson.query.filter_by(material_id=mid).update({'material_id':None})
        core.db.session.delete(item);core.db.session.commit()
        path=Path(app.instance_path)/'learning_workspace.sqlite3'
        if path.exists():
            with sqlite3.connect(path) as con:con.execute('DELETE FROM lessons WHERE material=?',(mid,))
        flash('Материал тізімнен өшірілді.','success')
        return redirect('/curator#materials')

    # Old destructive URLs no longer act on GET or bypass the validated routes.
    app.view_functions['delete_material']=require_curator(lambda id:redirect('/curator/material/'+str(id)))
    app.view_functions['delete_student']=require_curator(lambda id:delete('students',id))
    app.register_blueprint(bp)
