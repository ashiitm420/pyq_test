"""Admin paper-coverage matrix: which course × term × exam slot has a paper.

Admin-only and computed on demand from existing rows (a handful of light
queries), so public pages are unaffected and nothing runs in the background.
The Excel export is built in memory only when downloaded; nothing is stored.
"""
import io,re,time
from flask import Blueprint,jsonify,request,abort,send_file
from .models import db,Course,Term,ExamType,Paper,CoverageMark
from .api import require_user,body

coverage=Blueprint('coverage',__name__,url_prefix='/api/admin/coverage')

SLOTS=('Q1','Q2','FN','AN')
SLOT_LABELS={'Q1':'Quiz 1','Q2':'Quiz 2','FN':'End Term FN','AN':'End Term AN'}
EXAM_KEYS={'quiz1':'Q1','quiz2':'Q2','endterm':'ET','endtermexam':'ET','et':'ET'}
LEVEL_ORDER={'Foundation':0,'Diploma':1,'Degree':2}
TERM_MONTHS={'Jan':1,'May':5,'Sep':9}

AVAILABLE={'AVAILABLE'}
PARTIAL={'PARTIALLY_AVAILABLE','PARTIAL'}
PROCESSING={'QUEUED','PROCESSING','FETCH_QUEUED','FETCHING','VALIDATING','EXTRACTED','DETECTING_ANSWERS'}
FAILED={'EXTRACTION_FAILED','PROCESSING_FAILED','UPLOAD_FAILED','FETCH_FAILED'}
# Order matters: the best paper in a slot decides the slot's status.
RANK=['available','partial','processing','failed','link']


def exam_slot_key(name):
    return EXAM_KEYS.get(re.sub(r'[^a-z0-9]','',(name or '').lower()))


def paper_state(status):
    if status in AVAILABLE:return 'available'
    if status in PARTIAL:return 'partial'
    if status in PROCESSING:return 'processing'
    if status in FAILED:return 'failed'
    # CATALOG_ONLY and anything unexpected: the paper is known (link) but not live.
    return 'link'


def build_matrix():
    courses=db.session.query(Course.id,Course.name,Course.code,Course.level).all()
    terms=db.session.query(Term.id,Term.name,Term.year,Term.month).order_by(Term.year.desc(),Term.month.desc()).all()
    exam_slot={e.id:exam_slot_key(e.name) for e in db.session.query(ExamType.id,ExamType.name)}
    exam_ids={}
    for e in db.session.query(ExamType.id,ExamType.name).order_by(ExamType.id):
        exam_ids.setdefault(exam_slot_key(e.name),e.id)
    rows=db.session.query(Paper.id,Paper.course_id,Paper.term_id,Paper.exam_type_id,Paper.session,Paper.status,
                          Paper.canonical_paper_id,Paper.name).filter(Paper.status!='ARCHIVED').all()
    status_by_id={r.id:r.status for r in rows}
    marks={(m.course_id,m.term_id,m.slot) for m in db.session.query(CoverageMark.course_id,CoverageMark.term_id,CoverageMark.slot)}

    cells={}
    unsessioned={}
    for r in rows:
        key=exam_slot.get(r.exam_type_id)
        if not key:continue
        status=status_by_id.get(r.canonical_paper_id,r.status) if r.canonical_paper_id else r.status
        item={'id':r.id,'name':r.name,'status':status,'state':paper_state(status)}
        if key=='ET':
            session=(r.session or '').upper()
            if session in ('FN','AN'):slot=session
            else:
                unsessioned.setdefault((r.course_id,r.term_id),[]).append(item);continue
        else:slot=key
        cells.setdefault((r.course_id,r.term_id,slot),[]).append(item)
    # End Term papers without FN/AN fill the first empty session and are flagged.
    for (course_id,term_id),items in unsessioned.items():
        for item in items:
            item['session_unset']=True
            slot='FN' if (course_id,term_id,'FN') not in cells else 'AN'
            cells.setdefault((course_id,term_id,slot),[]).append(item)

    out=[]
    for (course_id,term_id,slot),items in cells.items():
        state=min((i['state'] for i in items),key=RANK.index)
        out.append({'c':course_id,'t':term_id,'s':slot,'state':state,'papers':items})
    for course_id,term_id,slot in marks:
        if (course_id,term_id,slot) not in cells:
            out.append({'c':course_id,'t':term_id,'s':slot,'state':'not_offered','papers':[]})

    course_list=sorted(({'id':c.id,'name':c.name,'code':c.code or '','level':c.level or 'Degree'} for c in courses),
                       key=lambda c:(LEVEL_ORDER.get(c['level'],3),c['name'].casefold()))
    return {'slots':[{'key':s,'label':SLOT_LABELS[s]} for s in SLOTS],
            'terms':[{'id':t.id,'name':t.name,'year':t.year,'month':t.month} for t in terms],
            'courses':course_list,'cells':out,
            'exam_type_ids':{'Q1':exam_ids.get('Q1'),'Q2':exam_ids.get('Q2'),'ET':exam_ids.get('ET')}}


@coverage.get('')
@require_user(True)
def matrix():
    response=jsonify(build_matrix())
    response.headers['Cache-Control']='no-store'
    return response


@coverage.post('/mark')
@require_user(True)
def mark():
    """Mark or unmark slots as 'not offered'. A slot that has papers always shows the papers."""
    b=body()
    course=db.get_or_404(Course,b.get('course_id'));term=db.get_or_404(Term,b.get('term_id'))
    slots=b.get('slots')
    if not isinstance(slots,list) or not slots or any(s not in SLOTS for s in slots):
        abort(400,description='slots must be a list of Q1, Q2, FN, AN')
    not_offered=b.get('not_offered')
    if type(not_offered) is not bool:abort(400,description='not_offered must be true or false')
    changed=0
    for slot in dict.fromkeys(slots):
        existing=db.session.get(CoverageMark,(course.id,term.id,slot))
        if not_offered and not existing:
            db.session.add(CoverageMark(course_id=course.id,term_id=term.id,slot=slot,created_at=time.time()));changed+=1
        elif not not_offered and existing:
            db.session.delete(existing);changed+=1
    db.session.commit()
    return jsonify(changed=changed)


@coverage.post('/term')
@require_user(True)
def add_term():
    """Add a term named like the catalog workbook sheets (Jan/May/Sep YYYY)."""
    b=body()
    month=str(b.get('month',''))
    try:year=int(b.get('year'))
    except (TypeError,ValueError):abort(400,description='Year must be a number')
    if month not in TERM_MONTHS or not 2015<=year<=2100:abort(400,description='Choose Jan, May or Sep and a valid year')
    name=f'{month} {year}'
    existing=Term.query.filter_by(name=name).first()
    if existing:return jsonify(id=existing.id,name=name,created=False)
    term=Term(name=name,year=year,month=TERM_MONTHS[month]);db.session.add(term);db.session.commit()
    return jsonify(id=term.id,name=name,created=True),201


STATE_TEXT={'available':'Available','partial':'Partial','processing':'Processing','failed':'Failed',
            'link':'Link only','not_offered':'Not offered','missing':'Missing'}
STATE_FILL={'available':'BBF7D0','partial':'D9F99D','processing':'FEF08A','failed':'FECACA',
            'link':'BFDBFE','not_offered':'E5E7EB','missing':'FCA5A5'}


@coverage.get('/export.xlsx')
@require_user(True)
def export():
    import openpyxl
    from openpyxl.styles import PatternFill,Font,Alignment,Border,Side
    from openpyxl.utils import get_column_letter
    data=build_matrix()
    level=request.args.get('level') or None
    courses=[c for c in data['courses'] if not level or c['level']==level]
    terms=data['terms']
    wanted=request.args.get('terms')
    if wanted:
        ids={int(x) for x in wanted.split(',') if x.strip().isdigit()}
        terms=[t for t in terms if t['id'] in ids]
    cells={(x['c'],x['t'],x['s']):x for x in data['cells']}
    state=lambda c,t,s:cells.get((c,t,s),{}).get('state','missing')

    wb=openpyxl.Workbook();ws=wb.active;ws.title='Coverage'
    bold=Font(bold=True);center=Alignment(horizontal='center',vertical='center',wrap_text=True)
    thin=Side(style='thin',color='D1D5DB');box=Border(left=thin,right=thin,top=thin,bottom=thin)
    head=PatternFill('solid',fgColor='1F2937');headfont=Font(bold=True,color='FFFFFF')
    for col,label in enumerate(('Level','Code','Course'),1):
        ws.cell(row=1,column=col,value=label);ws.merge_cells(start_row=1,start_column=col,end_row=2,end_column=col)
    col=4
    for t in terms:
        ws.cell(row=1,column=col,value=t['name']);ws.merge_cells(start_row=1,start_column=col,end_row=1,end_column=col+3)
        for i,s in enumerate(SLOTS):ws.cell(row=2,column=col+i,value={'Q1':'Q1','Q2':'Q2','FN':'ET FN','AN':'ET AN'}[s])
        col+=4
    for row in ws.iter_rows(min_row=1,max_row=2,max_col=col-1):
        for cell in row:cell.font=headfont;cell.fill=head;cell.alignment=center;cell.border=box
    fills={k:PatternFill('solid',fgColor=v) for k,v in STATE_FILL.items()}
    missing_rows=[]
    for r,c in enumerate(courses,3):
        ws.cell(row=r,column=1,value=c['level']);ws.cell(row=r,column=2,value=c['code']);ws.cell(row=r,column=3,value=c['name'])
        col=4
        for t in terms:
            for s in SLOTS:
                st=state(c['id'],t['id'],s)
                cell=ws.cell(row=r,column=col,value=STATE_TEXT[st]);cell.fill=fills[st];cell.alignment=center;cell.border=box
                if st=='missing':missing_rows.append((c['level'],c['code'],c['name'],t['name'],SLOT_LABELS[s]))
                col+=1
    ws.column_dimensions['A'].width=12;ws.column_dimensions['B'].width=12;ws.column_dimensions['C'].width=42
    for i in range(4,col):ws.column_dimensions[get_column_letter(i)].width=11
    ws.freeze_panes='D3'

    summary=wb.create_sheet('Summary')
    summary.append(['Term','Slots tracked','Available','Partial','Processing / failed / link only','Not offered','Missing'])
    for t in terms:
        counts={k:0 for k in STATE_TEXT}
        for c in courses:
            for s in SLOTS:counts[state(c['id'],t['id'],s)]+=1
        summary.append([t['name'],len(courses)*4-counts['not_offered'],counts['available'],counts['partial'],
                        counts['processing']+counts['failed']+counts['link'],counts['not_offered'],counts['missing']])
    for cell in summary[1]:cell.font=bold
    summary.column_dimensions['A'].width=14
    for letter in 'BCDEFG':summary.column_dimensions[letter].width=16

    miss=wb.create_sheet('Missing')
    miss.append(['Level','Code','Course','Term','Exam'])
    for row in missing_rows:miss.append(list(row))
    for cell in miss[1]:cell.font=bold
    miss.column_dimensions['C'].width=42;miss.column_dimensions['D'].width=12;miss.column_dimensions['E'].width=14
    miss.auto_filter.ref=f'A1:E{max(1,len(missing_rows)+1)}'

    legend=wb.create_sheet('Legend')
    for k,v in STATE_TEXT.items():
        legend.append([v]);legend.cell(row=legend.max_row,column=1).fill=fills[k]
    legend.column_dimensions['A'].width=16

    out=io.BytesIO();wb.save(out);out.seek(0)
    name='paper-coverage'+('-'+level.lower() if level else '')+'.xlsx'
    response=send_file(out,mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',as_attachment=True,download_name=name)
    response.headers['Cache-Control']='no-store'
    return response
