import time
from backend.models import db,Attempt,AnalyticsEvent,Paper
from backend.engine import cleanup_sessions,ACTIVE_TTL_SECONDS,RESULT_TTL_SECONDS
from test_progress import paper,take
from conftest import login

def test_full_result_stays_one_hour(client):
    p=paper();h=login(client)
    a=take(client,h,p,7)
    row=db.session.get(Attempt,a['id'])
    assert RESULT_TTL_SECONDS==3600 and row.expires_at-row.submitted_at==3600
    assert client.get(f"/api/attempts/{a['id']}",headers=h).status_code==200

def test_untimed_practice_slides_while_used_without_extra_writes(client):
    p=paper();h=login(client)
    a=client.post('/api/attempts',json={'paper_id':p.id,'mode':'practice'},headers=h).json
    row=db.session.get(Attempt,a['id']);qid=a['palette'][0]['question_id']
    row.expires_at=time.time()+3600;db.session.commit()          # nearly expired
    assert client.post(f"/api/attempts/{a['id']}/answers",json={'question_id':qid,'answer':['A']},headers=h).status_code==200
    db.session.refresh(row);assert row.expires_at>time.time()+ACTIVE_TTL_SECONDS-60
    fresh=row.expires_at
    assert client.post(f"/api/attempts/{a['id']}/answers",json={'question_id':qid,'answer':['B']},headers=h).status_code==200
    db.session.refresh(row);assert row.expires_at==fresh                  # not bumped again while plenty remains

def test_timed_exam_expiry_is_unchanged(client):
    p=paper();h=login(client)
    a=client.post('/api/attempts',json={'paper_id':p.id,'mode':'exam'},headers=h).json
    row=db.session.get(Attempt,a['id'])
    if row.deadline:assert row.expires_at==row.deadline+RESULT_TTL_SECONDS

def test_someone_elses_attempt_link_opens_the_paper(client):
    p=paper();h=login(client)
    a=client.post('/api/attempts',json={'paper_id':p.id,'mode':'practice'},headers=h).json
    client.cookie_jar.clear() if hasattr(client,'cookie_jar') else None
    with client.application.test_client() as other:
        assert other.get(f"/api/attempts/{a['id']}?bootstrap=1").status_code in (401,403,404)
        r=other.get(f"/api/attempts/{a['id']}/paper")
        assert r.status_code==200 and r.json['paper_id']==p.id
        assert set(r.json)=={'paper_id','name'}                           # no answers, score or owner

def test_expired_attempt_link_still_finds_its_paper_through_the_ledger(client):
    p=paper();h=login(client)
    a=client.post('/api/attempts',json={'paper_id':p.id,'mode':'practice'},headers=h).json
    row=db.session.get(Attempt,a['id'])
    if not db.session.get(AnalyticsEvent,f'{row.id}:{row.started_at:.6f}'):
        db.session.add(AnalyticsEvent(key=f'{row.id}:{row.started_at:.6f}',browser_key='b',started_at=row.started_at,start_day='2026-12-29',paper_key=p.identity,paper_name=p.name,course_key='c',course_name='C',exam_name='Quiz 1',device='desktop',initial_mode='practice',expires_at=row.expires_at))
    row.expires_at=time.time()-1;db.session.commit();cleanup_sessions()
    assert db.session.get(Attempt,a['id']) is None
    r=client.get(f"/api/attempts/{a['id']}/paper")
    assert r.status_code==200 and r.json['paper_id']==p.id

def test_unknown_or_custom_attempt_link_is_404(client):
    assert client.get('/api/attempts/987654/paper').status_code==404

import time as _time
from backend.engine import expire_all,PAUSE_GRACE_SECONDS

def _start_exam(client,h,p):
    a=client.post('/api/attempts',json={'paper_id':p.id,'mode':'exam'},headers=h).json
    row=db.session.get(Attempt,a['id'])
    row.deadline=_time.time()+3*3600;row.expires_at=row.deadline+RESULT_TTL_SECONDS;db.session.commit()
    return a,row

def test_leaving_a_timed_test_for_hours_keeps_it_running_with_time_left(client,monkeypatch):
    p=paper();h=login(client);a,row=_start_exam(client,h,p)
    left=row.deadline-_time.time()
    assert client.post(f"/api/attempts/{a['id']}/pause",headers=h).status_code==204
    db.session.refresh(row);assert row.paused_at is not None
    real=_time.time;monkeypatch.setattr(_time,'time',lambda:real()+5*3600)   # back after 5 hours
    expire_all();cleanup_sessions()                                           # worker must not end it
    db.session.refresh(row);assert row.status=='ACTIVE'
    r=client.get(f"/api/attempts/{a['id']}?bootstrap=1",headers=h)
    assert r.status_code==200 and r.json['status']=='ACTIVE'
    assert abs((r.json['deadline']-r.json['server_time'])-left)<5               # same time left as when they went
    db.session.refresh(row);assert row.paused_at is None

def test_a_short_break_still_uses_the_clock(client,monkeypatch):
    p=paper();h=login(client);a,row=_start_exam(client,h,p)
    deadline=row.deadline
    client.post(f"/api/attempts/{a['id']}/pause",headers=h)
    real=_time.time;monkeypatch.setattr(_time,'time',lambda:real()+PAUSE_GRACE_SECONDS-60)
    r=client.get(f"/api/attempts/{a['id']}/status",headers=h)
    assert r.json['deadline']==deadline

def test_time_over_before_leaving_still_ends_the_test(client,monkeypatch):
    p=paper();h=login(client);a,row=_start_exam(client,h,p)
    real=_time.time;monkeypatch.setattr(_time,'time',lambda:real()+3.5*3600)
    assert client.post(f"/api/attempts/{a['id']}/pause",headers=h).status_code==204   # too late to pause
    db.session.refresh(row);assert row.paused_at is None
    expire_all();db.session.refresh(row);assert row.status=='SUBMITTED'

def test_only_the_owner_can_pause(client):
    p=paper();h=login(client);a,row=_start_exam(client,h,p)
    with client.application.test_client() as other:
        s=other.get('/api/session').json
        assert other.post(f"/api/attempts/{a['id']}/pause",headers={'X-CSRF-Token':s['csrf']}).status_code==404
