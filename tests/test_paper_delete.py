from backend.models import (db,User,Course,Term,ExamType,Paper,Question,QuestionOption,Attempt,AttemptAnswer,Bookmark,
                            PaperProgress,IngestionBatch,IngestionFile,SourceEntry,AISolution)
from conftest import login


def seed():
    c1=Course(name='AI',code='AI',level='Degree');c2=Course(name='ML',code='ML',level='Diploma')
    sep=Term(name='Sep 2026',year=2026,month=9);may=Term(name='May 2026',year=2026,month=5)
    q1=ExamType(name='Quiz 1');et=ExamType(name='End Term')
    db.session.add_all([c1,c2,sep,may,q1,et]);db.session.flush()
    papers={}
    for key,(c,t,e,s) in {'ai_sep_q1':(c1,sep,q1,''),'ml_sep_q1':(c2,sep,q1,''),'ai_sep_fn':(c1,sep,et,'FN'),'ai_may_q1':(c1,may,q1,'')}.items():
        p=Paper(identity=key,course_id=c.id,term_id=t.id,exam_type_id=e.id,name=key,session=s,status='AVAILABLE');db.session.add(p);db.session.flush()
        q=Question(paper_id=p.id,number='1',kind='MCQ',text='Q',answers=['A'],answer_status='ANSWER_AVAILABLE',status='AVAILABLE');db.session.add(q);db.session.flush()
        db.session.add(QuestionOption(question_id=q.id,key='A',text='A',position=0))
        db.session.add(SourceEntry(identity='src-'+key,paper_id=p.id,workbook_hash='h',sheet='S',cell='A1'))
        papers[key]=(p.id,q.id)
    alias=Paper(identity='alias',course_id=c2.id,term_id=may.id,exam_type_id=q1.id,name='alias',status='AVAILABLE',canonical_paper_id=papers['ai_sep_q1'][0])
    student=User(email='s@x.test',name='S',password_hash='x');db.session.add_all([alias,student]);db.session.flush()
    a=Attempt(user_id=student.id,paper_id=papers['ai_sep_q1'][0],mode='exam',title='t');custom=Attempt(user_id=student.id,paper_id=None,mode='exam',title='c')
    db.session.add_all([a,custom]);db.session.flush()
    db.session.add_all([AttemptAnswer(attempt_id=a.id,question_id=papers['ai_sep_q1'][1],position=0,snapshot={}),AttemptAnswer(attempt_id=custom.id,question_id=papers['ml_sep_q1'][1],position=0,snapshot={}),
                        Bookmark(user_id=student.id,question_id=papers['ai_sep_q1'][1]),PaperProgress(user_id=student.id,paper_id=papers['ai_sep_q1'][0],last_attempted_at=1.0)])
    b=IngestionBatch(user_id=student.id);db.session.add(b);db.session.flush()
    db.session.add(IngestionFile(batch_id=b.id,paper_id=papers['ai_sep_fn'][0],filename='x.pdf',path='x.pdf',status='AVAILABLE'))
    db.session.commit()
    return papers,sep,q1,alias.id


def test_term_delete_preview_confirmation_and_cleanup(app,client):
    papers,sep,q1,alias=seed();h=login(client,True)
    pre=client.post('/api/admin/papers/delete-preview',headers=h,json={'term_id':sep.id})
    assert pre.status_code==200 and pre.json['confirmation']=='DELETE Sep 2026'
    c=pre.json['counts']
    assert c['papers']==3 and c['questions']==3 and c['attempts']==1 and c['custom_exam_attempts']==1 and c['cross_listed_copies']==1 and c['imports']==1
    wrong=client.post('/api/admin/papers/delete',headers=h,json={'term_id':sep.id,'confirmation':'DELETE'})
    assert wrong.status_code==400 and Paper.query.count()==5
    done=client.post('/api/admin/papers/delete',headers=h,json={'term_id':sep.id,'confirmation':'DELETE Sep 2026'})
    assert done.status_code==200 and done.json['deleted']==3
    assert {p.identity for p in Paper.query}=={'ai_may_q1','alias'}
    left=db.session.get(Paper,alias)
    assert left.canonical_paper_id is None and left.status=='CATALOG_ONLY'
    assert Question.query.count()==1 and QuestionOption.query.count()==1 and Attempt.query.count()==0 and AttemptAnswer.query.count()==0
    assert Bookmark.query.count()==0 and PaperProgress.query.count()==0 and IngestionFile.query.count()==0 and IngestionBatch.query.count()==0
    assert SourceEntry.query.count()==1


def test_filtered_term_and_single_paper_delete(app,client):
    papers,sep,q1,alias=seed();h=login(client,True)
    pre=client.post('/api/admin/papers/delete-preview',headers=h,json={'term_id':sep.id,'exam_type_id':q1.id,'level':'Diploma'})
    assert pre.json['counts']['papers']==1 and pre.json['papers'][0]['name']=='ml_sep_q1'
    one=client.post('/api/admin/papers/delete',headers=h,json={'paper_ids':[papers['ai_may_q1'][0]],'confirmation':'DELETE'})
    assert one.status_code==200 and one.json['deleted']==1 and db.session.get(Paper,papers['ai_may_q1'][0]) is None
    assert client.post('/api/admin/papers/delete',headers=h,json={'paper_ids':'x','confirmation':'DELETE'}).status_code==400


def test_delete_blocked_while_processing_and_requires_admin(app,client):
    import time
    papers,sep,q1,alias=seed()
    f=IngestionFile.query.one();f.status='PROCESSING';f.started_at=time.time();db.session.commit()
    assert client.post('/api/admin/papers/delete-preview',json={'term_id':sep.id}).status_code in (400,401,403)
    h=login(client,True)
    r=client.post('/api/admin/papers/delete',headers=h,json={'term_id':sep.id,'confirmation':'DELETE Sep 2026'})
    assert r.status_code==409 and Paper.query.count()==5
