"""Scoring and snapshots are server-owned; never accept client marks or keys."""
import math,time,re,threading
from pathlib import Path
from .models import db,Attempt,AttemptAnswer,PaperProgress
CHOICE_TYPES={'MCQ','MSQ','TRUE_FALSE'}
AUTO_TYPES=CHOICE_TYPES|{'NAT','SHORT_TEXT'}

def question_snapshot(q):
    evidence=q.evidence or {}
    text=q.text
    passage=evidence.get('shared_passage_text')
    subquestion=evidence.get('subquestion_text')
    if passage and subquestion:text=subquestion
    return {'id':q.id,'paper_id':q.paper_id,'number':q.number,'kind':q.kind,'text':text,'passage':passage,'shared_passage':bool(passage or evidence.get('shared_passage')),'options':[{'key':o.key,'text':o.text} for o in q.options], 'answers':q.answers,'answer_status':q.answer_status,'explanation':q.explanation,'marks':q.marks,'negative_marks':0 if q.kind=='MSQ' else q.negative_marks,'msq_scoring':'proportional-v1' if q.kind=='MSQ' else None,'tolerance':q.tolerance or 0,'topic':q.topic,'difficulty':q.difficulty,'source_page':q.source_page,'images':[{'id':i.id,'_asset_path':i.path,'alt':i.alt,'option_key':i.option_key,'token':Path(i.path).stem,**evidence.get('layout_assets',{}).get(Path(i.path).stem,{})} for i in q.images if evidence.get('_active_image_ids') is None or i.id in evidence['_active_image_ids']], 'source_pages':q.source_pages}

def question_order(number):
    return tuple((0,int(part)) if part.isdigit() else (1,part.lower()) for part in re.split(r'(\d+)',str(number)))

def public_question(s):
    result={k:v for k,v in s.items() if k not in ('answers','answer_status','explanation','tolerance')}
    result['negative_marks']=0
    result['images']=[{k:v for k,v in i.items() if not k.startswith('_')} for i in s.get('images',[])]
    return result

def validate_question(s,grading=False):
    if s['kind'] not in AUTO_TYPES|{'SUBJECTIVE','CODE','IMAGE'}:raise ValueError('Unsupported question type')
    if not s.get('text','').strip():raise ValueError('Question text is required')
    options=s.get('options',[]);keys=[o['key'] for o in options]
    if s['kind'] in CHOICE_TYPES and (len(keys)<2 or len(set(keys))!=len(keys)):raise ValueError('At least two unique options are required')
    for key in ('marks','negative_marks','tolerance'):
        v=s.get(key)
        if v is not None and (not isinstance(v,(int,float)) or not math.isfinite(v) or v<0):raise ValueError(f'{key} must be finite and non-negative')
    if grading and s.get('marks') is None:raise ValueError('Verified marks are required for exams')
    if s.get('answer_status')=='ANSWER_AVAILABLE':
        a=s.get('answers')
        if s['kind'] in CHOICE_TYPES:
            if not isinstance(a,list) or not a or not set(a)<=set(keys):raise ValueError('Answer key must use option keys')
            if s['kind']!='MSQ' and len(a)!=1:raise ValueError('Single-answer question requires one correct key')
        if s['kind']=='NAT' and not isinstance(a,dict):
            try:
                if not math.isfinite(float(a)):raise ValueError()
            except (TypeError,ValueError):raise ValueError('NAT key must be a finite number')
    if grading and s['kind'] in AUTO_TYPES and s.get('answer_status')!='ANSWER_AVAILABLE':raise ValueError('Verified answer key required for this exam question')

def normalize_answer(s,a):
    if a in (None,'',[]):return None
    kind=s['kind']
    if kind in CHOICE_TYPES:
        if not isinstance(a,list) or any(not isinstance(v,str) for v in a):raise ValueError('Answer must be option keys')
        if len(a)!=len(set(a)) or not set(a)<={o['key'] for o in s['options']}:raise ValueError('Invalid option')
        if kind!='MSQ' and len(a)!=1:raise ValueError('Select exactly one option')
        return sorted(a)
    if kind=='NAT':
        from .numeric import number
        try:number(a)
        except Exception:raise ValueError('Enter a finite number or fraction')
        return str(a)
    if not isinstance(a,str) or len(a)>20000:raise ValueError('Answer must be text (up to 20,000 characters)')
    return a

def grade(s,a):
    if a in (None,'',[]):return {'outcome':'SKIPPED','awarded':0}
    if s['kind'] not in AUTO_TYPES or s.get('answer_status')!='ANSWER_AVAILABLE' or s.get('marks') is None:
        return {'outcome':'UNGRADED','awarded':None}
    if s['kind']=='MSQ' and s.get('msq_scoring')=='proportional-v1':
        selected=set(a);correct=set(s['answers'] or [])
        if not correct:return {'outcome':'UNGRADED','awarded':None}
        if not selected<=correct:return {'outcome':'INCORRECT','awarded':0}
        return {'outcome':'CORRECT' if selected==correct else 'PARTIAL','awarded':s['marks']*len(selected)/len(correct)}
    from .numeric import numeric_correct
    if s['kind']=='SHORT_TEXT':
        key=s['answers'];norm=(lambda v:str(v).strip()) if key.get('case_sensitive',True) else (lambda v:str(v).strip().casefold())
        correct=norm(a) in [norm(v) for v in key['values']]
    else:correct=numeric_correct(a,s['answers'],s.get('tolerance',0)) if s['kind']=='NAT' else set(a)==set(s['answers'])
    if correct:return {'outcome':'CORRECT','awarded':s['marks']}
    # MauryaHub marking policy: all papers have no negative marking.
    # Apply centrally, including active snapshots with missing/legacy penalties.
    return {'outcome':'INCORRECT','awarded':0}

def aggregate(a):
    items=a.items;counts={key:sum(i.outcome==key for i in items) for key in ('CORRECT','PARTIAL','INCORRECT','SKIPPED','UNGRADED')}
    eligible=[i for i in items if i.snapshot.get('marks') is not None and ((i.outcome in ('CORRECT','PARTIAL','INCORRECT') and i.awarded is not None) or (i.snapshot.get('kind') in AUTO_TYPES and i.snapshot.get('answer_status')=='ANSWER_AVAILABLE'))]
    score=sum(i.awarded or 0 for i in eligible);total=sum(i.snapshot['marks'] for i in eligible)
    excluded=len(items)-len(eligible)
    graded=counts['CORRECT']+counts['PARTIAL']+counts['INCORRECT']
    return {'score':round(score,6),'total_marks':total if eligible else None,'percentage':round(score/total*100,2) if total else None,'partial_score':excluded>0,'excluded_from_score':excluded,'accuracy':round(counts['CORRECT']/graded*100,2) if graded else None,'correct':counts['CORRECT'],'incorrect':counts['INCORRECT'],'partial':counts['PARTIAL'],'skipped':counts['SKIPPED'],'ungraded':counts['UNGRADED'],'attempted':len(items)-counts['SKIPPED'],'negative_marks':sum(-i.awarded for i in items if i.awarded is not None and i.awarded<0),'time_taken':round(max(0,a.submitted_at-a.started_at)),'pending_manual':counts['UNGRADED']>0}

RESULT_TTL_SECONDS = 3600
ACTIVE_TTL_SECONDS = 86400

def save_progress(a):
    if a.user_id is None or not a.paper_id or not a.records_progress or (a.result or {}).get('partial_score'):return
    # Database-level UPSERT handles racing submissions without duplicate rows.
    dialect=db.session.get_bind().dialect.name
    if dialect=='postgresql':
        from sqlalchemy.dialects.postgresql import insert
    elif dialect=='sqlite':
        from sqlalchemy.dialects.sqlite import insert
    else:raise ValueError('Progress requires PostgreSQL or SQLite')
    stmt=insert(PaperProgress).values(user_id=a.user_id,paper_id=a.paper_id,attempted=True,last_score=a.result['percentage'],last_attempted_at=a.submitted_at)
    stmt=stmt.on_conflict_do_update(index_elements=['user_id','paper_id'],set_={'attempted':True,'last_score':stmt.excluded.last_score,'last_attempted_at':stmt.excluded.last_attempted_at},where=stmt.excluded.last_attempted_at>=PaperProgress.last_attempted_at)
    db.session.execute(stmt)
    db.session.expire_all()

def cleanup_sessions(now=None,user_id=None,guest_hash=None):
    """Called by the worker and authenticated session endpoints; never retain history."""
    now=time.time() if now is None else now
    query=db.session.query(Attempt.id)
    if user_id is not None:query=query.filter(Attempt.user_id==user_id)
    if guest_hash is not None:query=query.filter(Attempt.guest_hash==guest_hash)
    # Expired timed sessions need no grading once their review lifetime has ended.
    ids=[id for id, in query.filter(Attempt.expires_at<=now).limit(100)]
    if ids:
        db.session.query(AttemptAnswer).filter(AttemptAnswer.attempt_id.in_(ids)).delete(synchronize_session=False)
        db.session.query(Attempt).filter(Attempt.id.in_(ids)).delete(synchronize_session=False)
        db.session.commit()
    return len(ids)

_cleanup_lock=threading.Lock()
_next_cleanup=0

def maintain_temporary_sessions():
    """Bounded opportunistic cleanup also works on hosting without a worker."""
    global _next_cleanup
    if time.monotonic()<_next_cleanup or not _cleanup_lock.acquire(blocking=False):return
    from flask import current_app
    if current_app.config.get('TESTING'):
        try:
            cleanup_sessions()
            _next_cleanup=time.monotonic()+300
        finally:_cleanup_lock.release()
        return
    app=current_app._get_current_object()
    def _bg():
        global _next_cleanup
        try:
            with app.app_context():
                cleanup_sessions()
                _next_cleanup=time.monotonic()+300
        except Exception:
            pass
        finally:
            try:db.session.remove()
            except Exception:pass
            _cleanup_lock.release()
    threading.Thread(target=_bg,daemon=True).start()

def submit_attempt(a,now=None,record_progress=True):
    if a.status!='ACTIVE':return a
    now=now or time.time();a.submitted_at=min(now,a.deadline) if a.deadline else now
    for item in a.items:
        result=grade(item.snapshot,item.answer);item.outcome=result['outcome'];item.awarded=result['awarded']
    a.status='SUBMITTED';result=aggregate(a)
    custom=(a.analytics_context or {}).get('custom_exam')
    if custom:
        from types import SimpleNamespace
        grouped={p['source_paper_id']:[] for p in custom['papers']}
        for item in a.items:grouped[item.snapshot['paper_id']].append(item)
        result['papers']=[{**p,**aggregate(SimpleNamespace(items=grouped[p['source_paper_id']],started_at=a.started_at,submitted_at=a.submitted_at))} for p in custom['papers']]
    a.result=result
    # Timed-out exams expire relative to their deadline, including worker downtime.
    a.expires_at=a.submitted_at+RESULT_TTL_SECONDS
    db.session.flush()
    if record_progress:save_progress(a)
    db.session.commit()
    from .analytics import record
    record(a,automatic=bool(a.deadline and now>=a.deadline),post_commit=True)
    return a

# A timed attempt whose browser leaves is paused. Short breaks still use the
# clock (exam-like); after a longer absence the time away is given back.
PAUSE_GRACE_SECONDS = 600

def pause_attempt(a,now=None):
    now=time.time() if now is None else now
    if a.status!='ACTIVE' or not a.deadline or a.paused_at is not None or now>=a.deadline:return False
    a.paused_at=now;a.expires_at=max(a.expires_at,now+ACTIVE_TTL_SECONDS)
    return True

def resume_attempt(a,now=None):
    if a.paused_at is None:return False
    now=time.time() if now is None else now
    away=max(0,now-a.paused_at)
    if a.deadline and away>PAUSE_GRACE_SECONDS:a.deadline+=away
    a.paused_at=None
    if a.deadline:a.expires_at=a.deadline+RESULT_TTL_SECONDS
    return True

def expire_attempt(a):
    # Called only on the owner's own requests: being here means they are back.
    if a.status=='ACTIVE' and resume_attempt(a):db.session.commit()
    if a.status=='ACTIVE' and a.deadline and a.paused_at is None and time.time()>=a.deadline:submit_attempt(a)

def expire_all(user_id=None,guest_hash=None):
    query=Attempt.query.filter(Attempt.status=='ACTIVE',Attempt.deadline<=time.time(),Attempt.paused_at.is_(None))
    if user_id is not None:query=query.filter(Attempt.user_id==user_id)
    if guest_hash is not None:query=query.filter(Attempt.guest_hash==guest_hash)
    for a in query.all():submit_attempt(a)
    cleanup_sessions(user_id=user_id,guest_hash=guest_hash)

def palette_state(i):
    answered=i.answer not in (None,'',[])
    if i.marked:return 'ANSWERED_AND_MARKED_FOR_REVIEW' if answered else 'MARKED_FOR_REVIEW'
    if answered:return 'ANSWERED'
    return ('NOT_ANSWERED' if i.response_touched else 'VISITED') if i.visited else 'NOT_VISITED'
