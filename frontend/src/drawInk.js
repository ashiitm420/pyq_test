// Pure helpers for the on-question draw layer. Ink lives only in this browser:
// no API calls, no server storage. Strokes are kept per question id.
export const LASER_FADE_MS=3000;
export const PEN_COLORS=[
 {id:'ink',label:'Dark pen'},
 {id:'#d62828',label:'Red pen'},
 {id:'#1f6fd1',label:'Blue pen'},
 {id:'#1f8f4e',label:'Green pen'},
];
const PREFIX='pyq-draw-v1-';
const MAX_BYTES=1500000;           // keep localStorage small even on very long sessions
const MAX_AGE_MS=7*24*3600*1000;   // stale attempts are pruned on the next visit
const MIN_STEP=1.5;                // CSS px between stored points

export const storageKey=attemptId=>PREFIX+attemptId;

// The dark pen follows the theme so it stays readable in dark mode.
export function resolveColor(c,dark){return c==='ink'?(dark?'#e8eef6':'#172943'):c}

// Laser opacity: 1 while drawing, then a linear fade to 0 over LASER_FADE_MS.
export function laserAlpha(end,now){
 if(end==null)return 1;
 const t=(now-end)/LASER_FADE_MS;
 return t>=1?0:Math.max(0,1-t);
}

// Drop points that add no visible detail; keeps storage and repaint cheap.
export function shouldAdd(points,x,y,scaleX=1){
 const last=points.at(-1);
 if(!last)return true;
 return Math.hypot((x-last[0])*scaleX,y-last[1])>=MIN_STEP;
}

export function round(stroke){
 return {...stroke,p:stroke.p.map(([x,y])=>[Math.round(x*10000)/10000,Math.round(y*10)/10])};
}

export function loadInk(key,store=globalThis.localStorage){
 try{
  const data=JSON.parse(store?.getItem(key)||'null');
  if(data&&data.v===1&&data.q&&typeof data.q==='object')return data.q;
 }catch{}
 return {};
}

// Returns false when the ink was too large or storage refused it.
export function saveInk(key,ink,store=globalThis.localStorage,now=Date.now()){
 const q={};
 for(const [id,strokes] of Object.entries(ink))if(Array.isArray(strokes)&&strokes.length)q[id]=strokes;
 try{
  if(!Object.keys(q).length){store?.removeItem(key);return true}
  const text=JSON.stringify({v:1,t:now,q});
  if(text.length>MAX_BYTES)return false;
  store?.setItem(key,text);return true;
 }catch{return false}
}

export function pruneOldInk(store=globalThis.localStorage,now=Date.now()){
 try{
  const stale=[];
  for(let i=0;i<store.length;i++){
   const k=store.key(i);
   if(!k||!k.startsWith(PREFIX))continue;
   try{const t=JSON.parse(store.getItem(k)||'{}').t;if(!t||now-t>MAX_AGE_MS)stale.push(k)}catch{stale.push(k)}
  }
  stale.forEach(k=>store.removeItem(k));
  return stale.length;
 }catch{return 0}
}

export function clearInk(attemptId,store=globalThis.localStorage){try{store?.removeItem(storageKey(attemptId))}catch{}}
