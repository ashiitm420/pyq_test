"""Optional step-by-step solution diagrams (pyq-solutions v2 ``output.visual``).

Design goals for the free-tier deployment:

* Supabase never stores or returns diagram code. ``ai_solution`` only gains a
  short asset name and a step count, so solution reads stay the same size.
* Every imported paper's diagrams are written as ONE gzip file in R2
  (``solution-visuals/<sha256>.json.gz``, roughly 10 KB per paper). The file
  name is content-hashed, so it is immutable and safe to cache forever.
* Browsers fetch that file only when a student opens a diagram. Mermaid draws
  it in the browser; Render never renders diagrams.
* When the R2 bucket allows cross-origin GETs, browsers read the signed R2 URL
  directly (no Render bandwidth). Otherwise they fall back to a small proxy
  route that forwards the stored gzip bytes unchanged.
"""
import gzip,hashlib,json,re
from flask import Blueprint,jsonify,abort,current_app,send_file
from . import storage,limiter
from .client_ip import ip_key

bp=Blueprint('solution_visuals',__name__,url_prefix='/api')

PREFIX='solution-visuals/'
NAME_RE=re.compile(r'solution-visuals/[a-f0-9]{64}\.json\.gz')
LIMITS=dict(steps=15,legend=10,title=160,text=1500,code=20000,visual_bytes=200_000,list_keys=6,list_items=20,list_item=80,key=40,label=80)
ALLOWED_DIAGRAMS=re.compile(r'^(flowchart|graph|block-beta|stateDiagram-v2|sequenceDiagram)\b')
FORBIDDEN=[(re.compile(p,re.I),label) for p,label in (
    (r'%%\s*\{','init directive'),
    (r'\bclick\s+\w+','click statement'),
    (r'javascript:','javascript: URL'),
    (r'<\s*script','script tag'),
    (r'\bon\w+\s*=','inline event handler'),
    (r'<\s*(iframe|img|a|style|svg|object|embed|link|meta)\b','HTML tag'),
)]
COLOR=re.compile(r'#[0-9a-fA-F]{3,8}')


class VisualError(ValueError):pass


def validate(visual):
    """Return a normalised copy of ``visual`` or raise VisualError."""
    if not isinstance(visual,dict):raise VisualError('visual must be an object')
    if visual.get('type')!='stepwise':raise VisualError('visual.type must be "stepwise"')
    if visual.get('renderer')!='mermaid':raise VisualError('visual.renderer must be "mermaid"')
    if len(json.dumps(visual,ensure_ascii=False))>LIMITS['visual_bytes']:raise VisualError('visual is larger than 200 KB')
    legend=visual.get('legend',[])
    if not isinstance(legend,list) or len(legend)>LIMITS['legend']:raise VisualError('legend must be a list of at most 10 items')
    clean_legend=[]
    for n,item in enumerate(legend):
        if not isinstance(item,dict):raise VisualError(f'legend[{n}] must be an object')
        label=item.get('label');color=item.get('color');border=item.get('border',color)
        if not isinstance(label,str) or not label.strip() or len(label)>LIMITS['label']:raise VisualError(f'legend[{n}].label is invalid')
        if not isinstance(color,str) or not COLOR.fullmatch(color) or not isinstance(border,str) or not COLOR.fullmatch(border):raise VisualError(f'legend[{n}] colours must be hex values')
        clean_legend.append(dict(label=label.strip(),color=color,border=border))
    steps=visual.get('steps')
    if not isinstance(steps,list) or not 1<=len(steps)<=LIMITS['steps']:raise VisualError('steps must contain 1–15 items')
    clean_steps=[]
    for n,step in enumerate(steps):
        where=f'step {n+1}'
        if not isinstance(step,dict):raise VisualError(f'{where} must be an object')
        title=step.get('title');text=step.get('text');diagram=step.get('diagram')
        if not isinstance(title,str) or not title.strip() or len(title)>LIMITS['title']:raise VisualError(f'{where}: title must have 1–160 characters')
        if not isinstance(text,str) or not text.strip() or len(text)>LIMITS['text']:raise VisualError(f'{where}: text must have 1–1500 characters')
        if re.search(r'<\s*/?\s*[a-zA-Z]',text):raise VisualError(f'{where}: text must not contain HTML')
        if not isinstance(diagram,dict) or diagram.get('type')!='mermaid' or not isinstance(diagram.get('code'),str):raise VisualError(f'{where}: diagram must be {{"type":"mermaid","code":...}}')
        code=diagram['code'].strip()
        if not code or len(code)>LIMITS['code']:raise VisualError(f'{where}: diagram code must have 1–20000 characters')
        if not ALLOWED_DIAGRAMS.match(code):raise VisualError(f'{where}: only flowchart, block-beta, stateDiagram-v2 and sequenceDiagram are allowed')
        for pattern,label in FORBIDDEN:
            if pattern.search(code):raise VisualError(f'{where}: diagram contains a forbidden {label}')
        clean=dict(title=title.strip(),text=text.strip(),diagram=dict(type='mermaid',code=code))
        lists=step.get('lists')
        if lists is not None:
            if not isinstance(lists,dict) or len(lists)>LIMITS['list_keys']:raise VisualError(f'{where}: lists must be an object with at most 6 keys')
            clean_lists={}
            for key,values in lists.items():
                if not isinstance(key,str) or not key.strip() or len(key)>LIMITS['key']:raise VisualError(f'{where}: list name is invalid')
                if not isinstance(values,list) or len(values)>LIMITS['list_items'] or any(not isinstance(v,str) or len(v)>LIMITS['list_item'] for v in values):raise VisualError(f'{where}: list "{key}" is invalid')
                clean_lists[key.strip()]=values
            clean['lists']=clean_lists
        clean_steps.append(clean)
    return dict(type='stepwise',renderer='mermaid',legend=clean_legend,steps=clean_steps)


def pack(paper_id,entries):
    """entries: {question_id: (version, visual)} -> (asset name, gzip bytes)."""
    payload=dict(format='pyq-solution-visuals-v1',paper_id=paper_id,questions={str(qid):dict(version=v,visual=visual) for qid,(v,visual) in sorted(entries.items())})
    raw=json.dumps(payload,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()
    # mtime=0 keeps identical content byte-identical, so re-imports reuse the
    # same immutable object instead of adding R2 storage.
    data=gzip.compress(raw,compresslevel=9,mtime=0)
    return PREFIX+hashlib.sha256(data).hexdigest()+'.json.gz',data


def store(name,data):
    """Write the packed file locally and to R2 (immutable, idempotent)."""
    path=storage.local_path(name)
    if path.is_file() and path.read_bytes()==data:
        storage.publish(name)
        return name
    storage.write_asset(name,data)
    return name


def delete_unreferenced(names):
    """Remove visual files that no solution references any more."""
    from .models import AISolution,db
    names={n for n in names if isinstance(n,str) and NAME_RE.fullmatch(n)}
    if not names:return 0
    used={n for (n,) in db.session.query(AISolution.visual_path).filter(AISolution.visual_path.in_(names)).distinct()}
    removed=0
    for name in names-used:
        try:
            storage.local_path(name).unlink(missing_ok=True)
            if storage.enabled():storage.client().delete_object(**storage.object_args(name))
            removed+=1
        except Exception:
            current_app.logger.warning('solution visual cleanup skipped for one object')
    return removed


def _files_for_paper(paper_id):
    from .ai_solutions import _cached_paper_solutions
    entries=_cached_paper_solutions(paper_id)
    return sorted({e['visual_path'] for e in entries.values() if e.get('visual_path')})


@bp.get('/papers/<int:paper_id>/solution-visuals')
@limiter.limit('240 per hour', key_func=ip_key)
def visual_files(paper_id):
    """Where to download this paper's diagram files. No DB read on cache hits."""
    files=[]
    for name in _files_for_paper(paper_id):
        digest=name[len(PREFIX):-len('.json.gz')]
        item=dict(fallback=f'/api/papers/{paper_id}/solution-visual-files/{digest}.json.gz')
        if storage.enabled() and current_app.config.get('SOLUTION_VISUALS_DIRECT','1')!='0':
            try:item['url']=storage.private_asset_url(name,expires=3600)
            except storage.StorageError:pass
        files.append(item)
    response=jsonify(paper_id=paper_id,files=files)
    response.headers['Cache-Control']='private, max-age=300'
    return response


@bp.get('/papers/<int:paper_id>/solution-visual-files/<digest>.json.gz')
@limiter.limit('240 per hour', key_func=ip_key)
def visual_file(paper_id,digest):
    """Proxy fallback: forwards the stored gzip bytes without re-compressing."""
    if not re.fullmatch(r'[a-f0-9]{64}',digest):abort(404)
    name=PREFIX+digest+'.json.gz'
    # Serve only files that a current published solution of this paper uses.
    # The check reads the in-memory paper solution cache, not the database.
    if name not in _files_for_paper(paper_id):abort(404)
    try:path=storage.ensure_local(name)
    except (FileNotFoundError,storage.StorageError):abort(404)
    response=send_file(path,mimetype='application/json',conditional=True,max_age=31536000)
    response.headers['Content-Encoding']='gzip'
    response.headers['Cache-Control']='public, max-age=31536000, immutable'
    return response
