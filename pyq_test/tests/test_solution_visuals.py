import copy,gzip,json
from conftest import login
from test_engine import seed
from test_ai_solutions import output
from backend.models import db,Question,AISolution
from backend import storage
from backend.solution_visuals import validate,VisualError

VISUAL={'type':'stepwise','renderer':'mermaid',
        'legend':[{'color':'#bbf7d0','border':'#16a34a','label':'Explored'}],
        'steps':[{'title':'Step 1 — Expand S','text':'Pick the node with the smallest \\(h\\).','lists':{'OPEN':['B (h=2)']},
                  'diagram':{'type':'mermaid','code':'flowchart TB\n  S["S"] --- A["A"]\n  classDef good fill:#bbf7d0\n  class A good'}},
                 {'title':'Step 2','text':'Done.','diagram':{'type':'mermaid','code':'flowchart TB\n  S --- A'}}]}

def entry(client,p,visual=VISUAL,answer=None):
    q=client.get(f'/api/admin/ai-solutions/papers/{p.id}/export').json['questions'][0]
    out=output(answer)
    if visual is not None:out['visual']=copy.deepcopy(visual)
    return {'format':'pyq-solutions-v2','paper_id':p.id,'solutions':[{'question_id':q['question_id'],'version':q['version'],'output':out}]}

def save(client,h,paper,replace=False):
    body={'bundle':{'format':'pyq-solutions-bundle-v2','papers':[paper]},'save':True,'publish':True,'replace_existing':replace}
    return client.post('/api/admin/ai-solutions/bundle/import',headers=h,json=body)

def test_v2_bundle_stores_one_gzip_file_and_only_a_pointer_in_db(app,client):
    p=seed();h=login(client,True);paper=entry(client,p)
    preview=client.post('/api/admin/ai-solutions/bundle/import',headers=h,json={'bundle':{'format':'pyq-solutions-bundle-v2','papers':[paper]}})
    assert preview.status_code==200 and preview.json['papers'][0]['visuals']==1 and preview.json['papers'][0]['items'][0]['visual_steps']==2
    assert AISolution.query.count()==0
    r=save(client,h,paper);assert r.status_code==200 and r.json['published']==1,r.json
    s=AISolution.query.one();assert s.visual_steps==2 and s.visual_path.startswith('solution-visuals/') and s.visual_path.endswith('.json.gz')
    assert 'flowchart' not in s.text  # diagram code never enters the database text
    data=json.loads(gzip.decompress(storage.local_path(s.visual_path).read_bytes()))
    assert data['paper_id']==p.id and data['questions'][str(s.question_id)]['visual']['steps'][0]['lists']=={'OPEN':['B (h=2)']}
    # Identical re-import reuses the same immutable file and saves nothing.
    again=client.post('/api/admin/ai-solutions/bundle/import',headers=h,json={'bundle':{'format':'pyq-solutions-bundle-v2','papers':[paper]},'save':True,'publish':True,'skip_identical':True})
    assert again.json['saved']==0

def test_student_payload_index_and_proxy_file(app,client):
    p=seed();h=login(client,True);save(client,h,entry(client,p))
    qid=AISolution.query.one().question_id
    guest=app.test_client();g=login(guest)
    a=guest.post('/api/attempts',json={'paper_id':p.id,'mode':'exam'},headers=g).json
    guest.post(f"/api/attempts/{a['id']}/submit",headers=g)
    sol=guest.get(f"/api/attempts/{a['id']}/questions/{qid}/ai-solution").json
    assert sol['available'] and sol['visual']=={'paper_id':p.id,'steps':2}
    review=guest.get(f"/api/attempts/{a['id']}/review").json
    items=review.get('items') or review.get('questions') or []
    assert any((i.get('ai_solution') or {}).get('visual') for i in items)
    index=guest.get(f'/api/papers/{p.id}/solution-visuals')
    assert index.status_code==200 and index.headers['Cache-Control']=='private, max-age=300'
    files=index.json['files'];assert len(files)==1 and 'url' not in files[0]  # local storage: proxy only
    f=guest.get(files[0]['fallback'])
    assert f.status_code==200 and f.headers['Content-Encoding']=='gzip' and 'immutable' in f.headers['Cache-Control']
    assert json.loads(gzip.decompress(f.data))['questions'][str(qid)]['visual']['steps'][1]['title']=='Step 2'
    assert guest.get(f'/api/papers/{p.id}/solution-visual-files/'+'0'*64+'.json.gz').status_code==404
    assert guest.get(f'/api/papers/{p.id+999}/solution-visuals').json['files']==[]

def test_question_edit_hides_stale_visual(app,client):
    p=seed();h=login(client,True);save(client,h,entry(client,p))
    q=db.session.get(Question,AISolution.query.one().question_id);q.text+=' edited';db.session.commit()
    assert client.get(f'/api/papers/{p.id}/solution-visuals').json['files']==[]

def test_replacing_visual_deletes_unreferenced_file_and_v1_clears_it(app,client):
    p=seed();h=login(client,True);save(client,h,entry(client,p))
    first=AISolution.query.one().visual_path
    changed=copy.deepcopy(VISUAL);changed['steps'][1]['text']='Finished.'
    assert save(client,h,entry(client,p,changed),replace=True).json['published']==1
    second=AISolution.query.one().visual_path
    assert second!=first and not storage.local_path(first).exists() and storage.local_path(second).exists()
    v1=entry(client,p,visual=None);v1['format']='pyq-solutions-v1'
    r=client.post('/api/admin/ai-solutions/bundle/import',headers=h,json={'bundle':{'format':'pyq-solutions-bundle-v1','papers':[v1]},'save':True,'publish':True,'replace_existing':True})
    assert r.json['published']==1
    s=AISolution.query.one();assert s.visual_path is None and s.visual_steps is None
    assert not storage.local_path(second).exists()

def test_unsafe_or_malformed_visuals_are_rejected(app,client):
    p=seed();h=login(client,True)
    for code in ('%%{init: {"theme":"dark"}}%%\nflowchart TB\n a-->b','flowchart TB\n a-->b\n click a "javascript:alert(1)"','pie title x\n "a": 1','flowchart TB\n a["<img src=x onerror=alert(1)>"]'):
        bad=copy.deepcopy(VISUAL);bad['steps'][0]['diagram']['code']=code
        r=save(client,h,entry(client,p,bad))
        assert r.json['saved']==0 and 'diagram' in r.json['papers'][0]['error'],code
    assert AISolution.query.count()==0

def test_validate_limits():
    assert validate(VISUAL)['steps'][0]['title']=='Step 1 — Expand S'
    for broken in ({**VISUAL,'renderer':'svg'},{**VISUAL,'steps':[]},{**VISUAL,'steps':VISUAL['steps']*8},{**VISUAL,'legend':[{'label':'x','color':'red'}]}):
        try:validate(broken)
        except VisualError:continue
        raise AssertionError(broken)
    html=copy.deepcopy(VISUAL);html['steps'][0]['text']='<b>bold</b>'
    try:validate(html)
    except VisualError:pass
    else:raise AssertionError('HTML text accepted')

def test_spa_csp_allows_lazy_mermaid_only_from_jsdelivr(app,client):
    r=client.get('/')
    policy=r.headers['Content-Security-Policy']
    assert 'https://cdn.jsdelivr.net' in policy.split('script-src')[1].split(';')[0]
    assert "'unsafe-eval'" not in policy

def test_r2_upload_signed_url_and_cleanup(app,client):
    from test_storage_r2 import MemoryR2
    deleted=[]
    class Fake(MemoryR2):
        def delete_object(self,Bucket,Key):deleted.append(Key);self.objects.pop(Key,None)
    app.config.update(STORAGE_BACKEND='r2',R2_ENDPOINT_URL='https://test.r2.cloudflarestorage.com',R2_ACCESS_KEY_ID='k',R2_SECRET_ACCESS_KEY='s',R2_BUCKET_NAME='test',R2_PDF_BUCKET_NAME='test',R2_IMAGE_BUCKET_NAME='test',R2_PREFIX='pyq')
    fake=Fake();app.extensions['_r2_client']=fake
    p=seed();h=login(client,True);assert save(client,h,entry(client,p)).json['published']==1
    first=AISolution.query.one().visual_path
    assert ('pyq/'+first) in fake.objects and fake.puts==1
    files=client.get(f'/api/papers/{p.id}/solution-visuals').json['files']
    assert files[0]['url'].startswith('https://signed.test/test/pyq/solution-visuals/') and files[0]['fallback'].endswith('.json.gz')
    changed=copy.deepcopy(VISUAL);changed['steps'][0]['title']='Step 1 — Changed'
    save(client,h,entry(client,p,changed),replace=True)
    assert deleted==['pyq/'+first] and len(fake.objects)==1
