import io
import openpyxl
from backend.models import db,Course,Term,ExamType,Paper,CoverageMark
from conftest import login


def seed():
    ai=Course(name='AI Search',code='BSCS3003',level='Degree');ct=Course(name='Computational Thinking',code='BSCS1001',level='Foundation')
    sep=Term(name='Sep 2026',year=2026,month=9);may=Term(name='May 2026',year=2026,month=5)
    q1=ExamType(name='Quiz 1');q2=ExamType(name='Quiz 2');et=ExamType(name='End Term');oppe=ExamType(name='OPPE')
    db.session.add_all([ai,ct,sep,may,q1,q2,et,oppe]);db.session.flush()
    def paper(course,term,exam,status,session='',name=None,**kw):
        p=Paper(identity=f'p{Paper.query.count()}-{name or status}',course_id=course.id,term_id=term.id,exam_type_id=exam.id,
                name=name or f'{exam.name} {session}',session=session,status=status,**kw)
        db.session.add(p);db.session.flush();return p
    paper(ai,sep,q1,'AVAILABLE')
    paper(ai,sep,q2,'QUEUED')
    paper(ai,sep,et,'AVAILABLE','FN')
    paper(ai,sep,et,'CATALOG_ONLY','AN')
    paper(ai,sep,oppe,'AVAILABLE')               # not tracked
    paper(ai,may,q1,'ARCHIVED')                  # ignored
    canon=paper(ct,may,q1,'AVAILABLE',name='canonical')
    paper(ct,sep,q1,'CATALOG_ONLY',name='alias',canonical_paper_id=canon.id)
    paper(ct,sep,et,'PARTIALLY_AVAILABLE',name='no session')
    db.session.commit()
    return ai,ct,sep,may


def cell(data,course,term,slot):
    return next((x for x in data['cells'] if (x['c'],x['t'],x['s'])==(course.id,term.id,slot)),None)


def test_matrix_classifies_slots(app,client):
    ai,ct,sep,may=seed();login(client,True)
    data=client.get('/api/admin/coverage').json
    assert [t['name'] for t in data['terms']]==['Sep 2026','May 2026']
    assert [c['level'] for c in data['courses']]==['Foundation','Degree']
    assert cell(data,ai,sep,'Q1')['state']=='available'
    assert cell(data,ai,sep,'Q2')['state']=='processing'
    assert cell(data,ai,sep,'FN')['state']=='available'
    assert cell(data,ai,sep,'AN')['state']=='link'
    assert cell(data,ai,may,'Q1') is None                     # archived paper = missing
    assert cell(data,ct,sep,'Q1')['state']=='available'      # alias follows canonical paper
    unset=cell(data,ct,sep,'FN')
    assert unset['state']=='partial' and unset['papers'][0]['session_unset']
    assert set(data['exam_type_ids'])=={'Q1','Q2','ET'} and all(data['exam_type_ids'].values())


def test_not_offered_marks_and_term(app,client):
    ai,ct,sep,may=seed();h=login(client,True)
    r=client.post('/api/admin/coverage/mark',headers=h,json={'course_id':ai.id,'term_id':may.id,'slots':['Q1','Q2','FN','AN'],'not_offered':True})
    assert r.status_code==200 and r.json['changed']==4
    data=client.get('/api/admin/coverage').json
    assert cell(data,ai,may,'Q2')['state']=='not_offered'
    r=client.post('/api/admin/coverage/mark',headers=h,json={'course_id':ai.id,'term_id':may.id,'slots':['Q2'],'not_offered':False})
    assert r.json['changed']==1 and CoverageMark.query.count()==3
    assert client.post('/api/admin/coverage/mark',headers=h,json={'course_id':ai.id,'term_id':may.id,'slots':['X'],'not_offered':True}).status_code==400
    added=client.post('/api/admin/coverage/term',headers=h,json={'month':'Jan','year':2027})
    assert added.status_code==201 and added.json['name']=='Jan 2027'
    again=client.post('/api/admin/coverage/term',headers=h,json={'month':'Jan','year':2027})
    assert again.status_code==200 and again.json['created'] is False


def test_export_workbook(app,client):
    ai,ct,sep,may=seed();h=login(client,True)
    client.post('/api/admin/coverage/mark',headers=h,json={'course_id':ct.id,'term_id':may.id,'slots':['Q2'],'not_offered':True})
    r=client.get('/api/admin/coverage/export.xlsx')
    assert r.status_code==200 and r.mimetype.endswith('spreadsheetml.sheet')
    wb=openpyxl.load_workbook(io.BytesIO(r.data))
    assert wb.sheetnames==['Coverage','Summary','Missing','Legend']
    ws=wb['Coverage']
    assert ws['D1'].value=='Sep 2026' and ws['D2'].value=='Q1'
    assert ws['C4'].value=='AI Search' and ws['D4'].value=='Available' and ws['E4'].value=='Processing'
    missing=[tuple(r) for r in wb['Missing'].iter_rows(min_row=2,values_only=True)]
    assert ('Degree','BSCS3003','AI Search','May 2026','Quiz 1') in missing
    assert not any(m[2]=='Computational Thinking' and m[3]=='May 2026' and m[4]=='Quiz 2' for m in missing)
    level=client.get('/api/admin/coverage/export.xlsx?level=Foundation')
    assert openpyxl.load_workbook(io.BytesIO(level.data))['Coverage'].max_row==3


def test_coverage_requires_admin(app,client):
    seed()
    assert client.get('/api/admin/coverage').status_code==401
    login(client)
    assert client.get('/api/admin/coverage').status_code in (401,403)


def test_upload_pyq_accepts_session(app,client):
    ai,ct,sep,may=seed();h=login(client,True)
    et=ExamType.query.filter_by(name='End Term').first()
    from unittest import mock
    with mock.patch('backend.admin_api.store_upload') as store,mock.patch('backend.admin_api.update_batch'),mock.patch('backend.admin_api.file_json',return_value={}):
        store.return_value=mock.Mock(id=1)
        r=client.post('/api/admin/upload-pyq',headers=h,data={'course_id':ai.id,'exam_type_id':et.id,'term_id':may.id,'session':'an','name':'AI ET',
                      'file':(io.BytesIO(b'%PDF-1.4'),'ai.pdf')},content_type='multipart/form-data')
    assert r.status_code==202
    assert Paper.query.filter_by(name='AI ET').one().session=='AN'


def test_run_ingestion_now_processes_one_queued_upload(app,client):
    from unittest import mock
    from backend.models import IngestionBatch,IngestionFile
    ai,ct,sep,may=seed();h=login(client,True)
    p=Paper.query.filter_by(name='Quiz 1 ').first() or Paper.query.first()
    b=IngestionBatch(user_id=1);db.session.add(b);db.session.flush()
    f=IngestionFile(batch_id=b.id,paper_id=p.id,filename='x.pdf',path='abc.pdf',status='QUEUED');db.session.add(f);db.session.commit()
    def fake(fid):
        rec=db.session.get(IngestionFile,fid);rec.status='AVAILABLE';db.session.commit();return True
    with mock.patch('backend.ingestion.process_one',side_effect=fake) as run:
        r=client.post(f'/api/admin/ingestion/{f.id}/run',headers=h,json={})
    assert r.status_code==200 and run.call_count==1
    assert r.json['file']['status']=='AVAILABLE'
    with mock.patch('backend.ingestion.process_one') as run:
        again=client.post(f'/api/admin/ingestion/{f.id}/run',headers=h,json={})
    assert again.status_code==200 and run.call_count==0
    assert client.post(f'/api/admin/ingestion/{f.id}/run',json={}).status_code in (400,401,403)
