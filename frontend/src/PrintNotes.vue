<script setup>
// Print view of the questions the student annotated. Built in the browser from data
// the page already has; the browser's own "Save as PDF" turns it into a file.
import {ref,onMounted,nextTick} from 'vue';
import QuestionContent from './QuestionContent.vue';
import {inkFrame,paintStrokes,slideZoom} from './drawInk.js';
import {answerText} from './utils.js';
const props=defineProps({title:{type:String,default:''},subtitle:{type:String,default:''},items:{type:Array,default:()=>[]},ink:{type:Object,default:()=>({})}});
const emit=defineEmits(['ready']);
const blocks=props.items.map(item=>{
 const strokes=props.ink[item.question.id]||props.ink[String(item.question.id)]||[];
 const frame=inkFrame(strokes,900);
 return {...item,strokes,frame,zoom:ref(1),tall:ref(false),src:ref('')};
});
const frames=ref([]),cards=ref([]);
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
 if(root.value)await waitImages(root.value,1000);   // ink images are data URLs: near-instant in browsers
 // Measure each question at its natural size, then scale it into its slide.
 blocks.forEach((b,i)=>{const el=cards.value[i];if(!el)return;const fit=slideZoom(b.frame.width,el.offsetHeight||1);b.zoom.value=fit.zoom;b.tall.value=fit.tall});
 await nextTick();
 emit('ready');
});
</script>
<template>
 <div ref="root" class="print-notes" aria-hidden="true">
  
  <section v-for="(b,i) in blocks" :key="b.question.id" class="pn-slide" :class="{'pn-tall':b.tall.value}">
  <article :ref="el=>cards[i]=el" class="pn-q" :style="{width:b.frame.width+'px',zoom:b.zoom.value}">
   <div class="pn-qhead"><span>Q{{b.question.number||i+1}}<span v-if="b.question.marks!=null"> · {{b.question.marks}} marks</span></span><span v-if="b.outcome" class="pn-outcome" :class="'pn-'+String(b.outcome).toLowerCase()">{{b.outcome}}</span><span class="pn-paper">{{title}}<template v-if="subtitle"> · {{subtitle}}</template> · {{i+1}}/{{blocks.length}}</span></div>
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
 </section>
 </div>
</template>
<style>
.print-notes{position:absolute;left:-20000px;top:0;width:1122px;background:#fff;color:#222;font-family:inherit;page:mh-notes}
.pn-slide{box-sizing:border-box;width:1122px;height:631px;padding:23px;display:flex;align-items:flex-start;justify-content:center;overflow:hidden;background:#fff;break-after:page;page-break-after:always}
.pn-slide:last-child{break-after:auto;page-break-after:auto}
.pn-slide.pn-tall{height:auto;min-height:631px;overflow:visible}
.pn-q{position:relative;border:1px solid #cdd6e2;border-radius:6px;background:#fff}
.pn-tall .pn-q{break-inside:auto}
.pn-qhead{display:flex;gap:10px;align-items:center;padding:8px 16px;border-bottom:1px solid #e2e7ef;font-weight:700;font-size:14px;color:#1d3557;background:#f3f7fc;border-radius:6px 6px 0 0}
.pn-paper{margin-left:auto;font-weight:500;font-size:12px;color:#64748b;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:60%}
.pn-outcome{font-size:11px;padding:2px 8px;border-radius:999px;background:#eef1f5;color:#445}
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
@page mh-notes{size:297mm 167mm;margin:0}
@media print{
 html.pn-printing body>*:not(.print-notes-host){display:none!important}
 html.pn-printing .print-notes{position:static;left:auto}
 html.pn-printing,html.pn-printing body{background:#fff!important;margin:0!important;padding:0!important}
 .pn-slide{width:297mm;height:167mm;-webkit-print-color-adjust:exact;print-color-adjust:exact}
 .pn-slide.pn-tall{height:auto;min-height:167mm}
}
</style>
