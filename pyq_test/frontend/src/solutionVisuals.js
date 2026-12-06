// Lazy loader for step-by-step solution diagrams.
//
// Nothing here runs until a student presses "Step-by-step diagram". Each paper's
// diagrams are ONE small gzip file (about 10 KB). The browser reads it straight
// from R2 when a signed URL is offered, and falls back to the site's proxy route
// otherwise. Mermaid (about 240 KB gzip, browser-cached) comes from jsDelivr,
// so Render, Supabase and the service worker never carry diagram bytes.

export const MERMAID_URL='https://cdn.jsdelivr.net/npm/mermaid@11.17.2/dist/mermaid.esm.min.mjs';

const papers=new Map(); // paper_id -> Promise<Map<question_id, {version, visual}>>
let mermaidPromise=null;
let renderCount=0;

async function gunzipJson(response){
  const bytes=new Uint8Array(await response.arrayBuffer());
  // R2 returns the stored gzip bytes as-is; the proxy route sends them with
  // Content-Encoding: gzip, so the browser has already decompressed them.
  if(bytes[0]===0x1f&&bytes[1]===0x8b){
    if(typeof DecompressionStream==='undefined')throw new Error('gzip unsupported');
    const stream=new Response(bytes).body.pipeThrough(new DecompressionStream('gzip'));
    return JSON.parse(await new Response(stream).text());
  }
  return JSON.parse(new TextDecoder().decode(bytes));
}

async function fetchFile(file,fetcher){
  if(file.url){
    try{
      const r=await fetcher(file.url,{credentials:'omit',mode:'cors'});
      if(r.ok)return await gunzipJson(r);
    }catch{/* CORS not enabled on the bucket yet: use the proxy route. */}
  }
  const r=await fetcher(file.fallback,{credentials:'same-origin'});
  if(!r.ok)throw new Error('Diagram file unavailable');
  return gunzipJson(r);
}

export function loadPaperVisuals(paperId,fetcher=(...args)=>fetch(...args)){
  const key=Number(paperId);
  if(papers.has(key))return papers.get(key);
  const promise=(async()=>{
    const r=await fetcher(`/api/papers/${key}/solution-visuals`,{credentials:'same-origin'});
    if(!r.ok)throw new Error('Diagram index unavailable');
    const index=await r.json();
    const merged=new Map();
    for(const file of (index.files||[]).slice(0,10)){
      const data=await fetchFile(file,fetcher);
      for(const [qid,entry] of Object.entries(data?.questions||{}))merged.set(Number(qid),entry);
    }
    return merged;
  })();
  papers.set(key,promise);
  promise.catch(()=>papers.delete(key)); // allow a retry after a failure
  while(papers.size>20)papers.delete(papers.keys().next().value);
  return promise;
}

export async function questionVisual(paperId,questionId,fetcher){
  const map=await loadPaperVisuals(paperId,fetcher);
  return map.get(Number(questionId))?.visual||null;
}

export function loadMermaid(importer=url=>import(/* @vite-ignore */ url)){
  if(!mermaidPromise){
    mermaidPromise=importer(MERMAID_URL).then(m=>{
      const mermaid=m.default||m;
      mermaid.initialize({startOnLoad:false,securityLevel:'strict',theme:'base',flowchart:{htmlLabels:true,curve:'basis'},fontFamily:'inherit'});
      return mermaid;
    });
    mermaidPromise.catch(()=>{mermaidPromise=null});
  }
  return mermaidPromise;
}

export async function renderDiagram(code,importer){
  const mermaid=await loadMermaid(importer);
  const {svg}=await mermaid.render('pyqv'+(++renderCount),code);
  return svg;
}

export function _resetForTests(){papers.clear();mermaidPromise=null;renderCount=0}
