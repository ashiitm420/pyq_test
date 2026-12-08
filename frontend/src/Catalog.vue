<script setup>
import BrowseBanner from './BrowseBanner.vue';
import {readBrowse,saveBrowse,rememberPaper,paperReturn} from './browseState';
import BusyFeedback from './BusyFeedback.vue';
import QuizRecap from './QuizRecap.vue';
import SupportButton from './SupportButton.vue';
import PaperProgress from './PaperProgress.vue';import SolutionBadge from './SolutionBadge.vue';import LoadingState from './LoadingState.vue';
import {ref,onMounted,onUnmounted,nextTick,defineAsyncComponent} from 'vue';import {schedulePrefetch} from './prefetch';import {ArrowUpRight,Search,FileText,BookOpen,CheckCircle2,ChevronRight,Filter} from 'lucide-vue-next';
import {api,session,go,loadHome} from './api';import {useWide} from './wideScreen';import {plural} from './utils';
const props=defineProps({route:String});const stats=ref({}),courses=ref([]),course=ref(null),paper=ref(null),papers=ref([]),meta=ref({levels:[]}),q=ref(''),level=ref(''),sort=ref('name'),exam=ref(''),year=ref(''),term=ref(''),page=ref(1),total=ref(0),error=ref(''),loading=ref(true),topics=ref([]),timedMinutes=ref(90);
const starting=ref('');const wide=useWide();
let active=true,prefetchStarted=false,cancelPrefetch=()=>{};
function prepareExam(){if(prefetchStarted||!paper.value?.practice_available)return;prefetchStarted=true;cancelPrefetch=schedulePrefetch(()=>import('./Exam.vue'));}
onUnmounted(()=>{active=false;cancelPrefetch()});
const FeaturedStudy=defineAsyncComponent(()=>import('./FeaturedStudy.vue'));
const isCourse=props.route.startsWith('/course/'),isPaper=props.route.startsWith('/paper/');
const restored=readBrowse(props.route);if(isCourse){exam.value=restored.exam||'';term.value=restored.term||'';year.value=restored.year||'';page.value=restored.page||1;}
async function load(){if(isCourse)saveBrowse(props.route,{exam:exam.value,term:term.value,year:year.value,page:page.value});loading.value=true;try{if(isCourse){const d=await api('/papers?'+new URLSearchParams({course_id:course.value.id,exam:exam.value,year:year.value,term_id:term.value,page:page.value,limit:16}));papers.value=d.items;total.value=d.total}else if(!isPaper){const d=await api('/courses?'+new URLSearchParams({q:q.value,level:level.value,sort:sort.value,page:page.value,limit:12}));courses.value=d.items;total.value=d.total}}catch(e){error.value=e.message}finally{loading.value=false}}
async function filter(){page.value=1;await load()}
onMounted(async()=>{try{
 if(isPaper){const id=props.route.split('/')[2];paper.value=await api('/papers/'+id);loading.value=false;return}
 if(isCourse){const cid=props.route.split('/')[2];course.value={id:Number(cid)};
 // Optional topics must not block the primary paper list or turn its success
 // into a page-wide error. Load only after the visible catalog is ready.
 const [cData,mData]=await Promise.all([api('/courses/'+cid),api('/metadata'),load()]);course.value=cData;meta.value=mData;
 void api('/courses/'+cid+'/topics').then(d=>{if(active)topics.value=d}).catch(()=>{});return}
 const home=await loadHome();stats.value=home.stats;meta.value=home.meta;if(!q.value&&!level.value&&sort.value==='name'&&page.value===1&&Array.isArray(home.courses)){courses.value=home.courses.slice(0,12);total.value=home.courses.length}loading.value=false;
}catch(e){error.value=e.message;loading.value=false}});
async function start(mode){if(starting.value)return;starting.value=mode;error.value='';await nextTick();try{const a=await api('/attempts',{method:'POST',body:{paper_id:paper.value.id,mode,duration_seconds:Number(timedMinutes.value)*60}});go('/attempt/'+a.id)}catch(e){error.value=e.message}finally{starting.value=''}}
async function topicStart(topic){if(starting.value)return;starting.value='topic';error.value='';try{const a=await api('/attempts',{method:'POST',body:{collection:'topic',course_id:course.value.id,topic,mode:'practice'}});go('/attempt/'+a.id)}catch(e){error.value=e.message}finally{starting.value=''}}
</script>
<template>
<div v-if="loading" class="request-feedback"><BusyFeedback label="Loading library…"/></div>
<div v-if="error" class="alert alert-danger" role="alert">{{error}}</div>
<template v-if="!isCourse&&!isPaper"><div class="eyebrow">THE PAPER LIBRARY</div><div class="section-row intro"><div><h1>Practice with purpose.</h1><p>Find your course. Choose a paper. Make every attempt count.</p></div><SupportButton class="hero-support"/></div>
<nav class="exam-type-cards oppe-home-cards" aria-label="Choose exam type"><a v-for="name in ['Quiz 1','Quiz 2','End Term']" :href="'/exam/'+encodeURIComponent(name)" class="exam-type-card"><strong>{{name}}</strong><span>{{stats.exam_papers?.[name]??0}} {{(stats.exam_papers?.[name]??0)===1?'paper':'papers'}} available →</span></a><a href="https://oppe.rangalabs.cloud/" target="_blank" rel="noopener noreferrer" class="exam-type-card oppe-card"><strong>OPPE Practice</strong><span>Coding practice · opens in new tab ↗</span></a><a v-if="session.customExamBeta||session.user?.role==='ADMIN'" href="/custom-exam" class="exam-type-card custom-exam-highlight"><strong>Create my exam</strong><span>Combine up to 4 papers · {{session.customExamBeta ? 'Beta' : 'Admin test'}} →</span></a></nav><BrowseBanner/><FeaturedStudy/><div class="stats-row"><div><span class="stat-icon"><BookOpen :size="21"/></span><strong>{{stats.courses??'—'}}</strong><span>Courses</span></div><div><span class="stat-icon"><FileText :size="21"/></span><strong>{{stats.papers??'—'}}</strong><span>Papers</span></div><div><span class="stat-icon green"><CheckCircle2 :size="21"/></span><strong>{{stats.questions??'—'}}</strong><span>Available questions</span></div></div>
</template>
<template v-if="isCourse&&course"><a class="breadcrumb-link" href="/">Library <ChevronRight :size="14"/> {{course.code}}</a><div class="eyebrow mt-4">{{course.level?.replaceAll('_',' ')}} · {{course.code}}</div><h1>{{course.name}}</h1><BrowseBanner/><p class="muted">{{plural(course.paper_count,'paper')}} · {{plural(course.question_count,'available question')}}</p><div class="category-row"><button class="category" :class="{selected:exam===''}" @click="exam='';filter()"><strong>All papers</strong><span>{{course.paper_count}}</span></button><button v-for="(n,e) in course.exams" class="category" :class="{selected:exam===e}" @click="exam=e;filter()"><strong>{{e}}</strong><span>{{plural(n,'paper')}}</span></button></div><div class="section-row"><h2>{{exam||'Available papers'}}</h2><select class="form-select year-filter" v-model="term" @change="filter" aria-label="Select term and year"><option value="">All terms / years</option><option v-for="t in meta.terms" :value="t.id">{{t.name}}</option></select></div><div v-for="p in papers" class="paper-row panel solution-card"><span class="paper-icon"><FileText/></span><SolutionBadge :coverage="p.solution_coverage"/><div class="paper-info"><span class="eyebrow">{{p.exam}} · {{p.term}} {{p.session?'· '+p.session:''}}</span><h3>{{p.name}}</h3><PaperProgress :progress="p.progress"/><span class="muted small">{{p.question_count?plural(p.question_count,'available question'):'Questions not imported yet.'}}</span></div><span class="status" :class="{ready:p.practice_available}">{{p.practice_available?'Practice available':'Source catalog'}}</span><a :href="'/paper/'+p.id" @click="rememberPaper(p.id,props.route)" class="btn btn-outline-primary">{{p.practice_available?(p.progress?.attempted?'Retake Test':'Take Test'):'Open paper'}} <ChevronRight :size="16"/></a></div><div v-if="!papers.length&&!loading" class="empty panel"><h3>No papers in this selection</h3><p>Only available catalog entries are shown.</p></div><div v-if="topics.length" class="panel mt-4"><h2>Practice by topic</h2><button v-for="t in topics" class="btn btn-light me-2" @click="topicStart(t.topic)" :disabled="!!starting">{{t.topic}} · {{t.count}}</button></div></template>
<template v-if="isPaper&&paper"><nav class="breadcrumb-link" aria-label="Breadcrumb"><a href="/">Home</a> <ChevronRight :size="14"/> <a :href="paperReturn(paper.id,'/course/'+paper.course_id)">{{paper.course}}</a> <ChevronRight :size="14"/> <span aria-current="page">{{paper.exam}} · {{paper.term}}</span></nav><div class="paper-detail panel"><div class="browse-head"><div><span class="eyebrow">{{paper.term}} · {{paper.exam}} {{paper.session?'· '+paper.session:''}}</span><h1>{{paper.course}}</h1><PaperProgress :progress="paper.progress"/><p class="muted">{{[paper.code,paper.session].filter(Boolean).join(' · ')}}</p></div><BrowseBanner v-if="wide" class="browse-head-ad"/></div><div class="detail-metrics"><div><strong>{{paper.question_count}}</strong>Questions</div><div><strong>{{paper.duration_seconds?Math.round(paper.duration_seconds/60)+' min':'Not specified'}}</strong>Exam duration</div><div><strong>{{paper.total_marks??paper.source_metadata?.declared_total_marks??'—'}}</strong>Total marks</div></div><p v-if="paper.total_marks!=null&&paper.source_metadata?.declared_total_marks!=null&&Number(paper.total_marks)!==Number(paper.source_metadata.declared_total_marks)" class="muted small">The original paper lists {{paper.source_metadata.declared_total_marks}} marks; {{paper.total_marks}} marks are available here because some questions could not be imported.</p><div v-if="!paper.practice_available" class="notice"><FileText :size="22"/><div><strong>Questions not imported yet.</strong><p>You can open the original source. Practice and exams become available after automatic processing.</p></div></div><p v-if="paper.status==='PARTIALLY_AVAILABLE'" class="alert alert-warning">Only the reliably extracted subset is available. This is not yet the complete original paper.</p><p v-if="paper.unknown_keys" class="muted small">{{paper.unknown_keys}} questions have no reliable source answer key and will be reported as ungraded.</p><div v-for="w in paper.warnings" class="alert alert-warning">{{w}}</div><label v-if="paper.practice_available" class="mb-3">Exam timer (minutes)<input type="number" min="1" max="480" v-model="timedMinutes" class="form-control numeric-answer"><small>Default: 90 minutes. You can change this; the source duration shown above is preserved.</small></label><div class="d-flex gap-3 flex-wrap"><button class="btn btn-primary" @pointerenter="prepareExam" @focus="prepareExam" @click="start('practice')" :disabled="!paper.practice_available||!!starting"><BusyFeedback v-if="starting==='practice'" label="Preparing practice…"/><template v-else>Start practice</template></button><button class="btn btn-outline-primary" @pointerenter="prepareExam" @focus="prepareExam" @click="start('exam')" :disabled="!paper.practice_available||!!starting"><BusyFeedback v-if="starting==='exam'" label="Preparing exam…"/><template v-else>Start exam</template></button><a v-if="paper.download_url" :href="paper.download_url" class="btn btn-light">Download source PDF</a><a v-if="paper.source_url" :href="paper.source_url" target="_blank" rel="noopener noreferrer" class="btn btn-light">View source <ArrowUpRight :size="16"/></a></div><p class="mt-3"><a :href="'/study/papers/'+paper.id">Read questions and published solutions without starting a test →</a></p><div class="mode-explainer"><div><h3>Practice mode</h3><p>Work at your pace. Check an answer after responding and bookmark questions for later.</p></div><div><h3>Exam mode</h3><p>A timed attempt with saved responses. Scores and solutions appear after submission.</p></div></div></div><BrowseBanner v-if="!wide"/></template>
<LoadingState v-if="starting" class="start-loading" description="Please wait while your questions load. Your exam will open automatically." :title="starting==='exam'?'Preparing your exam…':'Preparing your practice…'"/>
<QuizRecap v-if="!isCourse&&!isPaper&&!loading"/>
<div v-if="isCourse&&total>16" class="pagination-row"><button class="btn btn-light" :disabled="page===1" @click="page--;load()">Previous</button><span>Page {{page}} of {{Math.ceil(total/(isCourse?16:12))}}</span><button class="btn btn-light" :disabled="page*(isCourse?16:12)>=total" @click="page++;load()">Next</button></div>
</template>

<style scoped>
.hero-support{flex-shrink:0}@media(max-width:600px){.intro{align-items:flex-start;flex-direction:column;gap:16px}}

@media(min-width:1101px){.oppe-home-cards:has(a[href="/custom-exam"]){grid-template-columns:repeat(5,minmax(0,1fr))}}

@property --custom-exam-laser-angle {
  syntax: "<angle>";
  inherits: false;
  initial-value: 0deg;
}
.custom-exam-highlight {
  position: relative;
  box-shadow: inset 0 0 0 2px #ff3b46, 0 0 14px 2px #ff263f80;
}
.custom-exam-highlight::after {
  content: "";
  position: absolute;
  inset: 0;
  border-radius: inherit;
  padding: 5px;
  pointer-events: none;
  background: conic-gradient(
    from var(--custom-exam-laser-angle),
    transparent 0 65%, #ff2443 77%, #ff485a 88%, #ffd1d1 96% 99%, transparent 100%
  );
  mask: linear-gradient(#fff 0 0) content-box, linear-gradient(#fff 0 0);
  mask-composite: exclude;
  animation: custom-exam-laser 2.6s linear infinite;
}
@keyframes custom-exam-laser {
  to { --custom-exam-laser-angle: 360deg; }
}
@media (prefers-reduced-motion: reduce) {
  .custom-exam-highlight::after { animation: none; }
}
</style>
