import {describe,it,expect,vi,beforeEach,afterEach} from 'vitest';
import {flushPromises,mount} from '@vue/test-utils';
const api=vi.fn(),go=vi.fn();
vi.mock('../src/api',async()=>{const {reactive}=await import('vue');return {api:(...a)=>api(...a),go:(...a)=>go(...a),session:reactive({user:null,csrf:'tok',storageWarning:'',notice:''})}});
import Exam from '../src/Exam.vue';
const now=()=>Date.now()/1000;
function bundle(deadline){return {id:9,paper_id:1,title:'Paper',mode:'exam',status:'ACTIVE',deadline,server_time:now(),expires_at:now()+9000,palette:[{question_id:11,state:'NOT_VISITED',number:'1'}],items:[{question:{id:11,kind:'MCQ',text:'Q',options:[{key:'A',text:'a'},{key:'B',text:'b'}],images:[]},answer:null,state:'NOT_VISITED'}]}}
let hidden=false;
beforeEach(()=>{api.mockReset();go.mockReset();hidden=false;Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>hidden?'hidden':'visible'});globalThis.fetch=vi.fn(()=>Promise.resolve({ok:true}))});
afterEach(()=>{vi.useRealTimers()});
describe('timed test pause',()=>{
 it('sends one keepalive pause after a minute hidden, and resyncs on return',async()=>{
  vi.useFakeTimers({toFake:['setTimeout','clearTimeout']});
  api.mockImplementation(async path=>path.includes('bootstrap')?bundle(now()+3600):{id:9,status:'ACTIVE',deadline:now()+3600,server_time:now(),expires_at:now()+9000});
  const w=mount(Exam,{props:{id:9}});await flushPromises();
  hidden=true;document.dispatchEvent(new Event('visibilitychange'));
  await vi.advanceTimersByTimeAsync(30000);expect(fetch).not.toHaveBeenCalled();     // short switch: nothing sent
  await vi.advanceTimersByTimeAsync(31000);
  expect(fetch).toHaveBeenCalledTimes(1);
  const [url,opts]=fetch.mock.calls[0];expect(url).toBe('/api/attempts/9/pause');expect(opts.keepalive).toBe(true);expect(opts.headers['X-CSRF-Token']).toBe('tok');
  api.mockClear();hidden=false;document.dispatchEvent(new Event('visibilitychange'));await flushPromises();
  expect(api).toHaveBeenCalledWith('/attempts/9/status');
  w.unmount();
 });
 it('a quick tab switch sends nothing',async()=>{
  vi.useFakeTimers({toFake:['setTimeout','clearTimeout']});
  api.mockImplementation(async()=>bundle(now()+3600));
  const w=mount(Exam,{props:{id:9}});await flushPromises();
  hidden=true;document.dispatchEvent(new Event('visibilitychange'));await vi.advanceTimersByTimeAsync(20000);
  hidden=false;document.dispatchEvent(new Event('visibilitychange'));await vi.advanceTimersByTimeAsync(120000);
  expect(fetch).not.toHaveBeenCalled();w.unmount();
 });
 it('closing the page pauses immediately; untimed practice never pauses',async()=>{
  api.mockImplementation(async()=>bundle(now()+3600));
  let w=mount(Exam,{props:{id:9}});await flushPromises();
  window.dispatchEvent(new Event('pagehide'));expect(fetch).toHaveBeenCalledTimes(1);w.unmount();
  fetch.mockClear();api.mockImplementation(async()=>({...bundle(null),mode:'practice'}));
  w=mount(Exam,{props:{id:9}});await flushPromises();
  window.dispatchEvent(new Event('pagehide'));expect(fetch).not.toHaveBeenCalled();w.unmount();
 });
});
