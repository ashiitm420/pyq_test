<script setup>
import {readPaperInsights,paperResultRows} from './paperInsights';
import SavedAISolution from './SavedAISolution.vue';
const SolutionVisual=defineAsyncComponent(()=>import('./SolutionVisual.vue'));
import SupportEntry from './SupportEntry.vue';
import SupportButton from './SupportButton.vue';
import {Heart} from 'lucide-vue-next';
import ExamSupportCard from './ExamSupportCard.vue';
import {consumeExamSupport} from './examSupport';
import PaperProgress from './PaperProgress.vue';
import {displayExamTitle} from './displayTitle';
import {loadInk,notedIds,storageKey as inkKey} from './drawInk.js';
// Loaded only on the result page; the image itself is drawn only on click.
const ShareResult=defineAsyncComponent(()=>import('./ShareResult.vue'));
import BookmarksPage from './BookmarksPage.vue';
import FeedbackSort from './FeedbackSort.vue';
import {ref,computed,onMounted,nextTick,defineAsyncComponent} from 'vue';import {api,session,go} from './api';import {answerText,clock} from './utils';import MathText from './MathText.vue';import QuestionContent from './QuestionContent.vue';import AnswerValue from './AnswerValue.vue';
const props=defineProps({route:String});const items=ref([]),total=ref(0),page=ref(1),error=ref(''),dashboard=ref(null),attempt=ref(null),showReview=ref(false),review=ref([]),reviewTotal=ref(0),reviewPage=ref(1);
const reviewLoading=ref(false),currentReview=ref(null),reviewCache=new Map(),allReview=ref([]),reviewFilter=ref('ALL'),viewMode=ref('all');let reviewVersion=0;
const fbLiked=ref([]),fbLikeBusy=ref(false);
const fbItems=ref([]),fbTotal=ref(0),fbAvg=ref(0),fbCounts=ref({'5':0,'4':0,'3':0,'2':0,'1':0}),fbName=ref(''),fbStars=ref(5),fbText=ref(''),fbBusy=ref(false),fbMsg=ref(''),fbErr=ref('');
const fbSort=ref('latest'),fbLoading=ref(false),fbListError=ref('');
const sortedFeedback=computed(()=>fbSort.value==='liked'
 ? [...fbItems.value].sort((a,b)=>b.likes-a.likes||b.id-a.id)
 : fbItems.value);
const feedbackUrl=(sort)=>'/feedback?'+new URLSearchParams({sort,viewer:'1'});
function resultState(p){return p.state?.startsWith('ANSWERED')?(p.outcome||'UNGRADED'):'SKIPPED'}
const result=props.route.startsWith('/result/'),collection=props.route==='/bookmarks',feedbackPage=props.route==='/feedback';
const localInsights=ref(null);
const showExamSupport = ref(false);
const paperRows=computed(()=>attempt.value?paperResultRows(attempt.value,localInsights.value):[]);
const activeTime=n=>n==null?'—':n<60?n+' sec':Math.floor(n/60)+' min'+(n%60?' '+n%60+' sec':'');
const hasFullReview=computed(()=>allReview.value.length>0);
const filterCounts=computed(()=>{
 const src=allReview.value.length?allReview.value:(attempt.value?.palette||[]).map(p=>({outcome:resultState(p)}));
 return {
  ALL:src.length,
  WRONG:src.filter(i=>['INCORRECT','PARTIAL'].includes(i.outcome)).length,
  CORRECT:src.filter(i=>i.outcome==='CORRECT').length,
  SKIPPED:src.filter(i=>!i.outcome||['SKIPPED','UNGRADED'].includes(i.outcome)).length,
 };
});
const visibleReview=computed(()=>{
 if(!hasFullReview.value)return review.value;
 let list=allReview.value;
 if(reviewFilter.value==='WRONG')list=list.filter(i=>['INCORRECT','PARTIAL'].includes(i.outcome));
 else if(reviewFilter.value==='CORRECT')list=list.filter(i=>i.outcome==='CORRECT');
 else if(reviewFilter.value==='SKIPPED')list=list.filter(i=>!i.outcome||['SKIPPED','UNGRADED'].includes(i.outcome));
 if(viewMode.value==='single'&&currentReview.value!==null){
  const match=list.find(i=>i.question.id===currentReview.value);
  return match?[match]:list.slice(0,1);
 }
 return list;
});
const currentSingleIndex=computed(()=>visibleReview.value.length&&currentReview.value!==null?allReview.value.findIndex(i=>i.question.id===currentReview.value):0);
function optionClass(q,ans,optKey){
 const isCorrect=Array.isArray(q.answers)&&q.answers.includes(optKey);
 const isChosen=Array.isArray(ans)&&ans.includes(optKey);
 return {'review-option-correct':isCorrect,'review-option-incorrect':isChosen&&!isCorrect,'review-option-chosen':isChosen};
}
function optionBadge(q,ans,optKey){
 const isCorrect=Array.isArray(q.answers)&&q.answers.includes(optKey);
 const isChosen=Array.isArray(ans)&&ans.includes(optKey);
 if(isCorrect&&isChosen)return '✓ Your answer · Correct';
 if(isCorrect)return '✓ Correct answer';
 if(isChosen)return '✗ Your answer';
 return '';
}
async function likeFeedback(item){
 if(fbLoading.value||fbBusy.value||fbLikeBusy.value)return;
 fbLikeBusy.value=true;fbListError.value='';
 try{
  const d=await api('/feedback/'+item.id+'/like',{method:fbLiked.value.includes(item.id)?'DELETE':'PUT'});
  item.likes=d.likes;
  fbLiked.value=fbLiked.value.filter(id=>id!==item.id);
  if(d.liked)fbLiked.value.push(item.id);
  // A review can fall out of the top 50 after an unlike.
  if(!d.liked&&fbSort.value==='liked'&&fbItems.value.length===50)await loadFeedback('liked');
 }catch(e){fbListError.value=e.message}
 finally{fbLikeBusy.value=false}
}
function applyFeedback(data){
 fbItems.value=data.items||[];
 fbTotal.value=data.total||0;
 fbAvg.value=data.average_rating||0;
 if(data.rating_counts)fbCounts.value=data.rating_counts;
 if(data.liked_ids)fbLiked.value=data.liked_ids;
}
async function loadFeedback(sort=fbSort.value){
 if(fbLoading.value)return;
 fbLoading.value=true;
 fbListError.value='';
 try{
  applyFeedback(await api(feedbackUrl(sort)));
  fbSort.value=sort;
 }catch(e){fbListError.value=e.message||'Could not load reviews.'}
 finally{fbLoading.value=false}
}
async function submitFeedback(){
 if(fbBusy.value||fbLoading.value||fbLikeBusy.value)return;
 fbErr.value='';fbMsg.value='';
 if(fbText.value.trim().length<3){fbErr.value='Please write at least a few words of feedback.';return}
 fbBusy.value=true;
 try{
  const url=feedbackPage?feedbackUrl(fbSort.value):'/feedback';
  const d=await api(url,{method:'POST',body:{name:fbName.value.trim(),stars:fbStars.value,message:fbText.value.trim()}});
  applyFeedback(d);
  fbText.value='';
  fbMsg.value='Thank you! Your feedback has been published.';
 }catch(e){fbErr.value=e.message||'Could not submit feedback.'}
 finally{fbBusy.value=false}
}
async function scrollToFeedback(){
 await nextTick();const form=document.getElementById('result-feedback-section');form?.scrollIntoView?.({behavior:'smooth',block:'start'});form?.querySelector('input')?.focus({preventScroll:true});
}
async function load(){try{
 if(feedbackPage){
  await loadFeedback();
 }
 else if(result){
  attempt.value=await api('/attempts/'+props.route.split('/')[2]);
  if(attempt.value.custom_exam){viewMode.value='single';localInsights.value=readPaperInsights(attempt.value)}
  if(attempt.value.status==='ACTIVE'){go('/attempt/'+attempt.value.id);return}
  showExamSupport.value = consumeExamSupport(attempt.value.id);
  if(Array.isArray(attempt.value.review_items)&&attempt.value.review_items.length){
   allReview.value=attempt.value.review_items;
   review.value=attempt.value.review_items;
   reviewTotal.value=attempt.value.review_items.length;
   showReview.value=true;
   currentReview.value=attempt.value.palette?.[0]?.question_id??attempt.value.review_items[0]?.question?.id??null;
  }
  // Reviews are not displayed here: no background list read on every result.

 }
 else if(collection){/* BookmarksPage reads browser storage directly. */}
 else{const d=await api('/progress?page='+page.value);items.value=d.items;total.value=d.total}
}catch(e){if(result&&e.status===404){try{const r=await api('/attempts/'+props.route.split('/')[2]+'/paper');session.notice='That result link has expired (full results stay for 1 hour; your latest score is kept) or belongs to someone else, so the paper opened instead.';go('/paper/'+r.paper_id);return}catch{}}error.value=e.message}}
onMounted(load);
// Notes drawn on questions during the attempt stay in this browser; offer them as a PDF.
const noteCount=computed(()=>attempt.value?.id&&result?notedIds(loadInk(inkKey(attempt.value.id))).length:0);
const exportingNotes=ref(false);
async function exportNotes(){
 if(exportingNotes.value||!attempt.value)return;exportingNotes.value=true;error.value='';
 try{
  const {printNotes}=await import('./printNotes.js');
  const r=attempt.value.result||{};
  const items=(attempt.value.review_items||[]).map(i=>({question:i.question,answer:i.answer,outcome:i.outcome,showCorrect:true}));
  await printNotes({title:displayExamTitle(attempt.value.title||''),subtitle:r.score!=null&&r.total_marks!=null?`Score ${Number(Number(r.score).toFixed(2))} / ${r.total_marks}`:'',items,ink:loadInk(inkKey(attempt.value.id))});
 }catch(e){error.value=e.message||'Could not prepare the PDF.'}
 finally{exportingNotes.value=false}
}
async function practice(paper_id){try{const a=await api('/attempts',{method:'POST',body:collection?{collection:props.route.slice(1),mode:'practice'}:{paper_id,mode:'practice'}});go('/attempt/'+a.id)}catch(e){error.value=e.message}}
async function practiceWrong(){try{const a=await api('/attempts',{method:'POST',body:{collection:'mistakes',attempt_id:attempt.value.id,mode:'practice'}});go('/attempt/'+a.id)}catch(e){error.value=e.message}}
async function getReview(target=null){const generation=++reviewVersion;reviewLoading.value=true;error.value='';try{const cachedItem=reviewCache.get(reviewPage.value);const d=cachedItem?{items:[cachedItem],total:reviewTotal.value}:await api('/attempts/'+attempt.value.id+'/review?page='+reviewPage.value+'&limit=1');if(generation!==reviewVersion)return;if(d.items?.[0])reviewCache.set(reviewPage.value,d.items[0]);review.value=d.items;reviewTotal.value=d.total;showReview.value=true;await nextTick();if(target!==null)document.getElementById('review-question-'+target)?.scrollIntoView?.({behavior:'smooth',block:'start'})}catch(e){if(generation===reviewVersion)error.value=e.message}finally{if(generation===reviewVersion)reviewLoading.value=false}}
async function jumpReview(p,n){
 currentReview.value=p.question_id;
 if(hasFullReview.value){
  showReview.value=true;
  if(reviewFilter.value!=='ALL'&&!visibleReview.value.some(i=>i.question.id===p.question_id))reviewFilter.value='ALL';
  await nextTick();
  document.getElementById('review-question-'+p.question_id)?.scrollIntoView?.({behavior:'smooth',block:'start'});
  return;
 }
 const targetPage=(p.review_index??n)+1;
 if(showReview.value&&reviewPage.value===targetPage&&review.value.some(i=>i.question.id===p.question_id)){await nextTick();document.getElementById('review-question-'+p.question_id)?.scrollIntoView?.({behavior:'smooth',block:'start'});return}
 reviewPage.value=targetPage;review.value=[];await getReview(p.question_id);
}
function setFilter(f){
 reviewFilter.value=f;
 if(viewMode.value==='single'){
  const first=visibleReview.value[0];
  if(first)currentReview.value=first.question.id;
 }
}
async function stepSingle(delta){
 const idx=currentSingleIndex.value+delta;
 if(idx>=0&&idx<allReview.value.length){
  reviewFilter.value='ALL';
  currentReview.value=allReview.value[idx].question.id;
  await nextTick();
  document.getElementById('review-question-'+currentReview.value)?.scrollIntoView?.({behavior:'smooth',block:'start'});
 }
}
function scrollToPalette(){
 document.querySelector('.result-panel')?.scrollIntoView?.({behavior:'smooth',block:'start'});
}
async function remove(id){await api('/questions/'+id+'/bookmark',{method:'DELETE'});await load()}
</script>
<template><div v-if="error" class="alert alert-danger">{{error}}</div>
<template v-if="feedbackPage">
<div class="eyebrow">COMMUNITY REVIEWS</div>
<div class="section-row"><h1>MauryaHub Site Feedback</h1></div>
<p class="muted">Share your experience using MauryaHub PYQ Practice and read real feedback from fellow students.</p>
<div class="panel feedback-summary-bar mt-3">
 <div class="feedback-avg-box">
  <span class="eyebrow">OVERALL RATING</span>
  <strong>{{fbTotal?fbAvg+' / 5':'—'}}</strong>
  <span class="feedback-stars-static">{{'★'.repeat(Math.round(fbAvg||5))}}{{'☆'.repeat(5-Math.round(fbAvg||5))}}</span>
  <small class="muted">{{fbTotal?fbTotal+' community '+(fbTotal===1?'review':'reviews'):'No reviews yet · Be the first!'}}</small>
 </div>
 <div class="feedback-form-box">
  <h2 class="h5 mb-2">Share your feedback</h2>
  <form @submit.prevent="submitFeedback" class="feedback-form">
   <div class="feedback-form-row">
    <label class="feedback-label">1. Your name <small class="muted">(optional)</small><input class="form-control" type="text" maxlength="80" placeholder="Anonymous Student" :value="fbName" @input="fbName=$event.target.value"></label>
    <div class="feedback-label"><span>2. Rating <small class="muted">(out of 5)</small></span><div class="feedback-stars-picker" role="radiogroup" aria-label="Star rating out of 5"><button v-for="st in [1,2,3,4,5]" :key="st" type="button" class="star-pick-btn" :class="{active:st<=fbStars}" :aria-label="st+' out of 5 stars'" @click="fbStars=st">★</button><span class="star-pick-count">{{fbStars}} / 5</span></div></div>
   </div>
   <label class="feedback-label mt-2">3. Your feedback about MauryaHub<textarea class="form-control" rows="3" maxlength="1500" placeholder="Tell us what you like about the site or what feature we should improve next…" :value="fbText" @input="fbText=$event.target.value" required></textarea></label>
   <p v-if="fbErr" class="alert alert-danger mt-2 mb-0" role="alert">{{fbErr}}</p>
   <p v-if="fbMsg" class="alert alert-success mt-2 mb-0" role="status">{{fbMsg}}</p>
   <div class="mt-3"><button type="submit" class="btn btn-primary" :disabled="fbBusy||fbLoading||fbLikeBusy">{{fbBusy?'Posting…':'Post feedback'}}</button></div>
  </form>
 </div>
</div>
<section class="mt-4">
 <div class="section-row d-flex flex-wrap gap-2">
  <h2 class="h4 mb-0">Student Feedback ({{fbTotal}})</h2>
  <FeedbackSort :model-value="fbSort" :disabled="fbLoading||fbBusy||fbLikeBusy" @update:model-value="loadFeedback"/>
 </div>
 <p v-if="fbLoading" class="muted my-2" role="status">Loading reviews…</p>
 <p v-if="fbListError" class="alert alert-danger mt-2" role="alert">{{fbListError}} <button type="button" class="text-btn" @click="loadFeedback()">Reload reviews</button></p>
 <div v-if="!fbLoading&&!fbItems.length&&!fbListError" class="empty panel mt-3"><h3>No student feedbacks yet.</h3><p class="muted mb-0">Submit the form above to share the first review of MauryaHub!</p></div>
 <div v-if="fbItems.length" class="feedback-wall-grid mt-3" :aria-busy="fbLoading">
  <article v-for="item in sortedFeedback" :key="item.id" class="panel feedback-item-card">
   <div class="feedback-item-head">
    <div class="feedback-author"><span class="feedback-avatar">{{(item.name||'A').slice(0,1).toUpperCase()}}</span><div><strong>{{item.name}}</strong><small class="muted d-block">{{new Date(item.created_at*1000).toLocaleDateString()}}</small></div></div>
    <span class="feedback-item-stars" :aria-label="item.stars+' out of 5 stars'">{{'★'.repeat(item.stars)}}{{'☆'.repeat(5-item.stars)}}</span>
   </div>
   <p class="feedback-item-text mb-0">{{item.message}}</p><button type="button" class="feedback-heart" :aria-pressed="fbLiked.includes(item.id)" :aria-label="(fbLiked.includes(item.id)?'Unlike':'Like')+' review by '+item.name" :disabled="fbLoading||fbBusy||fbLikeBusy" @click="likeFeedback(item)"><Heart :size="22" aria-hidden="true" :fill="fbLiked.includes(item.id)?'currentColor':'none'"/><span>{{item.likes||0}}</span></button>
  </article>
 </div>
</section>
</template>
<template v-else-if="result&&attempt"><div class="eyebrow">ATTEMPT COMPLETE</div><div class="section-row result-heading"><h1>Your results</h1><div class="d-flex gap-3 flex-wrap"><button type="button" class="btn btn-primary" @click="scrollToFeedback">Give Feedback</button><button v-if="noteCount&&attempt.review_items?.length" type="button" class="btn btn-outline-primary" :disabled="exportingNotes" @click="exportNotes">{{exportingNotes?'Preparing PDF…':'Download notes PDF ('+noteCount+')'}}</button><SupportButton/></div></div><p class="muted">{{displayExamTitle(attempt.title)}}</p><p class="notice">Results and question review are temporary, available until {{new Date(attempt.expires_at*1000).toLocaleString()}}. Only your latest paper percentage is saved in this browser.</p><p v-if="attempt.records_progress===false" class="muted">{{attempt.custom_exam?'Admin custom exam: temporary results; single-paper scores and student analytics are unchanged.':'This targeted practice does not replace your full-paper score.'}}</p><section v-if="attempt.custom_exam" class="panel my-3"><h2>Paper-wise results</h2><div class="paper-results-scroll"><table class="paper-results-table" aria-label="Paper performance summary"><thead><tr><th scope="col">Paper</th><th scope="col">Marks</th><th scope="col">Active time</th><th scope="col">Marked questions</th><th scope="col">Unsure answers</th><th scope="col">Review</th></tr></thead><tbody><tr v-for="p in paperRows" :key="p.id"><th scope="row" :title="displayExamTitle(p.title)">{{displayExamTitle(p.title).split(' · ')[0]}}</th><td>{{p.score}}/{{p.total_marks??'—'}}</td><td>{{activeTime(p.active_seconds)}}</td><td>{{p.marked}}</td><td>{{p.unsure??'—'}}</td><td><button class="text-btn" @click="jumpReview(attempt.palette.find(q=>q.paper_id===p.source_paper_id),0)">Review</button></td></tr></tbody></table></div><p class="muted small mt-3">Active time means time this paper was visible in this tab, including practice; hidden-tab and submission-dialog time is excluded. It is not exact thinking time. Unsure answers count answered questions you explicitly marked unsure.</p><p class="muted small">Time and unsure flags stay in this browser tab; closing the tab or clearing site data may remove them. — means no local tracking is available.<template v-if="localInsights?.partial"> Tracking began after this attempt started, so time totals are partial.</template></p></section><div class="result-panel panel" v-if="attempt.result"><div class="result-score"><span class="eyebrow">{{attempt.result.partial_score?'AVAILABLE GRADED SCORE':attempt.result.pending_manual?'PROVISIONAL SCORE':'YOUR SCORE'}}</span><strong>{{attempt.result.score}}<small> / {{attempt.result.total_marks??'—'}}</small></strong><span>{{attempt.result.percentage===null?'Percentage unavailable':attempt.result.percentage+'%'}}</span><p v-if="attempt.result.partial_score" class="muted small">Score and percentage use only the available questions with known marks and grading data. {{attempt.result.excluded_from_score}} questions are excluded; this is not a full-paper score.</p></div><div class="result-question-summary"><div class="result-stats-strip"><div class="stat-pill"><span>Attempted</span><strong>{{attempt.result.attempted??0}} / {{attempt.palette?.length||0}}</strong></div><div class="stat-pill stat-pill-green"><span>Correct</span><strong>{{attempt.result.correct??0}}</strong></div><div class="stat-pill stat-pill-red"><span>Incorrect</span><strong>{{attempt.result.incorrect??0}}</strong></div><div v-if="attempt.result.partial" class="stat-pill stat-pill-amber"><span>Partial</span><strong>{{attempt.result.partial}}</strong></div><div class="stat-pill"><span>Accuracy</span><strong>{{attempt.result.accuracy!=null?attempt.result.accuracy+'%':'—'}}</strong></div><div class="stat-pill"><span>Time taken</span><strong>{{clock(attempt.result?.time_taken||0)}}</strong></div></div><h2>Question review <small class="muted fw-normal fs-6">— click any number to jump directly</small></h2><div class="result-question-palette" aria-label="Result question palette"><button v-for="(p,n) in attempt.palette" :key="p.question_id" type="button" :class="['result-'+resultState(p).toLowerCase(),{current:currentReview===p.question_id}]" :aria-label="'Review question '+p.number+', '+resultState(p).toLowerCase()" :aria-current="currentReview===p.question_id?'step':undefined" @click="jumpReview(p,n)">{{attempt.custom_exam?(attempt.papers.findIndex(s=>s.source_paper_id===p.paper_id)+1)+'.':''}}{{p.number}}</button></div><div class="result-palette-legend"><span>🟩 Correct</span><span>🟥 Incorrect</span><span class="partial-label">▣ Partial</span><span>□ Not attempted</span><span>▧ Ungraded</span></div><p v-if="reviewLoading" role="status">Loading question review…</p></div></div>
<ExamSupportCard v-if="showExamSupport" @dismiss="showExamSupport = false" />
<p v-if="attempt.result?.pending_manual" class="alert alert-warning">Some responses have no reliable source key/marks or cannot be automatically graded. The score is provisional.</p><p class="muted">Time taken: {{clock(attempt.result?.time_taken||0)}} · Negative marks: {{attempt.result?.negative_marks}}</p><div class="d-flex gap-3 flex-wrap"><button v-if="!attempt.custom_exam&&(attempt.result?.incorrect||0)+(attempt.result?.partial||0)>0" class="btn btn-outline-primary" @click="practiceWrong">Practice incomplete / wrong answers ({{(attempt.result.incorrect||0)+(attempt.result.partial||0)}})</button><button v-if="attempt.paper_id" class="btn btn-outline-primary" @click="practice(attempt.paper_id)">Practice again</button><ShareResult v-if="attempt.result" :attempt="attempt"/><button type="button" class="btn btn-outline-primary" @click="scrollToFeedback">Give Feedback</button><a class="btn btn-light" :href="attempt.paper_id?'/paper/'+attempt.paper_id:'/progress'">Back to {{attempt.paper_id?'paper':'progress'}}</a></div>
<div v-if="hasFullReview" class="review-toolbar panel mt-4"><div class="review-filter-pills" role="tablist" aria-label="Filter questions by outcome"><button type="button" class="filter-pill" :class="{active:reviewFilter==='ALL'}" @click="setFilter('ALL')">All questions ({{filterCounts.ALL}})</button><button type="button" class="filter-pill filter-pill-wrong" :class="{active:reviewFilter==='WRONG'}" @click="setFilter('WRONG')">Incorrect / Partial ({{filterCounts.WRONG}})</button><button type="button" class="filter-pill filter-pill-correct" :class="{active:reviewFilter==='CORRECT'}" @click="setFilter('CORRECT')">Correct ({{filterCounts.CORRECT}})</button><button type="button" class="filter-pill" :class="{active:reviewFilter==='SKIPPED'}" @click="setFilter('SKIPPED')">Not attempted ({{filterCounts.SKIPPED}})</button></div><div class="review-mode-toggle"><button type="button" class="btn btn-sm" :class="viewMode==='all'?'btn-primary':'btn-light'" @click="viewMode='all'">Scroll all</button><button type="button" class="btn btn-sm" :class="viewMode==='single'?'btn-primary':'btn-light'" @click="viewMode='single'">One by one</button></div></div>
<section v-if="showReview" class="mt-3"><p v-if="hasFullReview&&!visibleReview.length" class="empty panel">No questions in this filter. <button type="button" class="text-btn" @click="setFilter('ALL')">Show all questions</button></p><article v-for="i in visibleReview" :key="i.question.id" :id="'review-question-'+i.question.id" class="panel review-card" :class="'review-'+String(i.outcome||'UNGRADED').toLowerCase()"><div class="section-row"><div><span class="eyebrow">{{i.question.kind?.replace('_',' / ')}} · {{i.question.marks!=null?i.question.marks+' marks':'Marks not specified'}}</span><h3 class="mb-0">{{attempt.custom_exam?displayExamTitle(attempt.papers.find(p=>p.source_paper_id===i.question.paper_id)?.title)+' · ':''}}Question {{i.question.number}}</h3></div><div class="d-flex align-items-center gap-2 flex-wrap"><span class="status review-outcome">{{i.outcome==='CORRECT'?'Correct':i.outcome==='PARTIAL'?'Partially correct':i.outcome==='INCORRECT'?'Incorrect':i.outcome==='SKIPPED'?'Not attempted':'Ungraded'}} · {{i.awarded??'—'}} marks</span><button v-if="hasFullReview&&viewMode==='all'" type="button" class="btn btn-light btn-sm" @click="scrollToPalette">↑ Palette</button></div></div><QuestionContent lazy :text="[i.question.passage,i.question.text].filter(Boolean).join('\n\n')" :images="(i.question.images||[]).filter(x=>!x.option_key)"/><div v-for="(o,oi) in i.question.options" :key="o.key" class="review-option" :class="optionClass(i.question,i.answer,o.key)"><strong>{{String.fromCharCode(65+oi)}}.</strong><div class="review-option-body"><QuestionContent lazy :text="o.text" :images="(i.question.images||[]).filter(x=>x.option_key===o.key)"/></div><span v-if="optionBadge(i.question,i.answer,o.key)" class="review-option-badge">{{optionBadge(i.question,i.answer,o.key)}}</span></div><div class="answer-comparison"><div><span>Your answer</span><AnswerValue :question="i.question" :value="i.answer" empty="Not answered"/></div><div><span>Correct answer</span><AnswerValue :question="i.question" :value="i.question.answers"/></div></div><SolutionVisual v-if="i.ai_solution?.visual" :paper-id="i.ai_solution.visual.paper_id" :question-id="i.question.id" :steps="i.ai_solution.visual.steps"/><MathText v-if="i.question.explanation" :text="i.question.explanation"/><SavedAISolution :attempt-id="attempt.id" :question-id="i.question.id" :saved="i.ai_solution" :hide-visual="!!i.ai_solution?.visual"/><p v-if="i.manual_note">Reviewer: {{i.manual_note}}</p><div v-if="hasFullReview&&viewMode==='single'" class="d-flex justify-content-between mt-3 pt-3 border-top"><button type="button" class="btn btn-light" :disabled="currentSingleIndex<=0" @click="stepSingle(-1)">← Previous question</button><button type="button" class="btn btn-primary" :disabled="currentSingleIndex>=allReview.length-1" @click="stepSingle(1)">Next question →</button></div></article></section>
<section id="result-feedback-section" class="panel feedback-result-card mt-4">
 <div class="section-row">
  <div><span class="eyebrow">SITE FEEDBACK</span><h2 class="h4 mb-1">Enjoying MauryaHub? Share your feedback</h2><p class="muted mb-0">Your review helps us improve the site for all students.</p></div>
  <a href="/feedback" class="btn btn-light btn-sm">View community reviews →</a>
 </div>
 <form @submit.prevent="submitFeedback" class="feedback-form mt-3">
  <div class="feedback-form-row">
   <label class="feedback-label">1. Your name <small class="muted">(optional)</small><input class="form-control" type="text" maxlength="80" placeholder="Anonymous Student" :value="fbName" @input="fbName=$event.target.value"></label>
   <div class="feedback-label"><span>2. Rating <small class="muted">(out of 5)</small></span><div class="feedback-stars-picker" role="radiogroup" aria-label="Star rating out of 5"><button v-for="st in [1,2,3,4,5]" :key="st" type="button" class="star-pick-btn" :class="{active:st<=fbStars}" :aria-label="st+' out of 5 stars'" @click="fbStars=st">★</button><span class="star-pick-count">{{fbStars}} / 5</span></div></div>
  </div>
  <label class="feedback-label mt-2">3. Your feedback about MauryaHub<textarea class="form-control" rows="2" maxlength="1500" placeholder="Share what you like about the site or what we can improve…" :value="fbText" @input="fbText=$event.target.value" required></textarea></label>
  <p v-if="fbErr" class="alert alert-danger mt-2 mb-0" role="alert">{{fbErr}}</p>
  <p v-if="fbMsg" class="alert alert-success mt-2 mb-0" role="status">{{fbMsg}} <a href="/feedback" class="fw-semibold ms-1">See all student feedbacks →</a></p>
  <div class="mt-3"><button type="submit" class="btn btn-primary" :disabled="fbBusy||fbLoading||fbLikeBusy">{{fbBusy?'Posting…':'Post feedback'}}</button></div>
 </form>
</section>
<SupportEntry/>
</template>
<BookmarksPage v-else-if="collection"/>
<section v-else-if="result" class="empty panel"><p v-if="!error">Loading result…</p><p v-else>Open My progress to see your latest paper score or retake a paper.</p><a class="btn btn-primary" href="/progress">My progress</a></section>
<template v-else>
<div class="eyebrow">YOUR PRACTICE WORKSPACE</div>
<div class="section-row"><h1>{{collection?'My bookmarks':'My progress'}}</h1><button v-if="collection&&items.length" class="btn btn-primary" @click="practice()">Practice bookmarks</button></div>
<p v-if="!collection" class="muted">One latest score per paper. Retaking a paper replaces its previous score; scores and bookmarks stay on this browser only. Clearing site data removes them.</p>
<div v-if="!items.length" class="empty panel"><h3>{{collection?'No bookmarks yet.':'No completed papers yet.'}}</h3><a href="/" class="btn btn-primary">Explore courses</a></div>
<template v-else-if="collection"><article class="panel review-card" v-for="q in items" :key="q.id"><span class="eyebrow">{{q.kind}} · {{q.topic||'Topic not specified'}}</span><QuestionContent :text="q.text" :images="(q.images||[]).filter(x=>!x.option_key)"/><div class="d-flex gap-2 mt-3"><a :href="'/paper/'+q.paper_id" class="btn btn-light">Open paper</a><button class="text-btn" @click="remove(q.id)">Remove bookmark</button></div></article></template>
<template v-else><article v-for="p in items" :key="p.paper_id" class="paper-row panel"><div class="paper-info"><span class="eyebrow">{{p.course}} · {{p.exam}} · {{p.term}}</span><h3>{{p.name}}</h3><PaperProgress :progress="p"/></div><a class="btn btn-primary" :href="'/paper/'+p.paper_id">Retake Test</a></article></template>
<div v-if="total>24" class="pagination-row"><button class="btn btn-light" :disabled="page===1" @click="page--;load()">Previous</button><span>Page {{page}}</span><button class="btn btn-light" :disabled="page*24>=total" @click="page++;load()">Next</button></div>
</template></template>

<style scoped>.feedback-heart{display:inline-flex;align-items:center;justify-content:center;align-self:flex-end;gap:6px;width:auto;min-width:44px;min-height:44px;padding:5px 2px;margin-top:auto;border:0;border-radius:0;background:none;color:#df285b;box-shadow:none;cursor:pointer}.feedback-heart:hover{background:none;color:#bd1646}.feedback-heart:focus-visible{outline:2px solid #df285b;outline-offset:2px;border-radius:5px}.feedback-heart:disabled{opacity:.55}.feedback-heart span{font-size:.85rem;color:var(--muted,#64748b)}.result-heading{align-items:center;gap:16px;flex-wrap:wrap}.result-heading h1{margin:0}.paper-results-scroll{overflow-x:auto}.paper-results-table{width:100%;min-width:680px;border-collapse:collapse}.paper-results-table th,.paper-results-table td{padding:14px 12px;border-bottom:1px solid var(--line,#dce2ec);text-align:right;vertical-align:top}.paper-results-table th:first-child{text-align:left;padding-left:0}.paper-results-table thead th{font-weight:600}.paper-results-table tbody th{font-weight:400}.paper-results-table tr:last-child>*{border-bottom:0}</style>
