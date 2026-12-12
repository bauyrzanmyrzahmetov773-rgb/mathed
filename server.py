"""Public MathEd process; local development settings stay untouched."""
from pathlib import Path
import os,secrets,time
from collections import defaultdict,deque
HERE=Path(__file__).resolve().parent
import run_with_chat as site
from flask import request,session,render_template,redirect,flash,abort
from flask_login import logout_user
from werkzeug.security import generate_password_hash,check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
app=site.app
config={'secret':os.environ['SECRET_KEY'],'curator_login':os.environ['CURATOR_LOGIN'],'curator_hash':generate_password_hash(os.environ['CURATOR_PASSWORD'])}
app.config.update(SECRET_KEY=config['secret'],SESSION_COOKIE_NAME='mathed_public',SESSION_COOKIE_SECURE=True,SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Lax',MAX_CONTENT_LENGTH=300*1024*1024)
app.wsgi_app=ProxyFix(app.wsgi_app,x_proto=1)
attempts=defaultdict(deque)
@app.before_request
def public_guard():
    if request.method=='POST':
        from urllib.parse import urlsplit
        origin=request.headers.get('Origin')
        if origin and origin not in {'https://' + request.host, 'https://mathed-kz.vercel.app'}:abort(403)
    if request.endpoint in ('login','curator_login') and request.method=='POST':
        ip=request.headers.get('CF-Connecting-IP',request.remote_addr)
        now=time.monotonic();q=attempts[ip]
        while q and q[0]<now-600:q.popleft()
        if len(q)>=15:abort(429)
        q.append(now)
        if request.endpoint=='login':
            user=site.core.User.query.filter_by(email=request.form.get('username','').strip()).first()
            if user and user.role!='student':
                flash('Куратор өз кіру бетін пайдалансын.','error');return redirect('/curator-login')
@app.after_request
def public_headers(response):
    if response.status_code in (301,302,303,307,308) and response.headers.get('Location','').startswith('/'):
        response.headers['Location']='https://mathed-kz.vercel.app'+response.headers['Location']
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='same-origin'
    response.headers['X-Frame-Options']='SAMEORIGIN'
    response.headers['CDN-Cache-Control']='no-store'
    response.headers['Vercel-CDN-Cache-Control']='no-store'
    response.headers['Cache-Control']='private, no-store'
    if request.path.startswith('/uploads/'):
        response.headers['Content-Security-Policy']='sandbox'
        if response.mimetype not in ('application/pdf','video/mp4','video/webm','video/quicktime'):
            response.headers['Content-Disposition']='attachment'
    return response

def public_curator_login():
    if request.method=='POST':
        if secrets.compare_digest(request.form.get('username',''),config['curator_login']) and check_password_hash(config['curator_hash'],request.form.get('password','')):
            logout_user();session.clear();session['is_curator']=True
            return redirect('/curator')
        flash('Логин немесе құпиясөз қате.','error')
    return render_template('curator_login.html')
app.view_functions['curator_login']=public_curator_login
from seo import init_seo
init_seo(app)

if __name__=='__main__':
    from waitress import serve
    serve(app,host='0.0.0.0',port=int(os.environ.get('PORT','10000')),threads=8)
