// Keeps this site's browser storage from filling up. Scratch pads and question
// drawings are saved per attempt; old ones are dropped first, newest kept.
// Bookmarks and paper progress are never touched.
const DISPOSABLE=['pyq-scratch-v2-','pyq-draw-v1-'];
const KEEP_PER_KIND=10;

function attemptKeys(store){
 const rows=[];
 for(let i=0;i<store.length;i++){
  const key=store.key(i);const prefix=key&&DISPOSABLE.find(p=>key.startsWith(p));
  if(prefix)rows.push({key,prefix,id:Number(key.slice(prefix.length))||0});
 }
 return rows.sort((a,b)=>a.id-b.id);   // attempt ids grow over time: oldest first
}

// Drop the oldest attempt notes until the write fits. Returns how many were removed.
export function freeSpace(keepKey='',store=globalThis.localStorage,count=Infinity){
 let removed=0;
 try{for(const row of attemptKeys(store)){if(removed>=count)break;if(row.key===keepKey)continue;store.removeItem(row.key);removed++}}catch{}
 return removed;
}

// Light tidy-up at start: keep only the newest notes of each kind.
export function pruneStorage(store=globalThis.localStorage){
 let removed=0;
 try{
  const rows=attemptKeys(store);
  for(const prefix of DISPOSABLE){const mine=rows.filter(r=>r.prefix===prefix);for(const r of mine.slice(0,Math.max(0,mine.length-KEEP_PER_KIND))){store.removeItem(r.key);removed++}}
 }catch{}
 return removed;
}

// setItem that makes room once (oldest attempt notes) before giving up.
export function setWithRoom(key,text,store=globalThis.localStorage){
 try{store.setItem(key,text);return true}catch{}
 let removed=1;
 while(removed){removed=freeSpace(key,store,1);try{store.setItem(key,text);return true}catch{}}
 return false;
}
