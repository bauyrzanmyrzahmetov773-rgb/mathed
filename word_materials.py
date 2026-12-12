"""Authenticated, read-only Word previews without exposing original documents."""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from urllib.parse import urlparse
import base64, secrets, warnings
import bleach
import mammoth
from lxml import etree
from PIL import Image, ImageOps
from flask import Blueprint, abort, render_template, request, session
from flask_login import current_user, login_required
from markupsafe import Markup, escape

M='http://schemas.openxmlformats.org/officeDocument/2006/math'
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'

def is_word(item):
    return Path(urlparse(item.file_path or '').path).suffix.lower() in {'.doc', '.docx'} or (item.file_type in {'word','document'} and Path(urlparse(item.file_path or '').path).suffix.lower() not in {'.ppt','.pptx','.pdf'})

def is_docx(item):
    return Path(urlparse(item.file_path or '').path).suffix.lower()=='.docx'

def math_html(node, unsupported):
    tag=etree.QName(node).localname
    def child(name):
        item=node.find('{'+M+'}'+name)
        return math_html(item,unsupported) if item is not None else '<mrow></mrow>'
    if tag.endswith('Pr'):return ''
    if tag=='t':return '<mtext>'+str(escape(node.text or ''))+'</mtext>'
    if tag=='f':return '<mfrac>'+child('num')+child('den')+'</mfrac>'
    if tag=='sSup':return '<msup>'+child('e')+child('sup')+'</msup>'
    if tag=='sSub':return '<msub>'+child('e')+child('sub')+'</msub>'
    if tag=='sSubSup':return '<msubsup>'+child('e')+child('sub')+child('sup')+'</msubsup>'
    if tag=='rad':
        degree=node.find('{'+M+'}deg')
        return '<mroot>'+child('e')+child('deg')+'</mroot>' if degree is not None and ''.join(degree.itertext()).strip() else '<msqrt>'+child('e')+'</msqrt>'
    if tag=='d':
        prop=node.find('{'+M+'}dPr')
        def delim(key,default):
            el=prop.find('{'+M+'}'+key) if prop is not None else None
            return str(escape(el.get('{'+M+'}val',default) if el is not None else default))
        return '<mrow><mo>'+delim('begChr','(')+'</mo>'+child('e')+'<mo>'+delim('endChr',')')+'</mo></mrow>'
    if tag=='m':return '<mtable>'+''.join(math_html(c,unsupported) for c in node if etree.QName(c).localname=='mr')+'</mtable>'
    if tag=='mr':return '<mtr>'+''.join('<mtd>'+math_html(c,unsupported)+'</mtd>' for c in node if etree.QName(c).localname=='e')+'</mtr>'
    if tag not in {'oMath','oMathPara','r','e','num','den','sup','sub','deg','func','fName'}:
        unsupported.add(tag)
    return '<mrow>'+''.join(math_html(c,unsupported) for c in node)+'</mrow>'

def prepare_docx(raw):
    formulas={};unsupported=set();output=BytesIO()
    with ZipFile(BytesIO(raw)) as archive:
        entries=archive.infolist()
        if len(entries)>10000 or sum(e.file_size for e in entries)>100*1024*1024:
            raise ValueError('Құжаттың көлемі тым үлкен. Оны бірнеше материалға бөліңіз.')
        if 'word/document.xml' not in archive.namelist():raise ValueError('Word құжатының құрылымы жарамсыз.')
        with ZipFile(output,'w',ZIP_DEFLATED) as target:
            for entry in entries:
                value=archive.read(entry)
                if entry.filename.startswith('word/') and entry.filename.endswith('.xml'):
                    tree=etree.fromstring(value,etree.XMLParser(resolve_entities=False,no_network=True))
                    if tree.getroottree().docinfo.doctype:raise ValueError('Құжаттың XML құрылымы қолдау таппайды.')
                    for equation in tree.xpath('//m:oMath',namespaces={'m':M}):
                        token='MATHEDFORMULA'+secrets.token_hex(16)
                        formulas[token]='<math xmlns="http://www.w3.org/1998/Math/MathML">'+math_html(equation,unsupported)+'</math>'
                        run=etree.Element('{'+W+'}r');etree.SubElement(run,'{'+W+'}t').text=token
                        parent=equation.getparent()
                        if parent.tag=='{'+M+'}oMathPara':
                            # Replace the wrapper with regular Word runs so the converter retains equations.
                            parent.replace(equation,run)
                        else:parent.replace(equation,run)
                    for wrapper in tree.xpath('//m:oMathPara',namespaces={'m':M}):
                        parent=wrapper.getparent();position=parent.index(wrapper)
                        for run in list(wrapper):
                            if run.tag=='{'+W+'}r':parent.insert(position,run);position+=1
                        parent.remove(wrapper)
                    value=etree.tostring(tree,xml_declaration=True,encoding='UTF-8')
                target.writestr(entry,value)
    output.seek(0)
    return output,formulas,unsupported

def convert_document(path):
    if path.stat().st_size>25*1024*1024:raise ValueError('Құжат 25 МБ-тан үлкен. Кішірейтілген нұсқасын жүктеңіз.')
    raw=path.read_bytes()
    if path.suffix.lower()!='.docx':
        raise ValueError('Бұл файлды сайт ішінде оқу үшін куратор оны Word бағдарламасында .docx түрінде сақтап, материалдың файлын ауыстыруы керек.')
    prepared,formulas,unsupported=prepare_docx(raw)
    image_warning=[]
    def image_converter(image):
        try:
            with image.open() as stream:
                with warnings.catch_warnings():
                    warnings.simplefilter('error',Image.DecompressionBombWarning)
                    with Image.open(stream) as pic:
                        if pic.width*pic.height>20_000_000:raise ValueError()
                        pic=ImageOps.exif_transpose(pic).convert('RGB');pic.thumbnail((1800,1800))
                        buffer=BytesIO();pic.save(buffer,format='PNG')
            return {'src':'data:image/png;base64,'+base64.b64encode(buffer.getvalue()).decode('ascii')}
        except Exception:
            image_warning.append(True)
            return {'alt':'Бұл сурет көрсетілмеді. Кураторға хабарласыңыз.'}
    result=mammoth.convert_to_html(prepared,convert_image=mammoth.images.img_element(image_converter),external_file_access=False,include_embedded_style_map=False)
    tags={'p','h1','h2','h3','h4','h5','h6','strong','em','u','s','sup','sub','ul','ol','li','table','thead','tbody','tr','td','th','br','img','blockquote','hr'}
    def attributes(tag,name,value):
        if tag=='img':return (name=='src' and value.startswith('data:image/png;base64,')) or name=='alt'
        return tag in {'td','th'} and name in {'colspan','rowspan'} and value.isdigit()
    html=bleach.clean(result.value,tags=tags,attributes=attributes,protocols={'data'},strip=True)
    for token,formula in formulas.items():html=html.replace(token,formula)
    notices=[]
    if unsupported:notices.append('Кейбір күрделі формулалардың пішімі толық сақталмауы мүмкін. Күмән болса, куратордан PDF нұсқасын сұраңыз.')
    if image_warning:notices.append('Құжаттағы кейбір суреттер көрсетілмеді. Кураторға хабарласыңыз.')
    return html,notices

def init_word_materials(app,core):
    if 'word_materials' in app.blueprints:return
    bp=Blueprint('word_materials',__name__)
    root=Path(app.config['UPLOAD_FOLDER']).resolve()
    @app.context_processor
    def context():return {'is_word_material':is_word}
    @app.before_request
    def block_original():
        if request.endpoint!='uploaded_file':return
        if session.get('is_curator') or (current_user.is_authenticated and current_user.role in {'curator','admin'}):return
        filename=request.view_args.get('filename','')
        item=core.Material.query.filter_by(file_path='/uploads/'+filename).first()
        if Path(filename).suffix.lower() in {'.doc','.docx'} or (item and is_word(item)):
            abort(403,description='Бұл құжат тек сайт ішінде оқылады.')
    @bp.get('/materials/<int:material_id>/word-view')
    @login_required
    def viewer(material_id):
        item=core.Material.query.filter_by(id=material_id).first_or_404()
        if not is_word(item):abort(404)
        access=app.extensions.get('student_grade_access');grade=access() if access else None
        if grade is not None and item.category!=grade:abort(404)
        html='';notices=[];error=''
        try:
            value=item.file_path or ''
            if not value.startswith('/uploads/'):raise ValueError('Құжатты сыртқы сілтемемен емес, Word файлы ретінде сайтқа жүктеңіз.')
            path=(root/value[len('/uploads/'):]).resolve()
            if not path.is_relative_to(root) or not path.is_file():raise ValueError('Құжат табылмады. Кураторға хабарласыңыз.')
            html,notices=convert_document(path)
        except ValueError as exc:error=str(exc)
        except Exception:
            app.logger.exception('Word preview failed for material %s',material_id)
            error='Құжат ашылмады. Куратор файлды .docx немесе PDF пішімінде қайта жүктесін.'
        response=app.make_response(render_template('word_document.html',document_html=Markup(html),notices=notices,error=error,title=item.title))
        response.headers['Cache-Control']='private, no-store'
        response.headers['Content-Security-Policy']="default-src 'none'; img-src data:; style-src 'unsafe-inline'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
        response.headers['X-Content-Type-Options']='nosniff'
        return response
    app.register_blueprint(bp)
