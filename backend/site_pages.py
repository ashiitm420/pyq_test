"""Public policy, crawl and verification endpoints; no student sessions."""
import os,re
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element,SubElement,tostring
from flask import Blueprint,current_app,request,Response
from sqlalchemy import func
from sqlalchemy.orm import aliased
from .models import db,Paper,Question,AboutPage,Course,ExamType,Term
from .content_cache import cached
from .about_api import data
site=Blueprint('site',__name__)
def setting(key,default=''):
    return str(current_app.config.get(key,os.getenv(key,default))).strip()
def origin():
    value=setting('PUBLIC_SITE_URL','https://www.mauryahub.in').rstrip('/')
    parsed=urlsplit(value)
    if parsed.scheme not in ('http','https') or not parsed.netloc or parsed.query or parsed.fragment or parsed.path or parsed.username:
        raise ValueError('PUBLIC_SITE_URL must be an HTTP(S) origin without a path.')
    if value == 'https://mauryahub.in':
        return 'https://www.mauryahub.in'
    return value

def metadata(path=None):
    publisher=setting('ADSENSE_PUBLISHER_ID')
    publisher=publisher if re.fullmatch(r'pub-\d{16}',publisher) else ''
    return dict(canonical_url=origin()+(path or request.path),site_verification=setting('GOOGLE_SITE_VERIFICATION'),adsense_account='ca-'+publisher if publisher else '')

def public_custom_exam():
    return current_app.config['CUSTOM_EXAM_BETA_ENABLED'] and not is_admin_host(current_app, request)

def paper_summary(paper_id):
    def load():
        effective = aliased(Paper)
        public_questions = db.session.query(Question.id).filter(
            Question.paper_id == effective.id, Question.status == 'AVAILABLE'
        ).exists()
        row = (
            db.session.query(Paper.name, Course.name.label('course'), ExamType.name.label('exam'),
                             Term.name.label('term'), Paper.session, effective.id.label('effective_id'),
                             effective.status.label('effective_status'), public_questions.label('practice_available'))
            .select_from(Paper)
            .join(Course, Course.id == Paper.course_id)
            .join(ExamType, ExamType.id == Paper.exam_type_id)
            .join(Term, Term.id == Paper.term_id)
            .outerjoin(effective, effective.id == func.coalesce(Paper.canonical_paper_id, Paper.id))
            .filter(Paper.id == paper_id, Paper.status != 'ARCHIVED')
            .one_or_none()
        )
        if row is None:
            return {}
        summary = row._asdict()
        summary['study_id'] = row.effective_id if row.practice_available and row.effective_status != 'ARCHIVED' else None
        return summary

    return cached(f'public-paper-summary:{paper_id}', load)


@site.get('/robots.txt')
def robots():
    return Response('User-agent: *\nAllow: /\nDisallow: /api/\nAllow: /api/home$\nAllow: /api/session$\nAllow: /api/study-featured$\nSitemap: '+origin()+'/sitemap.xml\n',mimetype='text/plain',headers={'Cache-Control':'public, max-age=300'})
@site.get('/sitemap.xml')
def sitemap():
    ready=db.session.query(Question.paper_id).filter(Question.status=='AVAILABLE')
    rows=db.session.query(Paper.id,Paper.course_id).filter(Paper.status!='ARCHIVED',Paper.id.in_(ready)).all()
    paths=['/','/study/featured','/study','/about','/contact','/privacy','/content-policy']
    paths += [f'/study/courses/{i}' for i in sorted({r.course_id for r in rows})]
    paths += [f'/study/papers/{r.id}' for r in rows]
    root=Element('urlset',xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    for path in paths:SubElement(SubElement(root,'url'),'loc').text=origin()+path
    return Response(tostring(root,encoding='utf-8',xml_declaration=True),mimetype='application/xml',headers={'Cache-Control':'public, max-age=300'})
@site.get('/ads.txt')
def ads():
    publisher=setting('ADSENSE_PUBLISHER_ID')
    if not re.fullmatch(r'pub-\d{16}',publisher):
        return Response('# No advertising seller configured.\n',status=404,mimetype='text/plain')
    return Response(f'google.com, {publisher}, DIRECT, f08c47fec0942fa0\n',mimetype='text/plain',headers={'Cache-Control':'public, max-age=300'})
@site.get('/privacy')
@site.get('/content-policy')
def policy():
    from .study_pages import page
    section='privacy' if request.path=='/privacy' else 'content_policy'
    return page('Privacy Policy' if section=='privacy' else 'Content & corrections policy','How MauryaHub handles site data.' if section=='privacy' else 'Content ownership, educational use and corrections at MauryaHub.',section=section,about=data(db.session.get(AboutPage,1)))
