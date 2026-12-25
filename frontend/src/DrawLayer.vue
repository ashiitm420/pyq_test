<script setup>
// Draw directly on the question. Mounted only while draw mode is on, so it costs
// nothing for anyone who never opens it. Ink is stored per question in this browser.
import {ref,onMounted,onUnmounted,watch,nextTick} from 'vue';
import {X,Undo2,Eraser,Trash2,FileDown} from 'lucide-vue-next';
import {PEN_COLORS,LASER_FADE_MS,resolveColor,laserAlpha,shouldAdd,round,loadInk,saveInk,pruneOldInk} from './drawInk.js';
const props=defineProps({storageKey:{type:String,required:true},questionId:{type:[Number,String],required:true},host:{type:Object,default:null}});
const emit=defineEmits(['close','export']);
const canvas=ref(null),box=ref({top:0,left:0,width:0,height:0}),color=ref('ink'),mode=ref('pen'),notice=ref('');
const ink=loadInk(props.storageKey);const undoStack=new Map();
let ctx=null,target=null,scroller=null,ro=null,cur=null,lasers=[],raf=0,paintQueued=false,saveTimer=0,pan=null,dpr=1;
const pointers=new Map();
const dark=()=>document.documentElement.dataset.theme==='dark';
const strokes=()=>ink[props.questionId]||(ink[props.questionId]=[]);
const stack=()=>{if(!undoStack.has(props.questionId))undoStack.set(props.questionId,[]);return undoStack.get(props.questionId)};

function pickScroller(){
 const candidates=[props.host?.querySelector('.question-content'),props.host?.querySelector('.comprehension-layout')].filter(Boolean);
 return candidates.find(el=>{const o=getComputedStyle(el).overflowY;return (o==='auto'||o==='scroll')&&el.scrollHeight>el.clientHeight+1})||candidates[0]||null;
}
function measure(){
 if(!props.host)return;
 target=props.host.querySelector('.comprehension-layout')||props.host.querySelector('.question-content');
 if(!target)return;
 const next=pickScroller();
 if(next!==scroller){scroller?.removeEventListener('scroll',queuePaint);scroller=next;scroller?.addEventListener('scroll',queuePaint,{passive:true})}
 const h=props.host.getBoundingClientRect(),t=target.getBoundingClientRect();
 box.value={top:t.top-h.top+props.host.scrollTop,left:t.left-h.left+props.host.scrollLeft,width:t.width,height:t.height};
 nextTick(()=>{
  const c=canvas.value;if(!c)return;dpr=window.devicePixelRatio||1;
  c.width=Math.max(1,Math.round(t.width*dpr));c.height=Math.max(1,Math.round(t.height*dpr));
  ctx=c.getContext('2d');paint();
 });
}
// Strokes are stored in the scroller's content space (x as a fraction of its width,
// y in px from its top) so ink stays on the same line when the question scrolls.
function frame(){
 const c=canvas.value.getBoundingClientRect(),s=(scroller||canvas.value).getBoundingClientRect();
 return {ox:s.left-c.left,oy:s.top-c.top-(scroller?.scrollTop||0),w:s.width||c.width};
}
function toContent(e){
 const s=(scroller||canvas.value).getBoundingClientRect();
 return [(e.clientX-s.left)/(s.width||1),e.clientY-s.top+(scroller?.scrollTop||0)];
}
function trace(s,f){
 ctx.beginPath();
 s.p.forEach(([x,y],i)=>{const vx=f.ox+x*f.w,vy=f.oy+y;i?ctx.lineTo(vx,vy):ctx.moveTo(vx,vy)});
 if(s.p.length===1){const [x,y]=s.p[0];ctx.lineTo(f.ox+x*f.w+0.01,f.oy+y)}
}
function drawStroke(s,f){
 ctx.save();ctx.globalCompositeOperation=s.e?'destination-out':'source-over';
 ctx.strokeStyle=resolveColor(s.c,dark());ctx.lineWidth=s.w;ctx.lineCap='round';ctx.lineJoin='round';
 trace(s,f);ctx.stroke();ctx.restore();
}
function drawLaser(s,f,alpha){
 ctx.save();ctx.globalAlpha=alpha;ctx.strokeStyle='#ff2020';ctx.lineWidth=3;ctx.lineCap='round';ctx.lineJoin='round';
 ctx.shadowColor='#ff2020';ctx.shadowBlur=8;trace(s,f);ctx.stroke();ctx.restore();
}
function paint(){
 paintQueued=false;if(!ctx||!canvas.value)return;
 ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,canvas.value.width,canvas.value.height);ctx.setTransform(dpr,0,0,dpr,0,0);
 const f=frame();
 for(const s of strokes())drawStroke(s,f);
 if(cur&&!cur.laser)drawStroke(cur,f);
 const now=performance.now();
 lasers=lasers.filter(l=>laserAlpha(l.end,now)>0);
 for(const l of lasers)drawLaser(l,f,laserAlpha(l.end,now));
}
function queuePaint(){if(!paintQueued){paintQueued=true;requestAnimationFrame(paint)}}
// The fade loop runs only while a laser line is on screen.
function laserLoop(){paint();raf=lasers.length?requestAnimationFrame(laserLoop):0}
function kickLaser(){if(!raf)raf=requestAnimationFrame(laserLoop)}

function scrollBy(dy){if(scroller)scroller.scrollTop+=dy}
function wheel(e){e.preventDefault();scrollBy(e.deltaY)}
function down(e){
 if(e.pointerType==='mouse'&&e.button!==0)return;
 pointers.set(e.pointerId,e.clientY);
 try{canvas.value.setPointerCapture(e.pointerId)}catch{}
 if(pointers.size>=2){
  // Two fingers scroll the question instead of drawing.
  if(cur){if(cur.laser){cur.end=performance.now();kickLaser()}cur=null;queuePaint()}
  pan=avgY();return;
 }
 const laser=mode.value==='laser',erase=mode.value==='eraser';
 cur={c:color.value,w:erase?22:2.5,p:[toContent(e)],...(erase?{e:1}:{}),...(laser?{laser:true,end:null}:{})};
 if(laser){lasers.push(cur);kickLaser()}else queuePaint();
 e.preventDefault();
}
function avgY(){let t=0;for(const y of pointers.values())t+=y;return t/pointers.size}
function move(e){
 if(!pointers.has(e.pointerId))return;
 pointers.set(e.pointerId,e.clientY);
 if(pan!==null){const y=avgY();scrollBy(pan-y);pan=y;return}
 if(!cur)return;
 let samples=[];try{samples=e.getCoalescedEvents?.()||[]}catch{}
 if(!samples.length)samples=[e];
 const w=(scroller||canvas.value).getBoundingClientRect().width||1;
 for(const s of samples){const [x,y]=toContent(s);if(shouldAdd(cur.p,x,y,w))cur.p.push([x,y])}
 if(cur.laser)kickLaser();else queuePaint();
}
function up(e){
 pointers.delete(e.pointerId);
 if(pan!==null){if(pointers.size<2)pan=null;return}
 if(!cur)return;
 const done=cur;cur=null;
 if(done.laser){done.end=performance.now();kickLaser();return}
 const {laser,end,...clean}=done;
 // Remember the frame the ink was drawn in, so the PDF can lay the question out the same way.
 clean.sw=Math.round((scroller||canvas.value).getBoundingClientRect().width)||undefined;clean.k=scroller?.classList.contains('question-content')?'c':'l';
 strokes().push(round(clean));stack().push({type:'add'});
 queuePaint();scheduleSave();
}
function scheduleSave(){clearTimeout(saveTimer);saveTimer=setTimeout(save,400)}
function save(){clearTimeout(saveTimer);if(!saveInk(props.storageKey,ink))notice.value='Drawing is too large to keep after refresh; it stays until you leave this page.'}

function pickColor(c){color.value=c;mode.value='pen'}
function toggleMode(m){mode.value=mode.value===m?'pen':m}
function undo(){
 const action=stack().pop();if(!action)return;
 if(action.type==='add')strokes().pop();
 else if(action.type==='clear')ink[props.questionId]=action.before;
 queuePaint();scheduleSave();
}
function clearQuestion(){
 if(!strokes().length)return;
 stack().push({type:'clear',before:strokes().slice()});ink[props.questionId]=[];queuePaint();scheduleSave();
}
function key(e){if(e.key==='Escape'&&!e.target?.closest?.('input,textarea,[role="dialog"]')){e.preventDefault();emit('close')}}

watch(()=>props.questionId,()=>{cur=null;lasers=[];pan=null;pointers.clear();nextTick(measure)});
let themeObserver=null;
onMounted(()=>{
 pruneOldInk();
 measure();
 ro=new ResizeObserver(()=>measure());
 if(props.host)ro.observe(props.host);
 const t=props.host?.querySelector('.comprehension-layout');if(t)ro.observe(t);
 window.addEventListener('resize',measure);window.addEventListener('keydown',key);
 themeObserver=new MutationObserver(queuePaint);themeObserver.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
});
onUnmounted(()=>{
 save();cancelAnimationFrame(raf);ro?.disconnect();themeObserver?.disconnect();
 scroller?.removeEventListener('scroll',queuePaint);
 window.removeEventListener('resize',measure);window.removeEventListener('keydown',key);
});
defineExpose({undo,clearQuestion,pickColor,toggleMode,save,ink});
</script>
<template>
 <div class="draw-layer" :style="{top:box.top+'px',left:box.left+'px',width:box.width+'px',height:box.height+'px'}">
  <canvas ref="canvas" class="draw-canvas" :class="{'draw-laser':mode==='laser','draw-eraser':mode==='eraser'}" role="img" aria-label="Drawing on this question"
   @pointerdown="down" @pointermove="move" @pointerup="up" @pointercancel="up" @lostpointercapture="up" @wheel="wheel"></canvas>
  <div class="draw-toolbar" role="toolbar" aria-label="Draw tools">
   <button v-for="p in PEN_COLORS" :key="p.id" type="button" class="draw-tool" :class="{selected:mode==='pen'&&color===p.id}" :aria-label="p.label" :aria-pressed="mode==='pen'&&color===p.id" :title="p.label" @click="pickColor(p.id)"><span class="draw-swatch" :class="{'draw-swatch-ink':p.id==='ink'}" :style="p.id==='ink'?null:{background:p.id}"></span></button>
   <span class="draw-sep" aria-hidden="true"></span>
   <button type="button" class="draw-tool draw-laser-btn" :class="{selected:mode==='laser'}" :aria-pressed="mode==='laser'" title="Laser: disappears 3 seconds after you lift the pen" @click="toggleMode('laser')"><span class="draw-laser-dot" aria-hidden="true"></span>Laser</button>
   <button type="button" class="draw-tool" :class="{selected:mode==='eraser'}" :aria-pressed="mode==='eraser'" aria-label="Eraser" title="Eraser" @click="toggleMode('eraser')"><Eraser :size="16"/></button>
   <button type="button" class="draw-tool" aria-label="Undo" title="Undo" @click="undo"><Undo2 :size="16"/></button>
   <button type="button" class="draw-tool" aria-label="Clear this question" title="Clear this question" @click="clearQuestion"><Trash2 :size="16"/></button>
   <button type="button" class="draw-tool" aria-label="Export notes as PDF" title="Export annotated questions as PDF" @click="save();emit('export')"><FileDown :size="16"/><span class="draw-tool-text">PDF</span></button>
   <button type="button" class="draw-tool" aria-label="Exit draw mode" title="Exit draw (Esc)" @click="emit('close')"><X :size="16"/></button>
  </div>
  <p v-if="notice" class="draw-notice" role="status">{{notice}}</p>
 </div>
</template>
<style>
.draw-host{position:relative}
.draw-layer{position:absolute;z-index:5;outline:2px dashed #5187bc;outline-offset:-2px;pointer-events:none}
.draw-canvas{position:absolute;inset:0;width:100%;height:100%;touch-action:none;cursor:crosshair;pointer-events:auto}
.draw-canvas.draw-eraser{cursor:cell}
.draw-toolbar{position:absolute;top:8px;right:8px;display:flex;align-items:center;gap:4px;flex-wrap:wrap;justify-content:flex-end;max-width:calc(100% - 16px);background:#fff;border:1px solid #b9c6d8;border-radius:8px;padding:4px;box-shadow:0 4px 14px #14233b26;pointer-events:auto}
.draw-tool{display:inline-flex;align-items:center;justify-content:center;gap:5px;min-width:32px;height:32px;padding:0 7px;border:1px solid transparent;border-radius:6px;background:transparent;color:#28405f;font-size:12px;font-weight:600}
.draw-tool:hover{background:#eef3fa}
.draw-tool.selected{background:#e3edfb;border-color:#5187bc}
.draw-swatch{width:16px;height:16px;border-radius:50%;display:block;border:1px solid #0002}
.draw-swatch-ink{background:#172943}
.draw-laser-dot{width:10px;height:10px;border-radius:50%;background:#ff2020;box-shadow:0 0 6px #ff2020}
.draw-tool-text{font-size:12px}
.draw-sep{width:1px;height:22px;background:#d3dbe7;margin:0 2px}
.draw-notice{position:absolute;left:8px;bottom:8px;margin:0;background:#fff7e6;color:#7a5b16;border:1px solid #f0dfb8;border-radius:6px;padding:6px 10px;font-size:12px;pointer-events:auto}
.exam-tool-button.draw-active{background:#e3edfb;border-color:#5187bc;color:#1d4f8f}
[data-theme="dark"] .draw-toolbar{background:#1e2938;border-color:#435064}
[data-theme="dark"] .draw-tool{color:#e4eaf2}
[data-theme="dark"] .draw-tool:hover{background:#2a3749}
[data-theme="dark"] .draw-tool.selected{background:#22406a;border-color:#6aa2e0}
[data-theme="dark"] .draw-swatch-ink{background:#e8eef6}
@media(max-width:760px){.draw-toolbar{top:auto;bottom:8px;right:6px;gap:2px}.draw-tool{min-width:30px;height:30px;padding:0 5px}}
</style>
