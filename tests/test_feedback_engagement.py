from conftest import login
from backend.models import db, ContactMessage, FeedbackLike


def post(client,headers):
    r=client.post('/api/feedback',json={'name':'Student','stars':5,'message':'Very useful practice!'},headers=headers)
    assert r.status_code==201
    return r.json['items'][0]['id']


def test_receipt_state_private_and_not_shared_in_list(client,app):
    h=login(client)
    assert client.get('/api/feedback/state').json=={'submitted':False,'liked_ids':[]}
    id=post(client,h)
    assert client.get('/api/feedback/state').json['submitted'] is True
    other=app.test_client();login(other)
    assert other.get('/api/feedback/state').json['submitted'] is False
    public=client.get('/api/feedback').json
    assert public['items'][0]['id']==id
    assert 'guest_hash' not in str(public) and 'submitted' not in public
    assert client.get('/api/feedback/state').headers['Cache-Control']=='no-store'
    # Moderation does not cause a previous author to be asked for feedback again.
    row=db.session.get(ContactMessage,id);row.status='RESOLVED';db.session.commit()
    assert client.get('/api/feedback/state').json['submitted'] is True


def test_idempotent_likes_and_browser_isolation(client,app):
    h=login(client);id=post(client,h);url=f'/api/feedback/{id}/like'
    for _ in range(3):
        r=client.put(url,headers=h)
        assert r.status_code==200 and r.json['likes']==1 and r.json['liked']
    other=app.test_client();oh=login(other)
    assert other.put(url,headers=oh).json['likes']==2
    assert client.get('/api/feedback/state').json['liked_ids']==[id]
    assert client.get('/api/feedback').json['items'][0]['likes']==2
    for _ in range(2):assert client.delete(url,headers=h).json['likes']==1
    assert client.get('/api/feedback/state').json['liked_ids']==[]
    assert other.get('/api/feedback/state').json['liked_ids']==[id]
    assert FeedbackLike.query.count()==1


def test_hidden_contact_and_csrf_not_likeable(client):
    h=login(client);id=post(client,h);url=f'/api/feedback/{id}/like'
    assert client.put(url).status_code==403
    row=db.session.get(ContactMessage,id);row.status='RESOLVED';db.session.commit()
    assert client.put(url,headers=h).status_code==404
    row.status='OPEN';row.topic='General enquiry';db.session.commit()
    assert client.put(url,headers=h).status_code==404
    assert client.put('/api/feedback/999999/like',headers=h).status_code==404


def test_likes_do_not_flush_paper_or_catalog_cache(client):
    from backend.content_cache import cached, forget
    h=login(client);id=post(client,h);calls=[]
    keys=['all-visible-papers','paper:3:snapshots:msq-proportional-v1','paper-published-solutions:3','admin-solution-summary:test']
    for key in keys:cached(key,lambda:calls.append(key) or ['keep'])
    assert client.put(f'/api/feedback/{id}/like',headers=h).status_code==200
    for key in keys:assert cached(key,lambda:None)==['keep']
    assert len(calls)==len(keys)
    for key in keys:forget(key)


def test_feedback_ranks_all_reviews_before_limit_and_refreshes_after_unlike(client):
    h=login(client)
    rows=[ContactMessage(name=f'Student {i}',email='feedback@mauryahub.in',topic='Site feedback · 5★',message='Helpful practice',status='OPEN') for i in range(53)]
    db.session.add_all(rows);db.session.flush()
    oldest,second,newest=rows[0].id,rows[1].id,rows[-1].id
    db.session.add_all([FeedbackLike(feedback_id=oldest,guest_hash='visitor-a'),FeedbackLike(feedback_id=second,guest_hash='visitor-b')]);db.session.commit()
    latest=client.get('/api/feedback').json
    assert len(latest['items'])==50
    assert latest['items'][0]['id']==newest
    assert oldest not in [row['id'] for row in latest['items']]
    liked_url='/api/feedback?sort=liked'
    data=client.get(liked_url).json
    assert len(data['items'])==50
    assert [r['id'] for r in data['items'][:3]]==[second,oldest,newest]
    assert client.put(f'/api/feedback/{oldest}/like',headers=h).json['likes']==2
    assert client.get(liked_url).json['items'][0]['id']==oldest
    assert client.get(liked_url+'&viewer=1').json['liked_ids']==[oldest]
    assert 'liked_ids' not in client.get(liked_url).json
    assert client.get('/api/feedback?viewer=1').json['liked_ids']==[]
    assert client.delete(f'/api/feedback/{oldest}/like',headers=h).json['likes']==1
    assert client.get(liked_url).json['items'][0]['id']==second
    # Moderation invalidates both views.
    admin=login(client,admin=True)
    assert client.patch(f'/api/admin/contact-messages/{second}',json={'status':'RESOLVED'},headers=admin).status_code==200
    assert client.delete(f'/api/admin/contact-messages/{oldest}',headers=admin).status_code==200
    assert client.get(liked_url).json['items'][0]['id']==newest
    assert client.get('/api/feedback?sort=unknown').status_code==400


def test_admin_inbox_sort_applies_before_pagination(client):
    login(client,admin=True)
    rows=[ContactMessage(name=f'Student {i}',email='feedback@mauryahub.in',topic='Site feedback · 5★',
                         message='Helpful practice',status='OPEN') for i in range(22)]
    db.session.add_all(rows);db.session.flush()
    oldest,newest=rows[0].id,rows[-1].id
    db.session.add(FeedbackLike(feedback_id=oldest,guest_hash='visitor-a'));db.session.commit()
    url='/api/admin/contact-messages'
    assert client.get(url).json['items'][0]['id']==newest
    assert client.get(url+'?page=2').json['items'][-1]['id']==oldest
    ranked=client.get(url+'?sort=liked').json
    assert ranked['total']==22
    assert ranked['items'][0]['id']==oldest and ranked['items'][0]['likes']==1
    assert ranked['items'][1]['id']==newest
    assert client.get(url+'?status=RESOLVED&sort=liked').json['items']==[]
