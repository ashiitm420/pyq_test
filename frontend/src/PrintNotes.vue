<script setup>
// Print view of the questions the student annotated. Built in the browser from data
// the page already has; the browser's own "Save as PDF" turns it into a file.
import {ref,onMounted,nextTick} from 'vue';
import QuestionContent from './QuestionContent.vue';
import {inkFrame,paintStrokes} from './drawInk.js';
import {answerText} from './utils.js';
const props=defineProps({title:{type:String,default:''},subtitle:{type:String,default:''},items:{type:Array,default:()=>[]},ink:{type:Object,default:()=>({})}});
const emit=defineEmits(['ready']);
const PAGE=700;   // printable A4 width in CSS px at 12 mm margins
const blocks=props.items.map(item=>{
 const strokes=props.ink[item.question.id]||props.ink[String(item.question.id)]||[];
 const frame=inkFrame(strokes,PAGE);
 return {...item,strokes,frame,zoom:frame.width>PAGE?PAGE/frame.width:1,src:ref('')};
});
const frames=ref([]);
const choice=q=>['MCQ','MSQ','TRUE_FALSE'].includes(q.kind);
const letter=(q,key)=>{const n=(q.options||[]).findIndex(o=>o.key===key);return n<0?'?':String.fromCharCode(65+n)};
function shown(q,answer){
 if(choice(q))return Array.isArray(answer)&&answer.length?answer.map(k=>letter(q,k)).join(', '):'Not answered';
 return answer===null||answer===undefined||answer===''?'Not answered':answerText(answer);
}
function correctText(q){
 if(choice(q))return Array.isArray(q.answers)&&q.answers.length?q.answers.map(k=>letter(q,k)).join(', '):'Not available';
 return answerText(q.answers);
}
const chosen=(item,key)=>Array.isArray(item.answer)&&item.answer.includes(key);
const right=(item,key)=>item.showCorrect&&Array.isArray(item.question.answers)&&item.question.answers.includes(key);
function waitImages(root,limit=6000){
 const imgs=[...root.querySelectorAll('img')].filter(i=>!i.complete);
 return Promise.race([Promise.all(imgs.map(i=>new Promise(r=>{i.addEventListener('load',r,{once:true});i.addEventListener('error',r,{once:true})}))),new Promise(r=>setTimeout(r,limit))]);
}
const root=ref(null);
onMounted(async()=>{
 await nextTick();
 if(root.value)await waitImages(root.value);
 await new Promise(r=>requestAnimationFrame(()=>r()));
 blocks.forEach((b,i)=>{
  const el=frames.value[i];if(!el||!b.strokes.length)return;
  const h=Math.max(el.offsetHeight,...b.strokes.flatMap(s=>s.p.map(p=>p[1]+(s.w||3))));
  const scale=2,canvas=document.createElement('canvas');
  canvas.width=Math.round(b.frame.width*scale);canvas.height=Math.round(h*scale);
  const ctx=canvas.getContext('2d');if(!ctx)return;
  ctx.scale(scale,scale);paintStrokes(ctx,b.strokes,b.frame.width,false);
  try{b.src.value=canvas.toDataURL('image/png')}catch{}
 });
 await nextTick();
 emit('ready');
});
</script>
<template>
 <div ref="root" class="print-notes" aria-hidden="true">
  <header class="pn-head"><strong>{{title}}</strong><span v-if="subtitle">{{subtitle}}</span><span>MauryaHub · annotated questions ({{blocks.length}})</span></header>
  <article v-for="(b,i) in blocks" :key="b.question.id" class="pn-q" :style="{width:b.frame.width+'px',zoom:b.zoom}">
   <div class="pn-qhead">Q{{b.question.number||i+1}}<span v-if="b.question.marks!=null"> · {{b.question.marks}} marks</span><span v-if="b.outcome" class="pn-outcome" :class="'pn-'+String(b.outcome).toLowerCase()">{{b.outcome}}</span></div>
   <div v-if="b.question.passage&&b.frame.kind==='c'" class="pn-passage"><strong>Common passage / data</strong><QuestionContent :text="b.question.passage" :images="(b.question.images||[]).filter(img=>img.token&&b.question.passage.includes('[[IMAGE:'+img.token+']]'))"/></div>
   <div :ref="el=>frames[i]=el" class="pn-frame">
    <div v-if="b.question.passage&&b.frame.kind==='l'" class="pn-passage"><strong>Common passage / data</strong><QuestionContent :text="b.question.passage" :images="(b.question.images||[]).filter(img=>img.token&&b.question.passage.includes('[[IMAGE:'+img.token+']]'))"/></div>
    <div class="question-content pn-content">
     <div v-if="b.frame.kind==='c'" class="question-meta"><span>{{String(b.question.kind||'').replace('_',' / ')}}</span><span>{{b.question.marks==null?'Marks not specified':'+'+b.question.marks+' marks'}}</span><span v-if="b.question.negative_marks">−{{b.question.negative_marks}} incorrect</span></div>
     <QuestionContent :text="b.question.text" :images="(b.question.images||[]).filter(img=>!img.option_key&&!(b.question.passage&&img.token&&b.question.passage.includes('[[IMAGE:'+img.token+']]')))" class="question-stem"/>
     <div v-if="choice(b.question)" class="options">
      <div v-for="(o,oi) in b.question.options" :key="o.key" class="option" :class="{chosen:chosen(b,o.key),'pn-right':right(b,o.key)}"><span class="option-key" :class="{'option-key-square':b.question.kind==='MSQ'}">{{String.fromCharCode(65+oi)}}</span><div><QuestionContent :text="o.text" :images="(b.question.images||[]).filter(img=>img.option_key===o.key)"/></div></div>
     </div>
     <div v-else class="pn-answer">Your answer: <strong>{{shown(b.question,b.answer)}}</strong></div>
    </div>
    <img v-if="b.src.value" :src="b.src.value" class="pn-ink" alt="">
   </div>
   <p v-if="choice(b.question)||b.showCorrect" class="pn-foot"><template v-if="choice(b.question)">Your answer: <strong>{{shown(b.question,b.answer)}}</strong></template><template v-if="choice(b.question)&&b.showCorrect"> · </template><template v-if="b.showCorrect">Correct: <strong>{{correctText(b.question)}}</strong></template></p>
  </article>
 </div>
</template>
<style>
.print-notes{position:absolute;left:-20000px;top:0;width:760px;background:#fff;color:#222;font-family:inherit}
.pn-head{display:flex;flex-direction:column;gap:2px;border-bottom:2px solid #5187bc;padding:0 0 8px;margin-bottom:12px;font-size:13px;color:#444}
.pn-head strong{font-size:18px;color:#111}
.pn-q{position:relative;border:1px solid #cdd6e2;border-radius:6px;margin:0 0 14px;background:#fff;break-inside:avoid;page-break-inside:avoid}
.pn-qhead{display:flex;gap:8px;align-items:center;padding:8px 16px;border-bottom:1px solid #e2e7ef;font-weight:700;font-size:14px;color:#1d3557}
.pn-outcome{margin-left:auto;font-size:11px;padding:2px 8px;border-radius:999px;background:#eef1f5;color:#445}
.pn-correct{background:#e7f5ec;color:#186c36}.pn-incorrect{background:#fff0ef;color:#942a25}.pn-partial{background:#fff6e0;color:#7a5600}
.pn-passage{padding:10px 16px;border-bottom:1px dashed #d5dce6;font-size:14px;background:#fafbfd}
.pn-passage>strong{display:block;font-size:12px;color:#555;margin-bottom:4px}
.pn-frame{position:relative}
.print-notes .pn-content{overflow:visible;flex:none;background:#fff!important;color:#222!important}
.print-notes .option{display:flex;background:#fff!important;color:#222!important}
.print-notes .option.chosen{background:#e7f3ff!important;border-color:#5187bc!important}
.print-notes .option.pn-right{border-color:#23934e!important;box-shadow:inset 3px 0 0 #23934e}
.pn-answer{margin-top:10px;padding:8px 10px;border:1px solid #cdd6e2;border-radius:4px;font-size:15px}
.pn-ink{position:absolute;left:0;top:0;width:100%;height:auto;pointer-events:none}
.pn-foot{margin:0;padding:8px 16px;border-top:1px solid #e2e7ef;font-size:13px;color:#333}
@media print{
 @page{size:A4;margin:12mm}
 html.pn-printing body>*:not(.print-notes-host){display:none!important}
 html.pn-printing .print-notes{position:static;left:auto;width:auto}
 html.pn-printing,html.pn-printing body{background:#fff!important}
 .pn-q{box-shadow:none}
}
</style>
