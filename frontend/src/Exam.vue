<script setup>
import './examMobile.css';
import {createPaperInsights} from './paperInsights';
import {offerExamSupport} from './examSupport';
import {practiceFeedback} from './practiceFeedback';
import {displayExamTitle} from './displayTitle';
import BusyFeedback from './BusyFeedback.vue';
import ComprehensionLayout from './ComprehensionLayout.vue';
import {ref,reactive,onMounted,onUnmounted,computed,nextTick,defineAsyncComponent,watch} from 'vue';import {Clock,Bookmark,ChevronLeft,ChevronRight,Flag,Check,WifiOff,BookOpen,NotebookPen,Calculator,MoreVertical,LayoutGrid,Maximize,Minimize,ChevronDown,X,PenLine} from 'lucide-vue-next';
import SavedAISolution from './SavedAISolution.vue';
const SolutionVisual=defineAsyncComponent(()=>import('./SolutionVisual.vue'));
import ReportFormat from './ReportFormat.vue';import LoadingState from './LoadingState.vue';
import {api,go,session} from './api';import {clock,paletteLabel,answerText} from './utils';import MathText from './MathText.vue';import QuestionContent from './QuestionContent.vue';import AnswerValue from './AnswerValue.vue';const ScratchBoard=defineAsyncComponent(()=>import('./ScratchBoard.vue'));const DrawLayer=defineAsyncComponent(()=>import('./DrawLayer.vue'));import {storageKey as drawStorageKey,loadInk,notedIds} from './drawInk.js';const TcsCalculator=defineAsyncComponent(()=>import('./TcsCalculator.vue'));
const props=defineProps({id:Number});const attempt=ref(null),item=ref(null),index=ref(0),value=ref(null),error=ref(''),saving=ref(false),feedback=ref(null),confirm=ref(false),showPalette=ref(false),seconds=ref(null),saved=ref('All responses saved'),pending=ref(null);
const navigating=ref(false),switching=ref(false),instructions=ref(false),submitting=ref(false),scratchOpen=ref(false),calculatorOpen=ref(false),natInput=ref(null),feedbackPanel=ref(null);
const reportQuestion=ref(null),reportNotice=ref('');
const drawOn=ref(false),questionPanel=ref(null),drawKey=drawStorageKey(props.id);
function toggleDraw(){drawOn.value=!drawOn.value}
const exportingNotes=ref(false);
// One request, only when the student asks: the annotated questions as a printable PDF.
async function exportNotes(){
 if(exportingNotes.value)return;
 const ink=loadInk(drawKey);
 if(!notedIds(ink).length){error.value='Draw on a question first; the PDF contains only the questions you annotated.';return}
 exportingNotes.value=true;error.value='';
 try{
  const [data,{printNotes}]=await Promise.all([api('/attempts/'+props.id+'/questions'),import('./printNotes.js')]);
  const curId=current.value?.question_id;
  const items=(data.items||[]).map(i=>({question:i.question,answer:i.question.id===curId?value.value:i.answer,showCorrect:false}));
  await printNotes({title:displayExamTitle(attempt.value?.title||''),subtitle:'Notes exported during the '+(attempt.value?.mode==='exam'?'exam':'practice session'),items,ink});
 }catch(e){error.value=e.message||'Could not prepare the PDF.'}
 finally{exportingNotes.value=false}
}
const mobileMedia=window.matchMedia?.('(max-width: 760px)');
const desktopPaletteHidden=ref(false);
const isMobile=ref(mobileMedia?.matches??false),mobileTools=ref(false),mobileToolsPanel=ref(null),palettePanel=ref(null),mobileSession=ref(null),fullscreen=ref(Boolean(document.fullscreenElement));
let mobilePreviousFocus=null;
function mobileBreakpoint(e){isMobile.value=e.matches;mobileTools.value=false;showPalette.value=false}
watch(index,async()=>{if(isMobile.value){await nextTick();const body=mobileSession.value?.querySelector('.comprehension-layout');if(body)body.scrollTop=0}});
function fullscreenChanged(){fullscreen.value=Boolean(document.fullscreenElement)}
async function toggleFullscreen(){try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen?.()}catch{}}
function mobileAction(action){mobileTools.value=false;if(action==='scratch')scratchOpen.value=true;else if(action==='draw')drawOn.value=true;else if(action==='calculator')calculatorOpen.value=true;else if(action==='instructions')instructions.value=true;else if(action==='clear')answer(null);else if(action==='review')markNext();else if(action==='unsure')toggleUnsure();else if(action==='submit')confirm.value=true}
function jumpPalette(p){open(p.n);if(isMobile.value)showPalette.value=false}
watch(()=>isMobile.value&&(showPalette.value||mobileTools.value),async opened=>{
 if(opened){mobilePreviousFocus=document.activeElement;await nextTick();(showPalette.value?palettePanel.value:mobileToolsPanel.value)?.querySelector('button:not(:disabled)')?.focus()}
 else mobilePreviousFocus?.focus?.({preventScroll:true});
});

const cache=reactive(new Map()),queued=new Map();let ticker,poller,draftTimer,validationTimer,saveTask=null,serverNow=0,received=0,stopped=false,inflight=null,timeoutRequested=false;const prefetched=new Set(),prefetchAssets=new Map(),prefetchTimers=new Set();
const key='pyq-pending-'+props.id,draftKey='pyq-draft-'+props.id,visitedKey='pyq-visited-'+props.id;
const checked=reactive(new Set()),checking=ref(false);
const practiceCache=reactive(new Map()),practicePending=new Map();let practiceGeneration=0;
function prefetchPractice(n){
 if(stopped||attempt.value?.mode!=='practice')return;
 const constrained=navigator.connection?.saveData||['slow-2g','2g'].includes(navigator.connection?.effectiveType);
 const ids=attempt.value.palette.slice(n,n+(constrained?1:4)).map(p=>p.question_id).filter(id=>!practiceCache.has(id)&&!practicePending.has(id));
 if(!ids.length)return;const generation=practiceGeneration;
 const task=api(`/attempts/${props.id}/practice-feedback?ids=${ids.join(',')}`).then(result=>{if(!stopped&&generation===practiceGeneration&&attempt.value?.mode==='practice')for(const row of result.items||[])practiceCache.set(row.question_id,row)}).catch(()=>{}).finally(()=>{for(const id of ids)if(practicePending.get(id)===task)practicePending.delete(id)});
 for(const id of ids)practicePending.set(id,task);
}
const current=computed(()=>attempt.value?.palette[index.value]);
const sectionPositions=new Map();
let insights=null;const unsureQuestions=ref([]),insightsWarning=ref('');
function trackPaper(){insights?.active(current.value?.paper_id,document.visibilityState!=='hidden'&&!confirm.value&&!submitting.value)}
function toggleUnsure(){if(!insights)return;insights.toggle(current.value.question_id);unsureQuestions.value=insights.unsure()}
watch(confirm,trackPaper);
function pageHidden(){insights?.active(null,false);pauseTimer()}
// Timed tests pause when the page is hidden or closed: one keepalive request, no polling.
// Back within 10 minutes the clock keeps counting; after longer, the time away is given back.
let pauseSent=false,pauseTimerId=0;
function pauseTimer(){
 if(pauseSent||stopped||attempt.value?.status!=='ACTIVE'||!attempt.value?.deadline)return;
 pauseSent=true;
 try{fetch('/api/attempts/'+props.id+'/pause',{method:'POST',keepalive:true,credentials:'same-origin',headers:{'X-CSRF-Token':session.csrf}}).catch(()=>{})}catch{}
}
const paperTabs=computed(()=>(attempt.value?.papers||[]).map(p=>{const entries=attempt.value.palette.map((q,n)=>({...q,n})).filter(q=>q.paper_id===p.source_paper_id);return {...p,entries,answered:entries.filter(q=>q.state.startsWith('ANSWERED')).length}}));
const activePaper=computed(()=>paperTabs.value.find(p=>p.source_paper_id===current.value?.paper_id));
const visiblePalette=computed(()=>activePaper.value?.entries||attempt.value?.palette.map((p,n)=>({...p,n}))||[]);
function chooseSection(p){const old=current.value?.paper_id;if(old)sectionPositions.set(old,index.value);open(sectionPositions.get(p.source_paper_id)??p.entries[0]?.n??0)}

function inflightEntries(){return Array.isArray(inflight)?inflight:(inflight?[inflight]:[])}
function journal(){if(stopped)return;const entries=[...inflightEntries(),...queued.values()];if(entries.length)sessionStorage.setItem(key,JSON.stringify(entries));else sessionStorage.removeItem(key)}
function saveVisited(){sessionStorage.setItem(visitedKey,JSON.stringify([...cache.values()].filter(d=>d.visited).map(d=>d.question.id)))}
function markVisited(qid){const d=cache.get(qid);if(!d||d.visited)return;d.visited=true;localState(qid);saveVisited()}
function localState(qid){const d=cache.get(qid),p=attempt.value?.palette.find(p=>p.question_id===qid);if(!p||!d)return;const answered=d.answer!==null&&d.answer!==''&&d.answer!==undefined&&(!Array.isArray(d.answer)||d.answer.length>0);p.state=d.marked?(answered?'ANSWERED_AND_MARKED_FOR_REVIEW':'MARKED_FOR_REVIEW'):answered?'ANSWERED':d.touched?'NOT_ANSWERED':d.visited?'VISITED':p.state}
async function sync(initial=false){try{const a=await api('/attempts/'+props.id+(initial?'?bootstrap=1':'/status'));if(stopped)return;if(initial)attempt.value=a;else if(attempt.value){attempt.value.status=a.status;attempt.value.deadline=a.deadline;attempt.value.submitted_at=a.submitted_at;attempt.value.expires_at=a.expires_at}serverNow=a.server_time;received=performance.now();insights?.deadline(a.deadline?Math.max(0,a.deadline-a.server_time):null);if(initial)for(const qid of cache.keys())localState(qid);if(a.status!=='ACTIVE'){sessionStorage.removeItem(key);sessionStorage.removeItem(draftKey);sessionStorage.removeItem(visitedKey);insights?.finish();go('/result/'+a.id)}return a}catch(e){if(initial&&e.status===404&&await openLinkedPaper())return;error.value=e.message}}
// A shared or expired session link opens the same paper instead of an error.
async function openLinkedPaper(){try{const r=await api('/attempts/'+props.id+'/paper');if(stopped)return true;session.notice='That session link has expired or belongs to someone else, so the paper opened instead. Start your own attempt below.';go('/paper/'+r.paper_id);return true}catch{return false}}
function scheduleHeartbeat(){clearTimeout(poller);if(stopped||!attempt.value?.deadline)return;const delay=600000+Math.floor(Math.random()*300000);poller=setTimeout(async()=>{await sync();scheduleHeartbeat()},delay)}
function show(n){index.value=n;trackPaper();item.value=cache.get(current.value.question_id);value.value=item.value.answer;feedback.value=checked.has(current.value.question_id)?item.value.feedback||null:null;sessionStorage.setItem('pyq-position-'+props.id,String(n));if(item.value?.question.kind==='NAT')nextTick(()=>natInput.value?.focus({preventScroll:true}))}
function prefetchImages(qid){
 const images=cache.get(qid)?.question.images||[];
 for(const img of images){
  const url=img.url||'/api/images/'+img.id+'?proxy=1';
  if(prefetched.has(url))continue;
  prefetched.add(url);
  const asset=new Image();asset.decoding='async';asset.fetchPriority='low';
  // Retain the Image object until completion so browser work is not discarded by GC.
  prefetchAssets.set(url,asset);
  const done=()=>prefetchAssets.delete(url);
  asset.onload=done;asset.onerror=done;asset.src=url;
 }
}
function later(fn,delay){
 const id=setTimeout(()=>{prefetchTimers.delete(id);if(!stopped)fn()},delay);prefetchTimers.add(id);return id
}
function idle(fn,timeout=1800){
 if(typeof requestIdleCallback==='function')return requestIdleCallback(()=>!stopped&&fn(),{timeout});
 return later(fn,900)
}
function prefetchNext(n){
 const p=attempt.value?.palette;if(!p)return;
 const connection=navigator.connection||navigator.mozConnection||navigator.webkitConnection;
 // Respect explicit data-saving and very slow mobile connections.
 const constrained=connection?.saveData||['slow-2g','2g'].includes(connection?.effectiveType);
 const strong=constrained?1:3,idleCount=constrained?0:2;
 for(let offset=1;offset<=strong;offset++){
  const qid=p[n+offset]?.question_id;if(!qid)break;
  later(()=>prefetchImages(qid),180+(offset-1)*220);
 }
 for(let offset=strong+1;offset<=strong+idleCount;offset++){
  const qid=p[n+offset]?.question_id;if(!qid)break;
  idle(()=>prefetchImages(qid),1600+(offset-strong)*500);
 }
}
function open(n){if(n<0||n>=attempt.value.palette.length||submitting.value)return;if(attempt.value.custom_exam&&current.value)sectionPositions.set(current.value.paper_id,index.value);show(n);markVisited(current.value.question_id);prefetchNext(n);prefetchPractice(n)}
function scheduleSave(delay=250){clearTimeout(draftTimer);draftTimer=setTimeout(()=>drain(),delay)}
function persist(data){
 const d=cache.get(data.question_id);if(!d)return Promise.resolve(false);
 if('answer' in data){checked.delete(data.question_id);d.answer=data.answer;d.touched=true;d.feedback=null;if(current.value?.question_id===data.question_id){value.value=data.answer;feedback.value=null}}
 if('marked' in data)d.marked=data.marked;
 d.visited=true;localState(data.question_id);saveVisited();
 queued.set(data.question_id,{...queued.get(data.question_id),...data});journal();saved.value='Saving…';scheduleSave(800);return Promise.resolve(true);
}
const numericValidationMessage='Enter a finite number or fraction';
function clearNumericWarning(){clearTimeout(validationTimer);if(error.value===numericValidationMessage)error.value=''}
function saveError(e){
 clearTimeout(validationTimer);error.value=e.message;
 if(e.status===400&&e.message===numericValidationMessage){
  validationTimer=setTimeout(()=>{if(!stopped&&error.value===numericValidationMessage)error.value=''},4000);
 }
}
function drain(){
 clearTimeout(draftTimer);
 if(saveTask)return saveTask;
 if(!queued.size)return Promise.resolve(true);
 saveTask=(async()=>{
  saving.value=true;
  try{
   while(queued.size&&!stopped){
    const batch=[...queued.entries()].slice(0,20);
    for(const [qid] of batch)queued.delete(qid);
    inflight=batch.map(([,data])=>data);journal();
    try{
     const response=await api(`/attempts/${props.id}/answers`,{method:'POST',body:{items:inflight}});
     for(const result of response.items||[]){
      const qid=result.question_id,d=cache.get(qid);
      if(result.feedback&&!queued.has(qid)&&d){d.feedback=result.feedback;if(current.value?.question_id===qid&&checked.has(qid))feedback.value=result.feedback}
     }
     inflight=null;pending.value=null;
    }catch(e){
     for(const data of inflightEntries())queued.set(data.question_id,{...data,...queued.get(data.question_id)});
     inflight=null;pending.value=[...queued.values()].at(-1)||null;journal();saved.value='Response pending — retry to save';saveError(e);
     if(e.status===409){await sync();return false}
     return false;
    }
   }
   if(!queued.size){inflight=null;pending.value=null;journal();saved.value='All responses saved';clearNumericWarning();return true}
   saved.value='Responses pending';return false;
  }finally{saving.value=false}
 })().finally(()=>{saveTask=null});
 return saveTask;
}
async function retry(){
 error.value='';clearTimeout(draftTimer);
 if(saveTask)await saveTask;
 const ok=await drain();
 if(ok){sessionStorage.removeItem(key);saved.value='All responses saved'}
 return ok;
}
function editText(v){
 clearNumericWarning();value.value=v;feedback.value=null;const qid=current.value.question_id;checked.delete(qid);const d=cache.get(qid);d.answer=v;d.touched=true;d.visited=true;d.feedback=null;localState(qid);saveVisited();
 queued.set(qid,{...queued.get(qid),question_id:qid,answer:v});journal();saved.value='Unsaved response';scheduleSave(800);
}
async function flushText(){clearTimeout(draftTimer);return drain()}
function answer(v){return persist({question_id:current.value.question_id,answer:v})}
async function checkAnswer(){
 if(checking.value||attempt.value?.mode!=='practice')return;
 checking.value=true;const qid=current.value.question_id;
 try{
  let local=practiceFeedback(practiceCache.get(qid)?.key,value.value);
  if(!local&&practicePending.has(qid)){await practicePending.get(qid);local=practiceFeedback(practiceCache.get(qid)?.key,value.value)}
  if(current.value?.question_id!==qid||attempt.value?.mode!=='practice')return;
  const d=cache.get(qid);
  if(local){d.feedback=local;void drain()}else{if(!await flushText())return;if(current.value?.question_id!==qid||attempt.value?.mode!=='practice')return;if(!d.feedback){const row=await api(`/attempts/${props.id}/questions/${qid}?reveal=1`);d.feedback=row.feedback}}
  if(current.value?.question_id===qid&&attempt.value?.mode==='practice'){checked.add(qid);feedback.value=d.feedback||null;await nextTick();if(current.value?.question_id===qid&&attempt.value?.mode==='practice')feedbackPanel.value?.scrollIntoView?.({behavior:window.matchMedia?.('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'nearest'})}
 }catch(e){error.value=e.message}finally{checking.value=false}
}
function choiceFeedback(key){
 if(attempt.value?.mode!=='practice'||!feedback.value||!Array.isArray(feedback.value.answers))return {};
 const correct=feedback.value.answers.includes(key);
 return {'option-correct':correct,'option-incorrect':Array.isArray(value.value)&&value.value.includes(key)&&!correct};
}
function compactAnswer(answer){
 if(['MCQ','MSQ','TRUE_FALSE'].includes(item.value?.question.kind)&&Array.isArray(answer))return answer.length?answer.map(key=>{const n=item.value.question.options.findIndex(o=>o.key===key);return n<0?'Unavailable':String.fromCharCode(65+n)}).join(', '):'Not answered';
 return answerText(answer);
}
function option(k){const kind=item.value.question.kind;return answer(kind==='MSQ'?(Array.isArray(value.value)&&value.value.includes(k)?value.value.filter(x=>x!==k):[...(Array.isArray(value.value)?value.value:[]),k]):[k])}
async function natEnter(){
 clearTimeout(draftTimer);await drain();
 if(index.value<attempt.value.palette.length-1)open(index.value+1);
}
async function bookmark(){const target=item.value,qid=current.value.question_id,old=target.bookmarked;target.bookmarked=!old;try{await api('/questions/'+qid+'/bookmark',{method:old?'DELETE':'POST',body:old?undefined:{question:target.question,paper_title:attempt.value?.paper_id?displayExamTitle(attempt.value.title):''}})}catch(e){target.bookmarked=old;error.value=e.message}}
async function submit(){
 if(submitting.value)return;submitting.value=true;trackPaper();clearTimeout(draftTimer);
 try{
  if(saveTask)await saveTask;
  let bodyPayload=undefined;
  if(queued.size>0&&queued.size<=50){
   bodyPayload={items:[...queued.values()]};
  }else if(queued.size>50){
   const ok=await flushText();if(!ok&&seconds.value!==0){error.value='Save pending responses before submitting.';return}
  }
  const submitted = await api(`/attempts/${props.id}/submit`,{method:'POST',body:bodyPayload});
  if (!stopped) offerExamSupport(submitted);
  queued.clear();sessionStorage.removeItem(key);sessionStorage.removeItem(draftKey);sessionStorage.removeItem(visitedKey);insights?.finish();go('/result/'+props.id);
 }catch(e){error.value=e.message}finally{submitting.value=false;trackPaper()}
}
function markNext(){persist({question_id:current.value.question_id,marked:true});if(index.value<attempt.value.palette.length-1)open(index.value+1)}
function keyboard(e){
 if(isMobile.value&&(showPalette.value||mobileTools.value)){
  if(e.key==='Escape'){e.preventDefault();showPalette.value=false;mobileTools.value=false}
  else if(e.key==='Tab'){
   const panel=showPalette.value?palettePanel.value:mobileToolsPanel.value;
   const controls=[...(panel?.querySelectorAll('button:not(:disabled),select')||[])];const first=controls[0],last=controls.at(-1);
   if(e.shiftKey&&document.activeElement===first){e.preventDefault();last?.focus()}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus()}
  }
  return;
 }
 if((e.key==='d'||e.key==='D')&&!e.altKey&&!e.ctrlKey&&!e.metaKey&&!confirm.value&&!instructions.value&&!reportQuestion.value&&!e.target?.closest?.('input,textarea,select,[contenteditable="true"],[role="dialog"]')){e.preventDefault();toggleDraw();return}
 if(!['ArrowLeft','ArrowRight'].includes(e.key)||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||confirm.value||switching.value||instructions.value||reportQuestion.value||e.target?.closest?.('input,textarea,select,[contenteditable="true"],[role="dialog"]'))return;e.preventDefault();open(index.value+(e.key==='ArrowRight'?1:-1))}
async function switchMode(){
 if(submitting.value)return;
 submitting.value=true;switching.value=true;
 try{
  if(!await flushText()){error.value='Save pending responses before switching mode.';return}
  const next=await api('/attempts/'+props.id+'/switch-mode',{method:'POST',body:{mode:attempt.value.mode==='exam'?'practice':'exam',duration_seconds:5400}});
  Object.assign(attempt.value,{mode:next.mode,title:next.title,deadline:next.deadline,expires_at:next.expires_at});
  for(const d of cache.values())d.feedback=null;
  for(const row of next.feedback||[]){const d=cache.get(row.question_id);if(d)d.feedback=row.feedback}
  checked.clear();feedback.value=null;practiceGeneration++;practiceCache.clear();practicePending.clear();if(next.mode==='practice')prefetchPractice(index.value);
  serverNow=next.server_time;received=performance.now();insights?.deadline(next.deadline?Math.max(0,next.deadline-next.server_time):null);timeoutRequested=false;
  seconds.value=next.deadline?Math.max(0,Math.ceil(next.deadline-next.server_time)):null;
  scheduleHeartbeat();error.value='';
 }catch(e){error.value=e.message}finally{submitting.value=false;switching.value=false;trackPaper()}
}

async function online(){retry();await sync();scheduleHeartbeat()}
async function visible(){trackPaper();if(document.visibilityState==='hidden'){clearTimeout(pauseTimerId);pauseTimerId=setTimeout(pauseTimer,60000);return}clearTimeout(pauseTimerId);if(document.visibilityState==='visible'&&(pauseSent||performance.now()-received>120000)){const was=pauseSent;await sync();if(was)pauseSent=false;scheduleHeartbeat()}}
function leaving(e){insights?.checkpoint();if(queued.size||inflight){journal();e.preventDefault();e.returnValue=''}}
onMounted(async()=>{mobileMedia?.addEventListener?.('change',mobileBreakpoint);document.addEventListener('fullscreenchange',fullscreenChanged);try{
 const bundle=await sync(true);if(stopped||!attempt.value||attempt.value.status!=='ACTIVE')return;
 if(stopped)return;if(bundle.status!=='ACTIVE')return go('/result/'+props.id);
 if(bundle.custom_exam){insights=createPaperInsights(attempt.value,{onError:message=>insightsWarning.value=message});insights.deadline(bundle.deadline?Math.max(0,bundle.deadline-bundle.server_time):null);unsureQuestions.value=insights.unsure()}
 for(const d of bundle.items){cache.set(d.question.id,d)}
 let localVisited=[];try{localVisited=JSON.parse(sessionStorage.getItem(visitedKey)||'[]')}catch{};if(!Array.isArray(localVisited))localVisited=[];
 for(const qid of localVisited){const d=cache.get(qid);if(d)d.visited=true}
 let restored=JSON.parse(sessionStorage.getItem(key)||'[]');if(!Array.isArray(restored))restored=[restored];
 const draft=JSON.parse(sessionStorage.getItem(draftKey)||'null');if(draft)restored.push(draft);
 for(const data of restored){const d=cache.get(data.question_id);if(d){if('answer' in data){checked.delete(data.question_id);d.answer=data.answer;d.touched=true}if('marked' in data)d.marked=data.marked;queued.set(data.question_id,{...queued.get(data.question_id),...data})}}
 if(queued.size){const latest=[...queued.values()].at(-1);pending.value=latest;saved.value='Responses pending — retry to save';error.value='Response pending — retry to save';}
 sessionStorage.removeItem(draftKey);
 open(Math.max(0,Math.min(Number(sessionStorage.getItem('pyq-position-'+props.id))||0,attempt.value.palette.length-1)));
 const tick=()=>{insights?.pulse();seconds.value=attempt.value?.deadline?Math.max(0,Math.ceil(attempt.value.deadline-serverNow-(performance.now()-received)/1000)):null;if(seconds.value===0&&!timeoutRequested&&!(pauseSent&&document.visibilityState==='hidden')){timeoutRequested=true;submit()}};tick();ticker=setInterval(tick,1000);scheduleHeartbeat();
 window.addEventListener('keydown',keyboard);window.addEventListener('online',online);window.addEventListener('beforeunload',leaving);window.addEventListener('pagehide',pageHidden);window.addEventListener('pageshow',trackPaper);document.addEventListener('visibilitychange',visible);
}catch(e){error.value=e.message}});
onUnmounted(()=>{clearTimeout(pauseTimerId);mobileMedia?.removeEventListener?.('change',mobileBreakpoint);document.removeEventListener('fullscreenchange',fullscreenChanged);insights?.active(null,false);if(attempt.value?.status==='ACTIVE')journal();stopped=true;practiceGeneration++;practiceCache.clear();practicePending.clear();clearInterval(ticker);clearTimeout(poller);clearTimeout(draftTimer);clearTimeout(validationTimer);for(const id of prefetchTimers)clearTimeout(id);prefetchTimers.clear();prefetchAssets.clear();window.removeEventListener('online',online);window.removeEventListener('keydown',keyboard);window.removeEventListener('beforeunload',leaving);window.removeEventListener('pagehide',pageHidden);window.removeEventListener('pageshow',trackPaper);document.removeEventListener('visibilitychange',visible)});
</script>
<template><template v-if="attempt"><div ref="mobileSession" class="exam-session">
<header v-if="isMobile" class="mobile-exam-header"><a href="/progress" class="mobile-exam-brand"><BookOpen :size="21"/><span>Maurya<span>Hub</span></span></a><div class="mobile-mode-switch" aria-label="Attempt mode"><button v-for="m in ['practice','exam']" :key="m" type="button" :aria-pressed="attempt.mode===m" :disabled="submitting" @click="attempt.mode!==m&&switchMode()">{{m==='practice'?'Practice':'Exam'}}</button></div><button class="mobile-fullscreen mobile-icon" type="button" :aria-label="fullscreen?'Exit fullscreen':'Enter fullscreen'" :aria-pressed="fullscreen" @click="toggleFullscreen"><component :is="fullscreen?Minimize:Maximize" :size="19"/></button></header>
<div v-if="isMobile" class="mobile-paper-bar"><select v-if="attempt.custom_exam" aria-label="Choose paper" :value="activePaper?.id" :disabled="submitting" @change="chooseSection(paperTabs.find(p=>String(p.id)===$event.target.value))"><option v-for="p in paperTabs" :key="p.id" :value="p.id">{{displayExamTitle(p.title)}}</option></select><button v-else type="button" class="mobile-paper-title" :title="displayExamTitle(attempt.title)" :aria-expanded="showPalette" @click="showPalette=!showPalette"><span>{{displayExamTitle(attempt.title)}}</span><ChevronDown :size="14"/></button><span class="mobile-question-position">Q {{index+1}} / {{attempt.palette.length}}</span><span v-if="seconds!==null" class="mobile-timer" :class="{urgent:seconds<120}" aria-label="Time remaining"><Clock :size="13"/>{{clock(seconds)}}</span></div>
<header v-else class="exam-header"><a class="exam-logo" href="/progress"><BookOpen/> MauryaHub PYQ</a><div><span class="eyebrow">{{attempt.mode==='exam'?'TIMED EXAM':'PRACTICE SESSION'}}</span><h1>{{displayExamTitle(attempt.title)}}</h1></div><button class="btn btn-light mode-switch" @click="switchMode" :disabled="submitting">{{switching?'Switching…':('Switch to '+(attempt.mode==='exam'?'practice':'exam'))}}</button><button class="btn btn-light exam-tool-button mobile-hide-tool" @click="scratchOpen=!scratchOpen"><NotebookPen :size="15"/>Scratch</button><button class="btn btn-light exam-tool-button" :class="{'draw-active':drawOn}" :aria-pressed="drawOn" title="Draw on the question (D)" @click="toggleDraw"><PenLine :size="15"/>Draw</button><button class="btn btn-light exam-tool-button" aria-label="Open calculator" @click="calculatorOpen=!calculatorOpen"><Calculator :size="15"/>Calculator</button><button class="btn btn-light mobile-hide-tool" @click="instructions=true">Instructions</button><div class="timer" :class="{urgent:seconds!==null&&seconds<120}"><Clock :size="19"/>{{seconds===null?'Untimed':clock(seconds)}}</div></header><div v-if="!isMobile" class="cbt-section-bar"><strong v-if="!attempt.custom_exam">Section 1 · Question paper</strong><nav v-if="attempt.custom_exam" class="custom-paper-tabs" aria-label="Exam papers"><button v-for="(p,n) in paperTabs" :key="p.id" class="btn" :class="activePaper?.id===p.id?'btn-primary':'btn-light'" :disabled="submitting" :aria-pressed="activePaper?.id===p.id" @click="chooseSection(p)">{{n+1}}. {{displayExamTitle(p.title)}} · {{p.answered}}/{{p.questions}}</button></nav><span class="section-user">{{session.user?.name||'Guest'}} · {{attempt.mode==='exam'?'Exam mode':'Practice mode'}}</span></div><div v-if="error" class="alert alert-danger" role="alert">{{error}}<button v-if="pending" class="btn btn-light ms-3" @click="retry" :disabled="saving">Retry save</button></div><p v-if="insightsWarning" class="alert alert-warning" role="status">{{insightsWarning}}</p><div class="exam-layout" :class="{'desktop-palette-hidden':!isMobile&&desktopPaletteHidden}"><section ref="questionPanel" class="question-panel panel" :class="{'draw-host':drawOn}" v-if="item"><div v-if="isMobile" class="mobile-question-heading"><div class="mobile-question-badges"><span>{{item.question.kind.replace('_',' / ')}}</span><strong>{{item.question.marks==null?'Marks —':'+'+item.question.marks+' marks'}}</strong></div><div class="mobile-question-tools"><button type="button" class="mobile-icon" :aria-label="item.bookmarked?'Remove bookmark':'Bookmark question'" :aria-pressed="item.bookmarked" @click="bookmark"><Bookmark :size="20" :fill="item.bookmarked?'currentColor':'none'"/></button><button type="button" class="mobile-icon" aria-label="Report question" @click="reportQuestion={id:item.question.id,number:String(item.question.number)}"><Flag :size="20"/></button><button type="button" class="mobile-icon" aria-label="More exam tools" :aria-expanded="mobileTools" @click="mobileTools=true"><MoreVertical :size="21"/></button></div></div><div v-else class="section-row"><span class="eyebrow current-question-label">Question {{index+1}} of {{attempt.palette.length}}<small v-if="String(item.question.number)!==String(index+1)"> · Paper Q{{item.question.number}}</small></span><div class="question-tools"><button v-if="attempt.custom_exam" class="btn btn-light btn-sm" :aria-pressed="unsureQuestions.includes(current.question_id)" :disabled="submitting" @click="toggleUnsure">{{unsureQuestions.includes(current.question_id)?'Unsure ✓':'Mark unsure'}}</button><button @click="bookmark" class="btn btn-light btn-sm"><Bookmark :size="17" :fill="item.bookmarked?'currentColor':'none'"/>{{item.bookmarked?'Bookmarked':'Bookmark'}}</button><button class="btn btn-light btn-sm" @click="reportQuestion={id:item.question.id,number:String(item.question.number)}"><Flag :size="16"/>Report Broken Format</button></div></div><ComprehensionLayout :passage="item.question.passage" :images="item.question.images.filter(i=>!i.option_key)"><div class="question-content"><div v-if="!isMobile" class="question-meta"><span>{{item.question.kind.replace('_',' / ')}}</span><span>{{item.question.marks===null?'Marks not specified':'+'+item.question.marks+' marks'}}</span><span v-if="item.question.negative_marks">−{{item.question.negative_marks}} incorrect</span></div>
<div>
  <QuestionContent :text="item.question.text" :images="item.question.images.filter(i=>!i.option_key && !(item.question.passage && i.token && item.question.passage.includes('[[IMAGE:'+i.token+']]')))" class="question-stem"/>
  <div v-if="['MCQ','MSQ','TRUE_FALSE'].includes(item.question.kind)" class="options"><button v-for="(o,oi) in item.question.options" class="option" :class="{chosen:Array.isArray(value)&&value.includes(o.key),...choiceFeedback(o.key)}" :aria-pressed="Array.isArray(value)&&value.includes(o.key)" :disabled="submitting" @click="option(o.key)"><span class="option-key" :class="{'option-key-square':item.question.kind==='MSQ'}">{{String.fromCharCode(65+oi)}}</span><div><QuestionContent :text="o.text" :images="item.question.images.filter(i=>i.option_key===o.key)"/></div><Check v-if="Array.isArray(value)&&value.includes(o.key)" :size="20" class="ms-auto"/></button><p v-if="item.question.kind==='MSQ'" class="muted small">Select all correct options. Correct subsets earn proportional marks; any wrong option earns zero. No negative marking.</p></div>
  <label v-else-if="item.question.kind==='NAT'">Your numerical answer (number or fraction)<input ref="natInput" type="text" inputmode="decimal" enterkeyhint="next" autocomplete="off" spellcheck="false" class="form-control numeric-answer" :value="value" @input="editText($event.target.value)" @blur="flushText()" @keydown.enter.prevent="natEnter" :disabled="navigating||submitting"><small class="nat-hint">Negative, decimal and fraction values are supported. Press Enter for next question.</small></label>
  <label v-else-if="item.question.kind==='SHORT_TEXT'">Your answer (follow the source format)<input class="form-control" type="text" :value="value" @input="editText($event.target.value)" @blur="flushText()" :disabled="navigating" maxlength="20000"></label>
  <label v-else>Your answer<textarea class="form-control long-answer" :value="value" @input="editText($event.target.value)" @blur="flushText()" :disabled="navigating" maxlength="20000" rows="9"></textarea><small>Written and code responses remain ungraded. Code is not executed.</small></label>
  <div v-if="attempt.mode==='practice'" class="check-answer-row"><button class="btn btn-outline-primary" @click="checkAnswer" :disabled="checking||submitting"><BusyFeedback v-if="checking" label="Checking…"/><template v-else>Check answer</template></button></div>
  <div ref="feedbackPanel" v-if="feedback&&attempt.mode==='practice'" class="feedback compact-feedback" :class="'feedback-'+feedback.outcome.toLowerCase()" role="status"><span class="feedback-outcome">{{feedback.outcome==='PARTIAL'?'PARTIALLY CORRECT':feedback.outcome}}</span><span v-if="feedback.awarded!==null&&feedback.awarded!==undefined" class="feedback-marks">Marks: {{Number(feedback.awarded.toFixed(2))}} / {{item.question.marks}}</span><div class="feedback-summary"><span>Your answer: <strong>{{compactAnswer(value)}}</strong></span><span aria-hidden="true">·</span><span>Correct: <strong>{{compactAnswer(feedback.answers)}}</strong></span></div><SolutionVisual v-if="practiceCache.get(item.question.id)?.solution?.visual" :paper-id="practiceCache.get(item.question.id).solution.visual.paper_id" :question-id="item.question.id" :steps="practiceCache.get(item.question.id).solution.visual.steps"/><MathText v-if="feedback.explanation" :text="feedback.explanation"/><SavedAISolution :attempt-id="id" :question-id="item.question.id" :saved="practiceCache.get(item.question.id)?.solution" :hide-visual="!!practiceCache.get(item.question.id)?.solution?.visual"/></div>
</div></div></ComprehensionLayout><div class="save-status" role="status"><Check v-if="!pending" :size="15"/><WifiOff v-else :size="15"/>{{saved}}</div><div v-if="!isMobile" class="question-actions"><button class="btn btn-review" :disabled="submitting" @click="markNext">Mark for review &amp; next</button><button class="btn btn-light" :disabled="submitting" @click="answer(null)">Clear response</button><button class="btn btn-review" :disabled="submitting" @click="persist({question_id:current.question_id,marked:!item.marked})"><Flag :size="16"/>{{item.marked?'Unmark review':'Mark for review'}}</button><div class="spacer"></div><button class="btn btn-light" @click="open(index-1)" :disabled="index===0||submitting"><ChevronLeft :size="17"/>Previous</button><button class="btn btn-primary" @click="open(index+1)" :disabled="index===attempt.palette.length-1||submitting">Save &amp; next<ChevronRight :size="17"/></button><button v-if="desktopPaletteHidden" class="btn btn-outline-primary" :disabled="submitting" @click="confirm=true">Submit {{attempt.mode==='exam'?'exam':'practice'}}</button></div><DrawLayer v-if="drawOn&&questionPanel" :storage-key="drawKey" :question-id="current.question_id" :host="questionPanel" @close="drawOn=false" @export="exportNotes"/></section>
<button v-if="!isMobile" type="button" class="desktop-palette-toggle" aria-controls="exam-question-palette" :aria-expanded="!desktopPaletteHidden" :aria-label="desktopPaletteHidden?'Show question palette':'Hide question palette'" :title="desktopPaletteHidden?'Show question palette':'Hide question palette'" @click="desktopPaletteHidden=!desktopPaletteHidden">
  <ChevronLeft v-if="desktopPaletteHidden" :size="20" :stroke-width="3.5" aria-hidden="true"/><ChevronRight v-else :size="20" :stroke-width="3.5" aria-hidden="true"/>
</button>
<button v-if="isMobile&&showPalette" class="mobile-exam-scrim" type="button" tabindex="-1" aria-label="Close question palette" @click="showPalette=false"></button><aside v-if="!isMobile||showPalette" v-show="isMobile||!desktopPaletteHidden" id="exam-question-palette" ref="palettePanel" class="palette-panel panel" :role="isMobile?'dialog':undefined" :aria-modal="isMobile?true:undefined" :aria-label="isMobile?'Question palette':undefined" :class="{'palette-open':showPalette}"><div v-if="isMobile" class="mobile-palette-heading"><h2>Question palette</h2><button type="button" class="mobile-icon" aria-label="Close question palette" @click="showPalette=false"><X :size="21"/></button></div><button v-if="!isMobile" class="palette-toggle text-btn" @click="showPalette=!showPalette">Question palette {{showPalette?'−':'+'}}</button><div :class="{'mobile-hidden':!showPalette}"><h2 v-if="!isMobile" class="palette-heading">Question palette</h2><p class="muted small">{{attempt.palette.filter(p=>p.state.startsWith('ANSWERED')).length}} / {{attempt.palette.length}} answered</p><div class="palette"><button v-for="p in visiblePalette" :class="[p.state,{current:p.n===index}]" :aria-label="'Question '+(p.number||p.n+1)+', '+paletteLabel(p.state)" :aria-current="p.n===index?'step':undefined" :disabled="submitting" @click="jumpPalette(p)">{{p.number||p.n+1}}</button></div><div class="palette-legend"><div v-for="s in ['ANSWERED','NOT_ANSWERED','NOT_VISITED','MARKED_FOR_REVIEW','ANSWERED_AND_MARKED_FOR_REVIEW']"><i :class="s"></i>{{paletteLabel(s)}}</div><div><i class="current"></i>Current question</div></div></div><button class="btn btn-primary w-100 mt-3" @click="showPalette=false;confirm=true" :disabled="submitting">Submit {{attempt.mode==='exam'?'exam':'practice'}}</button><p class="small muted mt-3 mb-0">← / → previous / next question. Responses are saved temporarily during this session. {{attempt.mode==='exam'?'The server enforces the deadline, including after refresh.':'Click Check answer to reveal answers and marks.'}}</p></aside></div>
<nav v-if="isMobile" class="mobile-exam-actions" aria-label="Question navigation"><button type="button" class="mobile-icon" aria-label="Open question palette" :aria-expanded="showPalette" @click="showPalette=!showPalette"><LayoutGrid :size="21"/></button><button type="button" class="mobile-icon" aria-label="Previous question" :disabled="index===0||submitting" @click="open(index-1)"><ChevronLeft :size="22"/></button><button type="button" class="mobile-review" :aria-pressed="Boolean(item?.marked)" :disabled="submitting||!item" @click="persist({question_id:current.question_id,marked:!item.marked})"><Flag :size="17" :fill="item?.marked?'currentColor':'none'"/><span>{{item?.marked?'Marked':'Review'}}</span></button><button type="button" class="mobile-save-next" :disabled="submitting" @click="index===attempt.palette.length-1?confirm=true:open(index+1)">{{index===attempt.palette.length-1?'Finish':'Save & Next'}}<ChevronRight :size="20"/></button></nav>
<div v-if="isMobile&&mobileTools" class="mobile-exam-tools-overlay" @click.self="mobileTools=false"><section ref="mobileToolsPanel" class="mobile-exam-tools-sheet" role="dialog" aria-modal="true" aria-labelledby="mobile-tools-title"><div class="mobile-palette-heading"><h2 id="mobile-tools-title">Exam tools</h2><button type="button" class="mobile-icon" aria-label="Close exam tools" @click="mobileTools=false"><X :size="21"/></button></div><div class="mobile-tools-grid"><button type="button" @click="mobileAction('scratch')"><NotebookPen :size="20"/>Scratch pad</button><button type="button" @click="mobileAction('draw')"><PenLine :size="20"/>Draw on question</button><button type="button" @click="mobileAction('calculator')"><Calculator :size="20"/>Calculator</button><button type="button" @click="mobileAction('instructions')"><BookOpen :size="20"/>Instructions</button><button type="button" :disabled="submitting" @click="mobileAction('clear')">Clear response</button><button type="button" :disabled="submitting" @click="mobileAction('review')"><Flag :size="20"/>Review & next</button><button v-if="attempt.custom_exam" type="button" :disabled="submitting" @click="mobileAction('unsure')">{{unsureQuestions.includes(current.question_id)?'Remove unsure':'Mark unsure'}}</button></div><button type="button" class="btn btn-primary w-100 mt-3" :disabled="submitting" @click="mobileAction('submit')">Finish {{attempt.mode==='exam'?'exam':'practice'}}</button></section></div>
<ReportFormat v-if="reportQuestion" :question-id="reportQuestion.id" :number="reportQuestion.number" @close="reportQuestion=null" @sent="reportNotice=$event"/><div v-if="reportNotice" class="report-toast panel" role="status">{{reportNotice}}<button class="text-btn" @click="reportNotice=''" aria-label="Dismiss report confirmation">Dismiss</button></div><ScratchBoard :paper-title="attempt.title" :session-id="id" v-if="scratchOpen" @close="scratchOpen=false"/><TcsCalculator v-if="calculatorOpen" @close="calculatorOpen=false"/><div v-if="instructions" class="modal-backdrop-custom"><section class="confirm-dialog panel" role="dialog" aria-modal="true" aria-labelledby="instructions-title"><h2 id="instructions-title">Exam instructions</h2><ul><li>Use the question palette or ← / → keys to navigate. Arrow shortcuts are disabled while typing.</li><li>Responses save automatically. Use Clear response to remove your answer.</li><li>Green: answered. Orange: visited without an answer. Grey: not visited. Purple: marked for review. Purple with a tick: answered and marked.</li><li>Marked answers are included in scoring.</li><li>The server submits timed attempts when time expires. Practice is untimed.</li><li>Keys and explanations appear after submission in exam mode.</li></ul><button class="btn btn-primary" @click="instructions=false">Back to questions</button></section></div><div v-if="confirm" class="modal-backdrop-custom"><section class="confirm-dialog panel" :class="{'custom-submit-dialog':attempt.custom_exam}" role="dialog" aria-modal="true" aria-labelledby="submit-title"><h2 id="submit-title">Finish this attempt?</h2><p>You have answered {{attempt.palette.filter(p=>p.state.startsWith('ANSWERED')).length}} of {{attempt.palette.length}} questions. Marked answers are included in scoring.</p><div v-if="attempt.custom_exam" class="submit-summary-wrap"><table class="submit-summary" aria-label="Paper-wise submission summary"><thead><tr><th scope="col">Paper</th><th scope="col">Answered</th><th scope="col">Unanswered</th><th scope="col">Marked for review</th></tr></thead><tbody><tr v-for="p in paperTabs" :key="p.id"><th scope="row" :title="displayExamTitle(p.title)">{{displayExamTitle(p.title).split(' · ')[0]}}</th><td>{{p.answered}}</td><td>{{p.questions-p.answered}}</td><td>{{p.entries.filter(q=>q.state.includes('MARKED_FOR_REVIEW')).length}}</td></tr></tbody></table></div><p v-if="attempt.custom_exam">Submit all papers together. The session will end for every paper.</p><div class="d-flex gap-3"><button class="btn btn-light" @click="confirm=false" :disabled="submitting">Keep working</button><button class="btn btn-primary" @click="submit" :disabled="submitting"><BusyFeedback v-if="submitting" label="Submitting…"/><template v-else>{{attempt.custom_exam?'Submit all papers':'Submit attempt'}}</template></button></div></section></div></div></template><div v-else><p v-if="error" role="alert" class="alert alert-danger">{{error}}</p><LoadingState v-else title="Loading your session…"/></div></template>

<style scoped>.custom-paper-tabs{display:flex;flex:1;min-width:0;gap:6px;overflow-x:auto;padding:0}.custom-paper-tabs button{flex:0 0 auto;max-width:340px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;text-align:left;font-size:.78rem;padding:5px 9px}.section-user{flex-shrink:0}.cbt-section-bar{gap:12px}@media(max-width:760px){.cbt-section-bar:has(.custom-paper-tabs){flex-wrap:wrap}.section-user{font-size:11px}.custom-paper-tabs{flex-basis:100%}}</style>

<style scoped>
.confirm-dialog.custom-submit-dialog{width:min(900px,calc(100vw - 32px));max-width:none;max-height:90dvh;overflow:auto}.submit-summary-wrap{overflow-x:auto;margin:18px 0 22px}.submit-summary{width:100%;min-width:520px;border-collapse:collapse;font-size:.95rem}.submit-summary th,.submit-summary td{padding:14px 12px;border-bottom:1px solid var(--line,#dce2ec);text-align:right;vertical-align:top}.submit-summary thead th{font-weight:600;white-space:nowrap}.submit-summary th:first-child{text-align:left;padding-left:0;min-width:160px}.submit-summary tbody th{font-weight:400}.submit-summary tr:last-child>*{border-bottom:0}

@media (min-width:761px){
 .exam-session .exam-layout{
  --desktop-palette-width:280px;
  grid-template-columns:minmax(0,1fr) 24px var(--desktop-palette-width);
  column-gap:0;
 }
 .exam-session .exam-layout.desktop-palette-hidden{grid-template-columns:minmax(0,1fr) 24px}
}
@media (min-width:761px) and (max-width:900px){
 .exam-session .exam-layout{--desktop-palette-width:225px}
}
.desktop-palette-toggle{
 grid-column:2;
 align-self:center;
 justify-self:center;
 display:grid;
 place-items:center;
 width:22px;
 height:44px;
 padding:0;
 color:#1d4ed8;
 background:#eff6ff;
 border:1px solid #93c5fd;
 border-radius:6px;
}
.desktop-palette-toggle:hover{background:#dbeafe;border-color:currentColor}
.desktop-palette-toggle:focus-visible{outline:2px solid currentColor;outline-offset:-2px}
[data-theme="dark"] .desktop-palette-toggle{color:#93c5fd;background:#17243a;border-color:#3b82f6}
[data-theme="dark"] .desktop-palette-toggle:hover{background:#1e3a5f}
</style>
