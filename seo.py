import os
from flask import Response,request
from xml.sax.saxutils import escape

def init_seo(app):
    def origin():return (os.environ.get('PUBLIC_URL') or os.environ.get('RENDER_EXTERNAL_URL') or request.url_root).rstrip('/')
    @app.context_processor
    def seo_context():return {'public_site_url':origin()}
    @app.get('/healthz')
    def health():return {'status':'ok'}
    @app.get('/robots.txt')
    def robots():return Response('User-agent: *\nAllow: /$\nAllow: /static/\nDisallow: /curator\nDisallow: /admin\nDisallow: /uploads/\nDisallow: /api/\nDisallow: /question-image/\nSitemap: '+origin()+'/sitemap.xml\n',mimetype='text/plain')
    @app.get('/sitemap.xml')
    def sitemap():return Response('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>'+escape(origin()+'/')+'</loc></url></urlset>',mimetype='application/xml')
    @app.after_request
    def noindex_private(response):
        if request.path not in ('/','/robots.txt','/sitemap.xml') and not request.path.startswith('/static/'):response.headers['X-Robots-Tag']='noindex, nofollow'
        return response
