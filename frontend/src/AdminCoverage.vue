<script setup>
// Admin paper-coverage matrix: course × term × (Quiz 1, Quiz 2, End Term FN/AN).
// Loaded lazily inside the admin chunk; one request per open/refresh.
import {computed,nextTick,onMounted,ref} from 'vue';
import {api} from './api';
import BusyFeedback from './BusyFeedback.vue';
const emit=defineEmits(['upload','navigate']);

const data=ref(null),busy=ref(false),error=ref(''),notice=ref('');
const level=ref(''),termCount=ref(4),search=ref(''),onlyGaps=ref(false),selected=ref(null);
const detailEl=ref(null);
const newTerm=ref({month:'Jan',year:new Date().getFullYear()+1});
const STATES={
  available:{icon:'✓',label:'Available'},partial:{icon:'◐',label:'Partially available'},
  processing:{icon:'⏳',label:'Processing'},failed:{icon:'!',label:'Processing failed'},
  link:{icon:'🔗',label:'Link only (not processed yet)'},not_offered:{icon:'—',label:'Not offered'},
  missing:{icon:'✗',label:'Missing'},
};
const SLOT_SHORT={Q1:'Q1',Q2:'Q2',FN:'FN',AN:'AN'};

async function run(fn){if(busy.value)return;busy.value=true;error.value='';try{await fn()}catch(e){error.value=e.message}finally{busy.value=false}}
async function load(){data.value=await api('/admin/coverage')}
onMounted(()=>run(load));

const cellMap=computed(()=>{const m=new Map();for(const c of data.value?.cells||[])m.set(c.c+':'+c.t+':'+c.s,c);return m});
const cell=(c,t,s)=>cellMap.value.get(c+':'+t+':'+s)||{state:'missing',papers:[]};
const terms=computed(()=>{const all=data.value?.terms||[];return termCount.value?all.slice(0,termCount.value):all});
const slots=computed(()=>data.value?.slots||[]);
const courses=computed(()=>{
  const q=search.value.trim().toLowerCase();
  return (data.value?.courses||[]).filter(c=>(!level.value||c.level===level.value)&&(!q||c.name.toLowerCase().includes(q)||c.code.toLowerCase().includes(q))
    &&(!onlyGaps.value||terms.value.some(t=>slots.value.some(s=>cell(c.id,t.id,s.key).state==='missing'))));
});
const levels=computed(()=>[...new Set((data.value?.courses||[]).map(c=>c.level))]);
const summary=computed(()=>terms.value.map(t=>{
  const pool=(data.value?.courses||[]).filter(c=>!level.value||c.level===level.value);
  let available=0,missing=0,tracked=0,other=0;
  for(const c of pool)for(const s of slots.value){const st=cell(c.id,t.id,s.key).state;if(st==='not_offered')continue;tracked++;if(st==='available'||st==='partial')available++;else if(st==='missing')missing++;else other++}
  return {term:t,available,missing,tracked,other};
}));
const exportUrl=computed(()=>'/api/admin/coverage/export.xlsx?'+new URLSearchParams({...(level.value?{level:level.value}:{}),...(termCount.value?{terms:terms.value.map(t=>t.id).join(',')}:{})}));

function pick(course,term,slot){const c=cell(course.id,term.id,slot.key);selected.value={course,term,slot,...c};notice.value='';void nextTick(()=>detailEl.value?.scrollIntoView?.({block:'nearest',behavior:'smooth'}))}
const selectedMissingSlots=computed(()=>{const s=selected.value;if(!s)return [];return slots.value.map(x=>x.key).filter(k=>cell(s.course.id,s.term.id,k).state==='missing')});
async function mark(slotKeys,notOffered){
  const s=selected.value;
  await run(async()=>{await api('/admin/coverage/mark',{method:'POST',body:{course_id:s.course.id,term_id:s.term.id,slots:slotKeys,not_offered:notOffered}});await load();pick(s.course,s.term,s.slot);notice.value=notOffered?'Marked not offered.':'Mark removed.'});
}
function uploadHere(){
  const s=selected.value,ids=data.value.exam_type_ids;
  const exam=s.slot.key==='Q1'?ids.Q1:s.slot.key==='Q2'?ids.Q2:ids.ET;
  if(!exam){error.value='Exam type "'+(s.slot.key.startsWith('Q')?'Quiz '+s.slot.key[1]:'End Term')+'" does not exist yet. Add it first.';return}
  emit('upload',{course_id:s.course.id,term_id:s.term.id,exam_type_id:exam,session:['FN','AN'].includes(s.slot.key)?s.slot.key:''});
}
async function addTerm(){await run(async()=>{const r=await api('/admin/coverage/term',{method:'POST',body:newTerm.value});await load();notice.value=r.created?r.name+' added.':r.name+' already exists.'})}
</script>

<template>
<section class="panel mb-3 cov-toolbar">
  <div class="cov-filters">
    <label>Level<select class="form-select" v-model="level"><option value="">All levels</option><option v-for="l in levels" :key="l" :value="l">{{l}}</option></select></label>
    <label>Terms<select class="form-select" v-model.number="termCount"><option :value="4">Latest 4</option><option :value="8">Latest 8</option><option :value="0">All</option></select></label>
    <label>Course<input class="form-control" v-model="search" placeholder="Search name or code"></label>
    <label class="cov-check"><input type="checkbox" v-model="onlyGaps"> Only courses with missing papers</label>
  </div>
  <div class="cov-actions">
    <a class="btn btn-primary" :href="exportUrl">Download Excel</a>
    <button class="btn btn-light" :disabled="busy" @click="run(load)">Refresh</button>
    <details class="cov-term"><summary class="btn btn-light">Add term</summary>
      <form @submit.prevent="addTerm" class="cov-term-form">
        <select class="form-select" v-model="newTerm.month" aria-label="Month"><option>Jan</option><option>May</option><option>Sep</option></select>
        <input class="form-control" type="number" min="2015" max="2100" v-model.number="newTerm.year" aria-label="Year">
        <button class="btn btn-primary" :disabled="busy">Add</button>
      </form>
    </details>
  </div>
  <p class="muted small mb-0">Uploading papers here, in <em>Upload PDFs</em> or through the <em>Catalog Sync</em> Excel updates this table automatically. "Download Excel" always gives the current state.</p>
</section>
<p v-if="error" class="alert alert-danger" role="alert">{{error}}</p>
<p v-if="notice" class="alert alert-success">{{notice}}</p>
<div v-if="!data" class="panel"><BusyFeedback label="Loading coverage…"/></div>
<template v-else>
  <div class="cov-summary">
    <div v-for="s in summary" :key="s.term.id" class="panel cov-sum">
      <strong>{{s.term.name}}</strong>
      <span>{{s.available}} / {{s.tracked}} available</span>
      <span class="cov-miss">{{s.missing}} missing</span>
      <small v-if="s.other" class="muted">{{s.other}} processing / link only / failed</small>
    </div>
  </div>
  <div class="cov-legend">
    <span v-for="(v,k) in STATES" :key="'t'+k" class="cov-legend-item"><i class="cov-dot" :class="'st-'+k"></i>{{v.label}}</span>
  </div>
  <section v-if="selected" ref="detailEl" class="panel cov-detail" aria-live="polite">
    <div class="section-row"><div><span class="eyebrow">{{selected.term.name}} · {{selected.slot.label}}</span><h3 class="mb-1">{{selected.course.name}} <small class="muted">{{selected.course.code}}</small></h3><span class="cov-state" :class="'st-'+selected.state">{{STATES[selected.state].icon}} {{STATES[selected.state].label}}</span></div><button class="btn btn-light" @click="selected=null">Close</button></div>
    <ul v-if="selected.papers.length" class="cov-papers">
      <li v-for="p in selected.papers" :key="p.id">
        <strong>{{p.name}}</strong> <span class="status">{{p.status}}</span>
        <em v-if="p.session_unset" class="cov-warn">FN/AN not set — set the session in Papers</em>
        <a v-if="p.state==='available'||p.state==='partial'" :href="'/paper/'+p.id" target="_blank" rel="noopener">Open ↗</a>
      </li>
    </ul>
    <div class="d-flex gap-2 flex-wrap mt-2">
      <template v-if="selected.state==='missing'">
        <button class="btn btn-primary" @click="uploadHere">Upload PDF for this slot</button>
        <button class="btn btn-light" :disabled="busy" @click="mark([selected.slot.key],true)">Mark not offered</button>
        <button v-if="selectedMissingSlots.length>1" class="btn btn-light" :disabled="busy" @click="mark(selectedMissingSlots,true)">Mark whole term not offered ({{selectedMissingSlots.length}} slots)</button>
      </template>
      <button v-else-if="selected.state==='not_offered'" class="btn btn-light" :disabled="busy" @click="mark([selected.slot.key],false)">Undo “not offered”</button>
      <template v-else>
        <button v-if="selected.state==='failed'||selected.state==='processing'" class="btn btn-light" @click="emit('navigate','Processing')">Open Processing</button>
        <button class="btn btn-light" @click="emit('navigate','Papers')">Open Papers</button>
        <button class="btn btn-outline-primary" @click="uploadHere">Upload another PDF</button>
      </template>
    </div>
  </section>
  <div class="cov-wrap panel">
    <table class="cov-table">
      <thead>
        <tr><th rowspan="2" class="cov-course">Course</th><th v-for="t in terms" :key="t.id" :colspan="slots.length" class="cov-term-head">{{t.name}}</th></tr>
        <tr><template v-for="t in terms" :key="'s'+t.id"><th v-for="s in slots" :key="s.key" class="cov-slot-head" :title="s.label">{{SLOT_SHORT[s.key]}}</th></template></tr>
      </thead>
      <tbody>
        <tr v-for="c in courses" :key="c.id">
          <th class="cov-course" scope="row"><span>{{c.name}}</span><small>{{c.code}} · {{c.level}}</small></th>
          <template v-for="t in terms" :key="c.id+'-'+t.id">
            <td v-for="s in slots" :key="s.key" :class="{'cov-first':s.key==='Q1'}">
              <button type="button" class="cov-cell" :class="['st-'+cell(c.id,t.id,s.key).state,{active:selected&&selected.course.id===c.id&&selected.term.id===t.id&&selected.slot.key===s.key}]"
                :title="c.name+' · '+t.name+' · '+s.label+': '+STATES[cell(c.id,t.id,s.key).state].label" :aria-label="c.name+' '+t.name+' '+s.label+' '+STATES[cell(c.id,t.id,s.key).state].label"
                @click="pick(c,t,s)">{{STATES[cell(c.id,t.id,s.key).state].icon}}</button>
            </td>
          </template>
        </tr>
      </tbody>
    </table>
    <p v-if="!courses.length" class="empty">No courses match these filters.</p>
  </div>
</template>
</template>

<style scoped>
.cov-toolbar{display:flex;flex-direction:column;gap:12px}
.cov-filters{display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end}
.cov-filters label{display:flex;flex-direction:column;font-size:.82rem;gap:4px;min-width:160px}
.cov-filters .cov-check{flex-direction:row;align-items:center;gap:6px;min-width:0}
.cov-actions{display:flex;flex-wrap:wrap;gap:8px;align-items:flex-start}
.cov-term summary{list-style:none;cursor:pointer}
.cov-term summary::-webkit-details-marker{display:none}
.cov-term-form{display:flex;gap:6px;margin-top:6px}
.cov-term-form .form-select{width:90px}.cov-term-form .form-control{width:100px}
.cov-summary{display:flex;gap:10px;overflow-x:auto;margin-bottom:10px}
.cov-sum{display:flex;flex-direction:column;min-width:170px;padding:10px 14px;margin:0}
.cov-miss{color:var(--adm-red);font-weight:600}
.cov-legend{display:flex;flex-wrap:wrap;gap:12px;margin:0 0 10px;font-size:.8rem;color:var(--adm-muted)}
.cov-legend-item{display:inline-flex;align-items:center;gap:6px}
.cov-dot{width:12px;height:12px;border-radius:3px;display:inline-block;border:1px solid var(--adm-border-strong)}
.cov-wrap{overflow:auto;max-height:70vh;padding:0}
.cov-table{border-collapse:separate;border-spacing:0;font-size:.8rem;min-width:100%}
.cov-table th,.cov-table td{border-bottom:1px solid var(--adm-border);padding:3px;text-align:center;background:var(--adm-surface)}
.cov-table thead th{position:sticky;z-index:2;background:var(--adm-surface-2);font-weight:650}
.cov-table thead tr:first-child th{top:0}
.cov-table thead tr:nth-child(2) th{top:29px}
.cov-term-head{border-left:2px solid var(--adm-border-strong);white-space:nowrap;padding:6px 8px}
.cov-slot-head{color:var(--adm-muted);font-size:.72rem}
.cov-table thead tr:nth-child(2) th:nth-child(4n+1),.cov-first{border-left:2px solid var(--adm-border-strong)}
.cov-course{position:sticky;left:0;z-index:1;text-align:left!important;min-width:220px;max-width:280px;padding:4px 10px!important}
thead .cov-course{z-index:3}
.cov-course span{display:block;font-weight:600;line-height:1.2}
.cov-course small{color:var(--adm-muted);font-weight:400}
.cov-cell{width:30px;height:26px;border-radius:6px;border:1px solid transparent;font-size:.8rem;line-height:1;cursor:pointer;padding:0}
.cov-cell.active{outline:2px solid var(--adm-primary);outline-offset:1px}
.st-available{background:#bbf7d0;color:#166534}
.st-partial{background:#d9f99d;color:#3f6212}
.st-processing{background:#fef08a;color:#854d0e}
.st-failed{background:#fecaca;color:#991b1b;font-weight:700}
.st-link{background:#bfdbfe;color:#1e40af}
.st-not_offered{background:#e5e7eb;color:#6b7280}
.st-missing{background:#fff;color:#dc2626;border-color:#fca5a5;font-weight:700}
.cov-detail{border-left:4px solid var(--adm-primary)}
.cov-state{display:inline-block;padding:2px 8px;border-radius:6px;font-size:.8rem}
.cov-papers{margin:10px 0 0;padding-left:18px}
.cov-papers li{margin:4px 0}
.cov-papers a{margin-left:8px}
.cov-warn{color:var(--adm-amber);margin-left:8px;font-size:.8rem}
</style>
