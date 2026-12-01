import secrets,re,hashlib
from types import SimpleNamespace
from functools import wraps
from flask import Blueprint,jsonify,request,session,g,abort,current_app
from werkzeug.security import generate_password_hash,check_password_hash
from sqlalchemy import or_,and_,func,case,select
from sqlalchemy.orm import joinedload
from .models import *
from . import limiter
from .client_ip import ip_key
api=Blueprint('api',__name__,url_prefix='/api')

def integer_argument(name):
    raw=request.args.get(name)
    try:value=int(raw)
    except (TypeError,ValueError):abort(400,description=name+' must be an integer')
    if not 0<=value<=2147483647:abort(400,description=name+' is out of range')
    return value

def require_user(admin=False):
    def deco(fn):
        @wraps(fn)
        def inner(*a,**kw):
            g.user=db.session.get(User,session.get('uid')) if session.get('uid') else None
            if not g.user or not g.user.active:abort(401,description='Please sign in.')
            if admin and g.user.role!='ADMIN':abort(403,description='Administrator access required.')
            return fn(*a,**kw)
        return inner
    return deco

def require_visitor(fn):
    """Signed session cookie identifies a browser; no student account is created."""
    @wraps(fn)
    def inner(*args,**kwargs):
        session.setdefault('visitor',secrets.token_urlsafe(32))
        session.permanent=True
        g.guest_hash=hashlib.sha256(session['visitor'].encode()).hexdigest()
        admin=db.session.get(User,session.get('uid')) if session.get('uid') else None
        g.user=admin if admin and admin.active and admin.role=='ADMIN' else SimpleNamespace(id=None,role='GUEST',name='Guest',active=True)
        return fn(*args,**kwargs)
    return inner

def body():
    value=request.get_json(silent=True)
    if not isinstance(value,dict):abort(400,description='Expected a JSON object')
    return value

def user_json(u):return {'id':u.id,'name':u.name,'email':u.email,'role':u.role}
def page_args():
    try:return max(1,int(request.args.get('page',1))),min(100,max(1,int(request.args.get('limit',24))))
    except ValueError:abort(400,description='Invalid pagination')
def paginate(query,mapper):
    page,size=page_args();total=query.count()
    return {'items':[mapper(x) for x in query.limit(size).offset((page-1)*size).all()],'total':total,'page':page,'limit':size}

def _paper_content_rows(papers):
    """Batch cached catalog counts and current published solution coverage."""
    if not papers:return []
    effective_ids={p.canonical_paper_id or p.id for p in papers}
    effective={p.id:p for p in papers}
    missing=effective_ids-set(effective)
    if missing:effective.update({p.id:p for p in Paper.query.filter(Paper.id.in_(missing))})
    totals={r[0]:r[1:] for r in db.session.query(Question.paper_id,func.count(Question.id),func.count(Question.marks),func.sum(Question.marks),func.sum(case((Question.answer_status=='ANSWER_AVAILABLE',0),else_=1))).filter(Question.paper_id.in_(effective_ids),Question.status=='AVAILABLE').group_by(Question.paper_id)}
    downloads={r[0] for r in db.session.query(IngestionFile.paper_id).filter(IngestionFile.paper_id.in_(effective_ids),IngestionFile.path.isnot(None)).distinct()}
    from .study_pages import solution_coverage
    coverage=solution_coverage(list(effective_ids),totals=totals)
    out=[]
    for p in papers:
        e=effective[p.canonical_paper_id or p.id];count,marked,total,unknown=totals.get(e.id,(0,0,None,0))
        out.append({'progress':None,'id':p.id,'name':p.name,'course_id':p.course_id,'course':p.course.name,'code':p.course.code,'exam':p.exam_type.name,'exam_type_id':p.exam_type_id,'term':p.term.name,'term_id':p.term_id,'year':p.term.year,'session':p.session,'source_url':p.source_url,'status':p.status,'warnings':p.warnings,'question_count':count,'solution_coverage':coverage.get(e.id,{'total':count,'published':0}),'practice_available':count>0,'duration_seconds':e.duration_seconds,'source_metadata':e.source_metadata,'canonical_paper_id':p.canonical_paper_id,'total_marks':total if count and marked==count else None,'unknown_keys':unknown,'download_url':'/api/papers/'+str(p.id)+'/source' if e.id in downloads else None})
    return out

def paper_rows(papers):
    if not papers:return []
    import hashlib
    from .content_cache import cached
    ids=[p.id for p in papers]
    key='paper-metadata:'+hashlib.sha256(','.join(map(str,ids)).encode()).hexdigest()
    rows=cached(key,lambda:_paper_content_rows(papers))
    return [{**row,'progress':None} for row in rows]

PAPER_LOAD=(joinedload(Paper.course),joinedload(Paper.term),joinedload(Paper.exam_type))
def visible_papers(query=None):
    q=query if query is not None else Paper.query
    return q.filter(Paper.status!='ARCHIVED')
def paper_json(p):return paper_rows([p])[0]

def course_rows(courses):
    if not courses:return []
    ids=[c.id for c in courses];groups={id:{} for id in ids};years={id:[] for id in ids}
    for cid,name,year,count in db.session.query(Paper.course_id,ExamType.name,Term.year,func.count(Paper.id)).join(ExamType,Paper.exam_type_id==ExamType.id).join(Term,Paper.term_id==Term.id).filter(Paper.course_id.in_(ids),Paper.status!='ARCHIVED').group_by(Paper.course_id,ExamType.name,Term.year).order_by(Term.year.desc()):
        groups[cid][name]=groups[cid].get(name,0)+count
        if year not in years[cid]:years[cid].append(year)
    counts=dict(db.session.query(Paper.course_id,func.count(Question.id)).join(Question,Question.paper_id==Paper.id).filter(Paper.course_id.in_(ids),Paper.status!='ARCHIVED',Question.status=='AVAILABLE').group_by(Paper.course_id).all())
    return [{'id':c.id,'name':c.name,'code':c.code,'level':c.level,'course_type':c.course_type,'exams':groups[c.id],'years':years[c.id],'paper_count':sum(groups[c.id].values()),'question_count':counts.get(c.id,0)} for c in courses]

def course_json(c):return course_rows([c])[0]
def paginate_rows(query,mapper):
    page,size=page_args();total=query.count()
    return {'items':mapper(query.limit(size).offset((page-1)*size).all()),'total':total,'page':page,'limit':size}

@api.get('/session')
def current_session():
    session.setdefault('csrf',secrets.token_urlsafe(32))
    session.setdefault('visitor',secrets.token_urlsafe(32));session.permanent=True
    u=db.session.get(User,session.get('uid')) if session.get('uid') else None
    return jsonify(csrf=session['csrf'],user=user_json(u) if u and u.active and u.role=='ADMIN' else None,
                   custom_exam_beta=current_app.config['CUSTOM_EXAM_BETA_ENABLED'])

@api.post('/auth/register')
@limiter.limit('10 per hour')
def register():
    abort(410,description='Student accounts are no longer required. Open a paper to start practising.')

@api.post('/auth/login')
@limiter.limit('10 per minute', key_func=ip_key)
@limiter.limit('50 per hour', key_func=ip_key)
def login():
    b=body();u=User.query.filter_by(email=str(b.get('email','')).lower().strip()).first();password=b.get('password','')
    if not isinstance(password,str) or len(password)>128 or not u or not u.active or u.role!='ADMIN' or not check_password_hash(u.password_hash,password):abort(401,description='Invalid email or password.')
    visitor=session.get('visitor') or secrets.token_urlsafe(32)
    session.clear();session.update(uid=u.id,visitor=visitor,csrf=secrets.token_urlsafe(32));session.permanent=True
    return jsonify(user=user_json(u),csrf=session['csrf'])

@api.post('/auth/logout')
def logout():
    visitor=session.get('visitor') or secrets.token_urlsafe(32)
    session.clear();session.update(visitor=visitor,csrf=secrets.token_urlsafe(32));session.permanent=True
    return jsonify(csrf=session['csrf'])

@api.get('/stats')
def stats():
    from .content_cache import cached
    def load():
        ready=db.session.query(Question.paper_id).filter(Question.status=='AVAILABLE').distinct().subquery()
        visible_effective=db.session.query(func.coalesce(Paper.canonical_paper_id,Paper.id).label('paper_id')).filter(Paper.status!='ARCHIVED').distinct().subquery()
        available=(db.session.query(ExamType.name,func.count(Paper.id))
            .join(Paper,Paper.exam_type_id==ExamType.id)
            .filter(Paper.status!='ARCHIVED',or_(Paper.id.in_(ready),Paper.canonical_paper_id.in_(ready)))
            .group_by(ExamType.name).all())
        counts=db.session.execute(select(
            select(func.count(Course.id)).scalar_subquery(),
            select(func.count(Paper.id)).where(Paper.status!='ARCHIVED').scalar_subquery(),
            select(func.count(Question.id)).where(Question.status=='AVAILABLE',Question.paper_id.in_(select(visible_effective.c.paper_id))).scalar_subquery()
        )).one()
        return dict(courses=counts[0],papers=counts[1],questions=counts[2],exam_papers={name:count for name,count in available})
    return jsonify(cached('public-stats',load))

def _all_courses():
    from .content_cache import cached
    return cached('all-courses',lambda:course_rows(Course.query.order_by(Course.name).all()))

def _all_visible_papers():
    from .content_cache import cached
    def load():
        rows=visible_papers(Paper.query).join(Course).join(Term).join(ExamType).options(*PAPER_LOAD).order_by(Term.year.desc(),Term.month.desc(),Paper.id).all()
        return _paper_content_rows(rows)
    return cached('all-visible-papers',load)

@api.get('/courses')
def courses():
    page,size=page_args()
    rows=list(_all_courses())
    term=request.args.get('q','').strip().lower()[:150]
    if term:
        rows=[c for c in rows if term in (c.get('name') or '').lower() or term in (c.get('code') or '').lower()]
    if request.args.get('level'):
        lvl=request.args['level']
        rows=[c for c in rows if c.get('level')==lvl]
    if request.args.get('sort')=='papers':
        rows.sort(key=lambda c:(-int(c.get('paper_count') or 0),c.get('name') or ''))
    total=len(rows)
    return jsonify({'items':rows[(page-1)*size:page*size],'total':total,'page':page,'limit':size})

@api.get('/courses/<int:id>')
def course(id):
    for c in _all_courses():
        if c['id']==id:return jsonify(c)
    abort(404)

@api.get('/courses/<int:id>/exams')
def course_exams(id):
    for c in _all_courses():
        if c['id']==id:return jsonify(c['exams'])
    abort(404)

def cached_public_response(name, loader):
    from .content_cache import cached
    import json
    # Include all query arguments: filters and pagination must never collide.
    key=name+':'+hashlib.sha256(json.dumps(sorted(request.args.items(multi=True))).encode()).hexdigest()
    return jsonify(cached(key,loader))

@api.get('/papers')
def papers():
    return jsonify(_paper_list())

def _paper_list():
    page,size=page_args()
    filters={}
    for key in ('course_id','exam_type_id','year','term_id'):
        if request.args.get(key):filters[key]=integer_argument(key)
    exam_name=request.args.get('exam')
    only_available=request.args.get('available')=='true'
    words=request.args.get('q','')[:150].lower().split() if request.args.get('q') else []
    rows=_all_visible_papers()
    matched=[]
    for r in rows:
        if 'course_id' in filters and r['course_id']!=filters['course_id']:continue
        if 'exam_type_id' in filters and r['exam_type_id']!=filters['exam_type_id']:continue
        if 'year' in filters and r['year']!=filters['year']:continue
        if 'term_id' in filters and r['term_id']!=filters['term_id']:continue
        if exam_name and r['exam']!=exam_name:continue
        if only_available and not r['practice_available']:continue
        if words:
            haystack=' '.join((r.get('name') or '',r.get('course') or '',r.get('term') or '',r.get('exam') or '')).lower()
            if any(w not in haystack for w in words):continue
        matched.append({**r,'progress':None})
    total=len(matched)
    return {'items':matched[(page-1)*size:page*size],'total':total,'page':page,'limit':size}

@api.get('/papers/<int:id>')
def paper(id):
    for r in _all_visible_papers():
        if r['id']==id:return jsonify({**r,'progress':None})
    abort(404)

@api.get('/metadata')
def metadata():
    return cached_public_response('metadata', _metadata)

def _metadata():return dict(terms=[{'id':x.id,'name':x.name,'year':x.year} for x in Term.query.order_by(Term.year.desc(),Term.month.desc())],exams=[{'id':x.id,'name':x.name} for x in ExamType.query.all()],levels=[r[0] for r in db.session.query(Course.level).distinct()])

@api.get('/search')
def search():
    text=request.args.get('q','').strip()[:150]
    if len(text)<2:return jsonify(courses=[],papers=[],questions=[])
    like='%'+text+'%'
    visible_effective=db.session.query(func.coalesce(Paper.canonical_paper_id,Paper.id).label('paper_id')).filter(Paper.status!='ARCHIVED').distinct().subquery()
    return jsonify(courses=[{'id':c.id,'name':c.name} for c in Course.query.filter(or_(Course.name.ilike(like),Course.code.ilike(like))).limit(20)],papers=paper_rows(visible_papers(Paper.query).options(*PAPER_LOAD).filter(Paper.name.ilike(like)).limit(20).all()),questions=[{'id':q.id,'text':q.text[:300],'paper_id':q.paper_id,'topic':q.topic} for q in db.session.query(Question.id,func.substr(Question.text,1,300).label('text'),Question.paper_id,Question.topic).filter(Question.status=='AVAILABLE',Question.paper_id.in_(visible_effective),Question.text.ilike(like)).limit(20)])

@api.get('/demo-papers')
def demo_papers():
    import json
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/'demo-papers.json'
    ids=json.loads(path.read_text()).get('paper_ids',[]) if path.exists() else []
    records={p.id:p for p in visible_papers(Paper.query).options(*PAPER_LOAD).filter(Paper.id.in_(ids))}
    featured=[records[id] for id in ids if id in records]
    ready=db.session.query(Question.paper_id).filter(Question.status=='AVAILABLE')
    recent=visible_papers(Paper.query).join(Course).join(Term).join(ExamType).filter(or_(Paper.id.in_(ready),Paper.canonical_paper_id.in_(ready))).options(*PAPER_LOAD).order_by(Paper.id.desc()).limit(6).all()
    seen={paper.id for paper in featured}
    featured.extend(paper for paper in recent if paper.id not in seen)
    return jsonify(items=paper_rows(featured))

@api.get('/recent-papers')
def recent_papers():
    ready=db.session.query(Question.paper_id).filter(Question.status=='AVAILABLE')
    q=visible_papers(Paper.query).join(Course).join(Term).join(ExamType).filter(or_(Paper.id.in_(ready),Paper.canonical_paper_id.in_(ready)))
    return jsonify(items=paper_rows(q.options(*PAPER_LOAD).order_by(Paper.id.desc()).limit(6).all()))

@api.get('/catalog')
def catalog_options():
    # Complete lightweight dropdown catalog, with no pagination truncation.
    from .content_cache import cached
    return jsonify(cached('catalog',lambda:dict(courses=_all_courses(),meta=metadata().get_json())))


@api.get('/home')
def home():
    # Public content only: session/CSRF and student state stay separate.
    return cached_public_response('home',lambda:dict(
        stats=stats().get_json(),**catalog_options().get_json()))


SITE_FEEDBACK_CACHE_KEY = 'site-feedback'
SITE_FEEDBACK_LIKED_CACHE_KEY = 'site-feedback:liked'
SITE_FEEDBACK_TOPIC = 'Site feedback · %'


def feedback_sort():
    sort = request.args.get('sort', 'latest')
    if sort not in ('latest', 'liked'):
        abort(400, description='Invalid feedback sort order.')
    return sort


def feedback_like_count():
    return (select(func.count()).where(FeedbackLike.feedback_id == ContactMessage.id)
            .correlate(ContactMessage).scalar_subquery())


def feedback_ranked_query(query):
    counts = db.session.query(
        FeedbackLike.feedback_id, func.count().label('likes')
    ).group_by(FeedbackLike.feedback_id).subquery()
    likes = func.coalesce(counts.c.likes, 0)
    return query.outerjoin(counts, counts.c.feedback_id == ContactMessage.id).add_columns(likes).order_by(likes.desc())


def invalidate_site_feedback():
    from .content_cache import forget
    forget(SITE_FEEDBACK_CACHE_KEY)
    forget(SITE_FEEDBACK_LIKED_CACHE_KEY)


def _load_site_feedback(sort):
    query = ContactMessage.query.filter(
        ContactMessage.topic.like(SITE_FEEDBACK_TOPIC),
        ContactMessage.status == 'OPEN'
    )
    query = feedback_ranked_query(query) if sort == 'liked' else query.add_columns(feedback_like_count())
    rows = query.order_by(ContactMessage.id.desc()).limit(50).all()
    items = []
    counts = {'5': 0, '4': 0, '3': 0, '2': 0, '1': 0}
    total_stars = 0
    for r, like_count in rows:
        try:
            stars = int(r.topic.split('·')[1].strip().rstrip('★'))
            stars = max(1, min(5, stars))
        except Exception:
            stars = 5
        counts[str(stars)] = counts.get(str(stars), 0) + 1
        total_stars += stars
        items.append({
            'id': r.id,
            'likes': like_count,
            'name': r.name or 'Anonymous Student',
            'stars': stars,
            'message': r.message,
            'created_at': r.created_at,
        })
    total = len(items)
    avg = round(total_stars / total, 1) if total else 0.0
    return {'items': items, 'total': total, 'average_rating': avg, 'rating_counts': counts}

def _site_feedback(sort):
    from .content_cache import cached

    latest = cached(SITE_FEEDBACK_CACHE_KEY, lambda: _load_site_feedback('latest'))
    data = latest
    if sort == 'liked':
        ranked = cached(SITE_FEEDBACK_LIKED_CACHE_KEY, lambda: _load_site_feedback('liked'))
        data = {**latest, 'items': ranked['items']}

    # Personalized heart state stays outside both shared cache entries.
    if request.args.get('viewer') == '1':
        visitor = session.get('visitor')
        ids = [item['id'] for item in data['items']]
        liked = []
        if visitor and ids:
            guest_hash = hashlib.sha256(visitor.encode()).hexdigest()
            liked = [row[0] for row in db.session.query(FeedbackLike.feedback_id).filter(
                FeedbackLike.guest_hash == guest_hash, FeedbackLike.feedback_id.in_(ids)
            ).all()]
        data = {**data, 'liked_ids': liked}
    return data


@api.get('/feedback')
def get_site_feedback():
    return jsonify(_site_feedback(feedback_sort()))


@api.post('/feedback')
@limiter.limit('5 per hour')
@limiter.limit('20 per hour', key_func=ip_key)
@require_visitor
def post_site_feedback():
    sort = feedback_sort()
    data = body()
    name = str(data.get('name') or '').strip()[:80] or 'Anonymous Student'
    message = str(data.get('message') or '').strip()
    try:
        stars = int(data.get('stars', 5))
    except (TypeError, ValueError):
        abort(400, description='Choose a rating from 1 to 5 stars.')
    if not 1 <= stars <= 5:
        abort(400, description='Choose a rating from 1 to 5 stars.')
    if not 3 <= len(message) <= 1500:
        abort(400, description='Please write between 3 and 1,500 characters.')
    row = ContactMessage(
        name=name,
        email='feedback@mauryahub.in',
        guest_hash=g.guest_hash,
        topic=f'Site feedback · {stars}★',
        message=message,
        status='OPEN'
    )
    db.session.add(row)
    db.session.commit()
    # Refresh only the feedback list; papers/courses stay cached.
    invalidate_site_feedback()
    return jsonify(ok=True, **_site_feedback(sort)), 201


@api.get('/feedback/state')
@require_visitor
def feedback_state():
    submitted=db.session.query(ContactMessage.id).filter(ContactMessage.guest_hash==g.guest_hash,ContactMessage.topic.like(SITE_FEEDBACK_TOPIC)).first() is not None
    liked=[r[0] for r in db.session.query(FeedbackLike.feedback_id).join(ContactMessage,ContactMessage.id==FeedbackLike.feedback_id).filter(FeedbackLike.guest_hash==g.guest_hash,ContactMessage.status=='OPEN').order_by(FeedbackLike.feedback_id.desc()).limit(50)]
    return jsonify(submitted=submitted,liked_ids=liked)


@api.route('/feedback/<int:id>/like',methods=['PUT','DELETE'])
@limiter.limit('30 per minute')
@limiter.limit('120 per hour',key_func=ip_key)
@require_visitor
def feedback_like(id):
    row=ContactMessage.query.filter(ContactMessage.id==id,ContactMessage.status=='OPEN',ContactMessage.topic.like(SITE_FEEDBACK_TOPIC)).with_entities(ContactMessage.id).first()
    if row is None:abort(404,description='This review is no longer available.')
    if request.method=='PUT':
        # Composite primary key handles retries and concurrent clicks atomically.
        if db.engine.dialect.name=='postgresql':
            from sqlalchemy.dialects.postgresql import insert
        else:
            from sqlalchemy.dialects.sqlite import insert
        changed=db.session.execute(insert(FeedbackLike).values(feedback_id=id,guest_hash=g.guest_hash).on_conflict_do_nothing()).rowcount
    else:
        changed=FeedbackLike.query.filter_by(feedback_id=id,guest_hash=g.guest_hash).delete(synchronize_session=False)
    db.session.commit()
    if changed:invalidate_site_feedback()
    count=FeedbackLike.query.filter_by(feedback_id=id).count()
    return jsonify(id=id,liked=request.method=='PUT',likes=count)
