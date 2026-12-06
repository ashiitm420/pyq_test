import {it,expect,vi,afterEach} from 'vitest';import {mount,flushPromises} from '@vue/test-utils';import {gzipSync} from 'node:zlib';
import {loadPaperVisuals,questionVisual,loadMermaid,MERMAID_URL,_resetForTests} from '../src/solutionVisuals';
const mocks=vi.hoisted(()=>({api:vi.fn(),render:vi.fn()}));
vi.mock('../src/api',()=>({api:mocks.api}));
afterEach(()=>{vi.restoreAllMocks();mocks.api.mockReset();mocks.render.mockReset();_resetForTests()});

const visual={type:'stepwise',renderer:'mermaid',legend:[{label:'Solved',color:'#bbf7d0',border:'#16a34a'}],steps:[{title:'Step 1 — Expand S',text:'Pick B.',lists:{OPEN:['B (h=2)']},diagram:{type:'mermaid',code:'flowchart TB\n S --- B'}},{title:'Step 2 — Goal',text:'Done.',diagram:{type:'mermaid',code:'flowchart TB\n B --- G'}}]};
const file={format:'pyq-solution-visuals-v1',paper_id:7,questions:{'42':{version:'v',visual}}};
const json=body=>new Response(JSON.stringify(body),{status:200,headers:{'Content-Type':'application/json'}});

it('reads the signed R2 gzip file directly and caches one request per paper',async()=>{
  const fetcher=vi.fn(async url=>url.startsWith('/api/papers/7/solution-visuals')?json({files:[{url:'https://acct.r2.cloudflarestorage.com/x.json.gz?sig',fallback:'/api/papers/7/solution-visual-files/a.json.gz'}]}):new Response(gzipSync(JSON.stringify(file)),{status:200}));
  expect((await questionVisual(7,42,fetcher)).steps).toHaveLength(2);
  expect(await questionVisual(7,99,fetcher)).toBe(null);
  expect(fetcher).toHaveBeenCalledTimes(2);
  expect(fetcher.mock.calls[1][0]).toContain('r2.cloudflarestorage.com');
});

it('falls back to the proxy route when R2 blocks cross-origin reads',async()=>{
  const fetcher=vi.fn(async url=>{if(url.includes('r2.cloudflarestorage.com'))throw new TypeError('CORS');return url.endsWith('/solution-visuals')?json({files:[{url:'https://acct.r2.cloudflarestorage.com/x',fallback:'/api/papers/7/solution-visual-files/a.json.gz'}]}):json(file)});
  const map=await loadPaperVisuals(7,fetcher);
  expect(map.get(42).visual.steps[0].title).toContain('Expand');
  expect(fetcher.mock.calls.map(c=>c[0])).toEqual(['/api/papers/7/solution-visuals','https://acct.r2.cloudflarestorage.com/x','/api/papers/7/solution-visual-files/a.json.gz']);
});

it('retries after a failed index request instead of caching the failure',async()=>{
  const fetcher=vi.fn().mockResolvedValueOnce(new Response('{}',{status:503})).mockResolvedValueOnce(json({files:[]}));
  await expect(loadPaperVisuals(8,fetcher)).rejects.toThrow();
  expect((await loadPaperVisuals(8,fetcher)).size).toBe(0);
});

it('imports Mermaid lazily from the pinned CDN build in strict mode',async()=>{
  const initialize=vi.fn();const importer=vi.fn(async()=>({default:{initialize,render:vi.fn()}}));
  await loadMermaid(importer);await loadMermaid(importer);
  expect(importer).toHaveBeenCalledTimes(1);expect(importer).toHaveBeenCalledWith(MERMAID_URL);
  expect(MERMAID_URL).toMatch(/^https:\/\/cdn\.jsdelivr\.net\/npm\/mermaid@\d+\.\d+\.\d+\//);
  expect(initialize.mock.calls[0][0].securityLevel).toBe('strict');
});

it('shows the button only for solutions with a diagram and loads nothing until clicked',async()=>{
  vi.doMock('../src/solutionVisuals',()=>({questionVisual:vi.fn(async()=>visual),renderDiagram:mocks.render}));
  mocks.render.mockImplementation(async code=>`<svg data-code="${code.includes('G')?'2':'1'}"></svg>`);
  const {default:SavedAISolution}=await import('../src/SavedAISolution.vue?visual');
  const plain=mount(SavedAISolution,{props:{attemptId:1,questionId:42,saved:{available:true,text:'Text only.'}}});
  await flushPromises();expect(plain.text()).not.toContain('Step-by-step');plain.unmount();
  const w=mount(SavedAISolution,{props:{attemptId:1,questionId:42,saved:{available:true,text:'Explained.',visual:{paper_id:7,steps:2}}}});
  await vi.waitFor(()=>expect(w.find('.visual-toggle').exists()).toBe(true));
  const toggle=w.find('.visual-toggle');expect(toggle.text()).toContain('2 steps');expect(mocks.render).not.toHaveBeenCalled();
  await toggle.trigger('click');await vi.waitFor(()=>expect(w.find('svg[data-code="1"]').exists()).toBe(true));
  expect(w.text()).toContain('Step 1 — Expand S');expect(w.text()).toContain('B (h=2)');expect(w.find('svg[data-code="1"]').exists()).toBe(true);
  await w.findAll('button').find(b=>b.text().startsWith('Next')).trigger('click');await flushPromises();
  expect(w.text()).toContain('Step 2 of 2');expect(w.find('svg[data-code="2"]').exists()).toBe(true);
  await w.findAll('button').find(b=>b.text().startsWith('← Previous')).trigger('click');await flushPromises();
  expect(mocks.render).toHaveBeenCalledTimes(2); // step 1 SVG reused from memory
  expect(mocks.api).not.toHaveBeenCalled();
  w.unmount();vi.doUnmock('../src/solutionVisuals');
});
