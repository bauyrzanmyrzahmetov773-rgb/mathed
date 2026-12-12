"""Variable-length answer options, preserving legacy question IDs and results."""
import secrets
from flask import abort, flash, redirect, render_template, request, session

def init_question_choices(app,core):
    if app.extensions.get('question_choices'):return
    class QuestionChoices(core.db.Model):
        __tablename__='question_choices'
        question_id=core.db.Column(core.db.Integer,core.db.ForeignKey('question.id'),primary_key=True)
        options=core.db.Column(core.db.JSON,nullable=False)
    core.Question.choices_record=core.db.relationship(QuestionChoices,uselist=False,cascade='all, delete-orphan')
    def options(question):
        if question.choices_record:return list(question.choices_record.options)
        result=[question.option1,question.option2,question.option3,question.option4,question.option5]
        while len(result)>2 and not result[-1] and len(result) not in question.image_options:result.pop()
        return result
    core.Question.answer_options=property(options)
    with app.app_context():core.db.create_all()
    old_edit=app.view_functions['curator_management.edit']
    def editor(kind='questions',mid=None,quick=False):
        if kind!='questions':return old_edit(kind,mid)
        if not session.get('is_curator'):return redirect('/curator-login')
        item=core.db.session.get(core.Question,mid) if mid else None
        if mid and not item:abort(404)
        values={'category':item.category if item else request.args.get('category',''),
                'question_text':item.question_text if item else '',
                'options':item.answer_options if item else ['']*5,
                'correct_answer':str(item.correct_answer) if item else ''}
        error=None
        if request.method=='POST':
            token=request.form.get('csrf_token','')
            if not token or not secrets.compare_digest(token,session.get('workspace_csrf','')):abort(403)
            try:count=int(request.form.get('option_count','5'))
            except ValueError:count=0
            if not 2<=count<=8:abort(400,description='Жауап саны 2 мен 8 аралығында болуы керек.')
            if any(key.startswith('option') and key!='option_count' and (not key[6:].isdigit() or not 1<=int(key[6:])<=count) for key in request.form):
                abort(400,description='Жауап нұсқаларының саны сәйкес емес.')
            answers=[request.form.get('option'+str(i),'').strip() for i in range(1,count+1)]
            selected=request.form.getlist('correct_answer')
            values.update(category=request.form.get('category',''),question_text=request.form.get('question_text','').strip(),options=answers,correct_answer=selected[0] if len(selected)==1 else '')
            categories={f'{n}-класс' for n in range(5,12)}|{'math-literacy','magistratura'}
            origins=request.form.getlist('answer_origin')
            if not origins:origins=[str(i) for i in range(1,count+1)]
            if len(origins)!=count or any(not x.isdigit() or not 0<=int(x)<=8 for x in origins):abort(400)
            origins=list(map(int,origins))
            if len([x for x in origins if x])!=len(set(x for x in origins if x)):abort(400)
            values['origins']=origins
            old_images={im.position:(im.data,im.mime) for im in item.option_images} if item else {}
            images={i for i,origin in enumerate(origins,1) if origin in old_images}
            if values['category'] not in categories:error='Сыныпты таңдаңыз.'
            elif not 1<=len(values['question_text'])<=500:error='Сұрақ мәтіні 1–500 таңбадан тұруы керек.'
            elif any(len(answer)>200 or (not answer and i not in images) for i,answer in enumerate(answers,1)):
                error='Әр жауапты толтырыңыз (ең көбі 200 таңба).'
            elif len(selected)!=1 or selected[0] not in {str(i) for i in range(1,count+1)}:
                error='Бар нұсқалардың ішінен бір дұрыс жауапты белгілеңіз.'
            if not error:
                if not item:item=core.Question();core.db.session.add(item)
                item.category=values['category'];item.question_text=values['question_text'];item.correct_answer=int(selected[0])
                for i in range(1,6):setattr(item,'option'+str(i),answers[i-1] if i<=count else '')
                if item.choices_record:item.choices_record.options=answers
                else:item.choices_record=QuestionChoices(options=answers)
                image_model=core.Question.option_images.property.mapper.class_
                item.option_images=[]
                core.db.session.flush()
                item.option_images=[image_model(position=i,data=old_images[origin][0],mime=old_images[origin][1]) for i,origin in enumerate(origins,1) if origin in old_images]
                core.db.session.commit()
                flash('Тест сұрағы сақталды.','success')
                return redirect('/curator#question' if quick else '/curator/manage/questions')
        return render_template('question_choices_edit.html',item=item,values=values,error=error),400 if error else 200
    app.view_functions['curator_management.edit']=editor
    app.view_functions['add_question']=lambda:editor(quick=True)
    app.extensions['question_choices']=True
    @app.route('/curator/test-set',methods=['GET','POST'])
    def manage_test_set():
        if not session.get('is_curator'):abort(403)
        category=request.args.get('category','')
        variant=request.args.get('variant') or None
        questions,_,_=app.extensions['variant_questions'](category,variant)
        if not questions:abort(404)
        if request.method=='POST':
            token=request.form.get('csrf_token','')
            if not token or not secrets.compare_digest(token,session.get('workspace_csrf','')):abort(403)
            for question in questions:core.db.session.delete(question)
            core.db.session.commit()
            flash('Тест өшірілді.','success')
            return redirect('/tests?category='+category)
        return render_template('test_set_manage.html',questions=questions)

