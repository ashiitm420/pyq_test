<script setup>
// Full-screen zoom for an already-drawn diagram: no network, no re-render.
// Wheel / buttons / pinch to zoom, drag to move, Esc or ✕ to close.
import {ref,onMounted,onBeforeUnmount} from 'vue';
const props=defineProps({svg:String,title:String,dark:Boolean});const emit=defineEmits(['close']);
const scale=ref(1),x=ref(0),y=ref(0),closeBtn=ref();
const pointers=new Map();let start=null,previousOverflow='';
const clamp=v=>Math.min(6,Math.max(.5,v));
function zoomBy(f){scale.value=clamp(scale.value*f)}
function reset(){scale.value=1;x.value=0;y.value=0}
function wheel(e){e.preventDefault();zoomBy(e.deltaY<0?1.15:1/1.15)}
function down(e){e.currentTarget.setPointerCapture?.(e.pointerId);pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});start=snapshot()}
function move(e){
  if(!pointers.has(e.pointerId))return;
  pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
  const pts=[...pointers.values()];
  if(pts.length===1&&start?.pts.length===1){x.value=start.x+pts[0].x-start.pts[0].x;y.value=start.y+pts[0].y-start.pts[0].y}
  else if(pts.length===2&&start?.pts.length===2){scale.value=clamp(start.scale*distance(pts)/distance(start.pts))}
}
function up(e){pointers.delete(e.pointerId);start=pointers.size?snapshot():null}
function snapshot(){return {x:x.value,y:y.value,scale:scale.value,pts:[...pointers.values()].map(p=>({...p}))}}
function distance([a,b]){return Math.hypot(a.x-b.x,a.y-b.y)||1}
function key(e){if(e.key==='Escape')emit('close');if(e.key==='+'||e.key==='=')zoomBy(1.2);if(e.key==='-')zoomBy(1/1.2);if(e.key==='0')reset()}
onMounted(()=>{previousOverflow=document.body.style.overflow;document.body.style.overflow='hidden';window.addEventListener('keydown',key);closeBtn.value?.focus()});
onBeforeUnmount(()=>{document.body.style.overflow=previousOverflow;window.removeEventListener('keydown',key)});
</script>
<template>
<Teleport to="body">
  <div class="diagram-zoom" :class="{dark}" role="dialog" aria-modal="true" :aria-label="title" @click.self="emit('close')">
    <div class="zoom-bar"><span class="zoom-title">{{title}}</span><span class="zoom-actions"><button type="button" aria-label="Zoom out" @click="zoomBy(1/1.25)">−</button><button type="button" aria-label="Reset zoom" @click="reset">{{Math.round(scale*100)}}%</button><button type="button" aria-label="Zoom in" @click="zoomBy(1.25)">+</button><button ref="closeBtn" type="button" aria-label="Close" @click="emit('close')">✕</button></span></div>
    <div class="zoom-stage" @wheel="wheel" @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up" @pointerleave="up">
      <div class="zoom-content" :style="{transform:`translate(${x}px,${y}px) scale(${scale})`}" v-html="svg"></div>
    </div>
    <p class="zoom-help">Pinch or scroll to zoom · drag to move · Esc to close</p>
  </div>
</Teleport>
</template>
<style scoped>
.diagram-zoom{position:fixed;inset:0;z-index:2000;background:rgba(15,23,42,.82);display:flex;flex-direction:column;padding:10px}
.zoom-bar{display:flex;align-items:center;justify-content:space-between;gap:10px;color:#fff;padding:4px 6px}
.zoom-title{font-weight:650;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.zoom-actions{display:flex;gap:6px;flex-shrink:0}
.zoom-actions button{min-width:40px;height:36px;border-radius:8px;border:1px solid rgba(255,255,255,.35);background:rgba(255,255,255,.12);color:#fff;font-size:1rem;cursor:pointer}
.zoom-stage{flex:1;overflow:hidden;border-radius:12px;background:#fff;touch-action:none;cursor:grab;display:flex;align-items:center;justify-content:center}
.dark .zoom-stage{background:#111827}
.zoom-stage:active{cursor:grabbing}
.zoom-content{transform-origin:center center;width:100%;height:100%;display:flex;align-items:center;justify-content:center;padding:12px;box-sizing:border-box}
.zoom-content :deep(svg){width:100%!important;height:100%;max-width:none!important;max-height:100%}
.zoom-help{color:#cbd5e1;font-size:.8rem;text-align:center;margin:6px 0 0}
</style>
