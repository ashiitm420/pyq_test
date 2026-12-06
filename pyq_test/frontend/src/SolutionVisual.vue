<script setup>
// Step-by-step diagram for one published solution. Loads nothing until opened.
import {ref,computed,watch} from 'vue';
import MathText from './MathText.vue';
import {questionVisual,renderDiagram} from './solutionVisuals';
const props=defineProps({paperId:Number,questionId:Number,steps:Number});
const open=ref(false),loading=ref(false),error=ref(''),visual=ref(null),index=ref(0),svg=ref(''),drawing=ref(false);
const svgCache=new Map();let generation=0;
const step=computed(()=>visual.value?.steps?.[index.value]||null);
const total=computed(()=>visual.value?.steps?.length||props.steps||0);
watch(()=>[props.paperId,props.questionId],()=>{open.value=false;visual.value=null;svg.value='';svgCache.clear();index.value=0;error.value=''});
async function toggle(){
  open.value=!open.value;
  if(!open.value||visual.value)return;
  loading.value=true;error.value='';
  try{
    visual.value=await questionVisual(props.paperId,props.questionId);
    if(!visual.value)throw new Error('missing');
    await draw();
  }catch{error.value='Diagram could not load. The written solution above is complete.';open.value=true}
  finally{loading.value=false}
}
async function draw(){
  const n=++generation,i=index.value,code=step.value?.diagram?.code;if(!code)return;
  if(svgCache.has(i)){svg.value=svgCache.get(i);return}
  drawing.value=true;
  try{const out=await renderDiagram(code);svgCache.set(i,out);if(n===generation)svg.value=out}
  catch{if(n===generation){svg.value='';error.value='This step could not be drawn. Its explanation is still shown.'}}
  finally{if(n===generation)drawing.value=false}
}
function go(k){if(!visual.value||k<0||k>=total.value||k===index.value)return;index.value=k;error.value='';draw()}
function key(e){if(e.key==='ArrowRight'){e.preventDefault();go(index.value+1)}if(e.key==='ArrowLeft'){e.preventDefault();go(index.value-1)}}
</script>
<template>
<div class="solution-visual">
  <button type="button" class="btn btn-light btn-sm visual-toggle" :aria-expanded="open" @click="toggle">{{open?'Hide step-by-step diagram':`Step-by-step diagram · ${steps} steps`}}</button>
  <section v-if="open" class="visual-panel" tabindex="0" aria-label="Step-by-step diagram" @keydown="key">
    <p v-if="loading" class="small muted" role="status">Loading diagram…</p>
    <p v-else-if="error&&!step" class="small muted">{{error}}</p>
    <template v-if="step">
      <div v-if="visual.legend?.length" class="visual-legend"><span v-for="l in visual.legend" :key="l.label"><i :style="{background:l.color,borderColor:l.border||l.color}"></i>{{l.label}}</span></div>
      <div class="visual-body">
        <div class="visual-diagram" role="img" :aria-label="step.title"><p v-if="drawing" class="small muted" role="status">Drawing…</p><div v-else-if="svg" class="visual-svg" v-html="svg"></div><p v-else-if="error" class="small muted">{{error}}</p></div>
        <div class="visual-copy">
          <p class="visual-title">{{step.title}}</p>
          <MathText class="visual-text" :text="step.text"/>
          <div v-if="step.lists" class="visual-lists"><div v-for="(items,name) in step.lists" :key="name"><b>{{name}}</b><span v-if="!items.length" class="muted">empty</span><span v-for="(x,k) in items" :key="k" class="visual-chip">{{x}}</span></div></div>
        </div>
      </div>
      <div v-if="total>1" class="visual-nav"><button type="button" class="btn btn-light btn-sm" :disabled="index===0" @click="go(index-1)">← Previous</button><button type="button" class="btn btn-primary btn-sm" :disabled="index===total-1" @click="go(index+1)">Next →</button><span class="small muted">Step {{index+1}} of {{total}}</span><span class="visual-dots"><button v-for="k in total" :key="k" type="button" :aria-label="'Step '+k" :aria-current="k-1===index?'step':undefined" @click="go(k-1)"></button></span></div>
    </template>
  </section>
</div>
</template>
<style scoped>
.solution-visual{margin-top:.75rem}
.visual-panel{border:1px solid var(--bs-border-color,#e5e7eb);border-radius:12px;padding:12px;margin-top:.6rem;outline:none}
.visual-legend{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:.8rem;opacity:.85;margin-bottom:8px}
.visual-legend span{display:inline-flex;align-items:center;gap:6px}.visual-legend i{width:13px;height:13px;border-radius:4px;border:2px solid}
.visual-body{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:16px;align-items:start}
@media(max-width:820px){.visual-body{grid-template-columns:1fr}}
.visual-diagram{border:1px solid var(--bs-border-color,#e5e7eb);border-radius:10px;background:#fff;padding:8px;min-height:180px;max-height:620px;overflow:auto;display:flex;align-items:center;justify-content:center}
.visual-svg{width:100%;display:flex;justify-content:center}.visual-svg :deep(svg){max-width:100%;height:auto}
.visual-title{font-weight:650;color:#c2410c;margin:0 0 6px}
.visual-text{display:block;white-space:pre-wrap;line-height:1.65}
.visual-lists{display:grid;gap:6px;margin-top:10px;font-size:.86rem}.visual-lists b{margin-right:6px}
.visual-chip{display:inline-block;padding:0 8px;margin:2px 4px 2px 0;border-radius:999px;font-size:.8rem;border:1px solid #93c5fd;background:#eff6ff;color:#1e3a8a}
.visual-nav{display:flex;align-items:center;gap:8px;margin-top:10px;flex-wrap:wrap}
.visual-dots{display:flex;gap:5px;margin-left:auto}.visual-dots button{width:10px;height:10px;padding:0;border:0;border-radius:50%;background:#d1d5db}.visual-dots button[aria-current=step]{background:#ea580c}
</style>
