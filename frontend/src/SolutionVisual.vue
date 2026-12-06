<script setup>
// Step-by-step diagram for one published solution. Loads nothing until the
// student shows intent; steps are drawn one at a time as they scroll into view.
import {ref,computed,watch,nextTick,onBeforeUnmount} from 'vue';
import MathText from './MathText.vue';
import DiagramZoom from './DiagramZoom.vue';
import {questionVisual,renderDiagram,loadMermaid,siteTheme} from './solutionVisuals';
const props=defineProps({paperId:Number,questionId:Number,steps:Number});
const open=ref(false),loading=ref(false),error=ref(''),visual=ref(null),active=ref(0),theme=ref(siteTheme());
const svgs=ref({}),failed=ref({}),zoom=ref(null),cards=ref([]);
const total=computed(()=>visual.value?.steps?.length||props.steps||0);
// The card already shows "Step n of N" / "Final answer"; drop a duplicate prefix.
const cleanTitle=t=>String(t||'').replace(/^\s*(?:(?:step|expansion)\s*\d+|final)\s*[—–:\-]\s*/i,'');
let observer=null,themeObserver=null,warm=null,generation=0;

function prewarm(){
  // Pointer/focus intent: start both downloads a moment before the click.
  if(warm)return;
  warm=Promise.allSettled([loadMermaid(),questionVisual(props.paperId,props.questionId)]);
}
function reset(){open.value=false;visual.value=null;svgs.value={};failed.value={};error.value='';active.value=0;warm=null;observer?.disconnect();observer=null}
watch(()=>[props.paperId,props.questionId],reset);

async function toggle(){
  open.value=!open.value;
  if(!open.value){observer?.disconnect();observer=null;return}
  if(!visual.value){
    loading.value=true;error.value='';
    try{visual.value=await questionVisual(props.paperId,props.questionId);if(!visual.value)throw new Error('missing')}
    catch{error.value='Diagram could not load. The written solution is complete.'}
    finally{loading.value=false}
  }
  if(visual.value){await nextTick();watchCards()}
}

async function draw(i){
  if(!visual.value||svgs.value[i]!==undefined)return;
  const n=generation,key=theme.value;
  svgs.value={...svgs.value,[i]:null};// null = drawing
  try{
    const svg=await renderDiagram(visual.value.steps[i].diagram.code,{theme:key});
    if(n===generation)svgs.value={...svgs.value,[i]:svg};
  }catch{
    if(n===generation){const next={...svgs.value};delete next[i];svgs.value=next;failed.value={...failed.value,[i]:true}}
  }
}

function watchCards(){
  observer?.disconnect();
  if(typeof IntersectionObserver==='undefined'){cards.value.forEach((_,i)=>draw(i));return}
  observer=new IntersectionObserver(entries=>{
    for(const e of entries){
      const i=Number(e.target.dataset.step);
      if(e.isIntersecting){draw(i);if(e.intersectionRatio>0.35)active.value=i}
    }
  },{rootMargin:'250px 0px',threshold:[0,0.35]});
  cards.value.forEach(el=>el&&observer.observe(el));
  draw(0);
}

function jump(i){active.value=i;cards.value[i]?.scrollIntoView({behavior:'smooth',block:'start'});draw(i)}

// Redraw in the matching colours when the site theme changes.
if(typeof MutationObserver!=='undefined'&&typeof document!=='undefined'){
  themeObserver=new MutationObserver(()=>{
    const next=siteTheme();if(next===theme.value)return;
    theme.value=next;generation++;svgs.value={};failed.value={};
    if(open.value&&visual.value)nextTick(watchCards);
  });
  themeObserver.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
}
onBeforeUnmount(()=>{observer?.disconnect();themeObserver?.disconnect()});
</script>
<template>
<div class="solution-visual" :class="{dark:theme==='dark'}">
  <button type="button" class="visual-toggle" :aria-expanded="open" @pointerenter="prewarm" @pointerdown="prewarm" @focus="prewarm" @click="toggle">
    <span aria-hidden="true">📊</span> {{open?'Hide step-by-step diagram':`Step-by-step diagram · ${steps} steps`}}
  </button>
  <section v-if="open" class="visual-panel" aria-label="Step-by-step diagram">
    <p v-if="loading" class="small muted" role="status">Loading diagram…</p>
    <p v-else-if="error" class="small muted">{{error}}</p>
    <template v-if="visual">
      <div class="visual-head">
        <div v-if="visual.legend?.length" class="visual-legend"><span v-for="l in visual.legend" :key="l.label"><i :style="{background:l.color,borderColor:l.border||l.color}"></i>{{l.label}}</span></div>
        <nav v-if="total>1" class="visual-chips" aria-label="Jump to step"><button v-for="(s,i) in visual.steps" :key="i" type="button" :class="{on:i===active,final:i===total-1}" :aria-current="i===active?'step':undefined" :title="cleanTitle(s.title)" @click="jump(i)">{{i===total-1?'✓':i+1}}</button></nav>
      </div>
      <article v-for="(s,i) in visual.steps" :key="i" :ref="el=>cards[i]=el" :data-step="i" class="visual-step" :class="{final:i===total-1&&total>1}">
        <header class="visual-step-head"><span class="visual-step-no">{{i===total-1&&total>1?'✅ Final answer':'Step '+(i+1)+' of '+total}}</span><h4 class="visual-title">{{cleanTitle(s.title)}}</h4></header>
        <div class="visual-body">
          <div class="visual-diagram">
            <button v-if="svgs[i]" type="button" class="visual-svg" :aria-label="'Zoom diagram: '+cleanTitle(s.title)" @click="zoom={svg:svgs[i],title:cleanTitle(s.title)}"><span v-html="svgs[i]"></span></button>
            <p v-else-if="failed[i]" class="small muted">This diagram could not be drawn. The explanation is still shown.</p>
            <p v-else class="small muted" role="status">Drawing…</p>
            <span v-if="svgs[i]" class="zoom-hint" aria-hidden="true">🔍 Tap the diagram to zoom</span>
          </div>
          <div class="visual-copy">
            <MathText class="visual-text" :text="s.text"/>
            <div v-if="s.lists" class="visual-lists"><div v-for="(items,name) in s.lists" :key="name"><b>{{name}}</b><span v-if="!items.length" class="muted">empty</span><span v-for="(x,k) in items" :key="k" class="visual-chip">{{x}}</span></div></div>
          </div>
        </div>
      </article>
    </template>
  </section>
  <DiagramZoom v-if="zoom" :svg="zoom.svg" :title="zoom.title" :dark="theme==='dark'" @close="zoom=null"/>
</div>
</template>
<style scoped>
.solution-visual{margin:.7rem 0}
.visual-toggle{display:inline-flex;align-items:center;gap:.45rem;font:inherit;font-weight:650;font-size:.95rem;padding:.5rem .95rem;border-radius:999px;border:2px solid #ea580c;background:linear-gradient(90deg,#fff7ed,#ffedd5);color:#9a3412;cursor:pointer;box-shadow:0 0 0 0 rgba(234,88,12,.35);animation:pulse 2.4s ease-out 2}
.visual-toggle:hover,.visual-toggle:focus-visible{background:#fed7aa;outline:none}
.dark .visual-toggle{background:#431407;color:#fed7aa;border-color:#fb923c}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(234,88,12,.4)}100%{box-shadow:0 0 0 10px rgba(234,88,12,0)}}
@media (prefers-reduced-motion:reduce){.visual-toggle{animation:none}}
.visual-panel{margin-top:.7rem}
.visual-head{padding:.4rem 0;display:flex;flex-wrap:wrap;gap:.5rem 1rem;align-items:center;justify-content:space-between;border-bottom:1px solid var(--bs-border-color,#e5e7eb)}
.visual-legend{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:.8rem;opacity:.9}
.visual-legend span{display:inline-flex;align-items:center;gap:6px}.visual-legend i{width:13px;height:13px;border-radius:4px;border:2px solid}
.visual-chips{display:flex;gap:5px;flex-wrap:wrap}
.visual-chips button{min-width:28px;height:28px;border-radius:999px;border:1px solid var(--bs-border-color,#d1d5db);background:transparent;color:inherit;font-size:.8rem;cursor:pointer}
.visual-chips button.on{background:#ea580c;border-color:#ea580c;color:#fff}.visual-chips button.final:not(.on){border-color:#16a34a;color:#16a34a}
.visual-step{border:1px solid var(--bs-border-color,#e5e7eb);border-radius:12px;padding:12px;margin-top:12px;scroll-margin-top:56px}
.visual-step.final{border:2px solid #16a34a;background:rgba(22,163,74,.05)}
.visual-step-head{margin-bottom:8px}.visual-step-no{font-size:.78rem;font-weight:700;letter-spacing:.02em;color:#c2410c}
.visual-step.final .visual-step-no{color:#15803d}
.visual-title{font-size:1rem;font-weight:650;margin:.15rem 0 0}
.visual-body{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:16px;align-items:start}
@media(max-width:820px){.visual-body{grid-template-columns:1fr}}
.visual-diagram{border:1px solid var(--bs-border-color,#e5e7eb);border-radius:10px;background:#fff;min-height:160px;display:flex;flex-direction:column;align-items:center;justify-content:center;overflow:hidden}
.dark .visual-diagram{background:#111827}
.visual-svg{all:unset;box-sizing:border-box;display:block;width:100%;padding:8px;cursor:zoom-in;position:relative}
.visual-svg:focus-visible{outline:2px solid #ea580c;outline-offset:-2px}
.visual-svg :deep(svg){display:block;max-width:100%;max-height:520px;height:auto;margin:0 auto}
.zoom-hint{align-self:flex-end;font-size:.72rem;margin:0 8px 6px;opacity:.7}
.visual-text{display:block;white-space:pre-wrap;line-height:1.65}
.visual-lists{display:grid;gap:6px;margin-top:10px;font-size:.86rem}.visual-lists b{margin-right:6px}
.visual-chip{display:inline-block;padding:0 8px;margin:2px 4px 2px 0;border-radius:999px;font-size:.8rem;border:1px solid #93c5fd;background:#eff6ff;color:#1e3a8a}
</style>
