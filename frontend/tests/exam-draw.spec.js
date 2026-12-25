import {describe,it,expect,vi,beforeEach,afterEach} from 'vitest';
import {mount,flushPromises} from '@vue/test-utils';import Exam from '../src/Exam.vue';
const mocks=vi.hoisted(()=>({api:vi.fn(),go:vi.fn(),session:{user:{name:'Student'}}}));vi.mock('../src/api',()=>({...mocks,api:async(path,o)=>{if(path.endsWith('?bootstrap=1')){const base=path.split('?')[0];return {...await mocks.api(base,o),...await mocks.api(base+'/questions')}}return mocks.api(path,o)}}));
let stored,attempt;
beforeEach(()=>{vi.useFakeTimers();sessionStorage.clear();stored={1:null,2:null};attempt={id:1,title:'NAT paper',mode:'exam',status:'ACTIVE',deadline:Date.now()/1000+90,server_time:Date.now()/1000,palette:[{question_id:1,number:'1',state:'NOT_VISITED'},{question_id:2,number:'2',state:'NOT_VISITED'}]};mocks.go.mockReset();mocks.api.mockImplementation(async(path,options)=>{if(path==='/attempts/1')return {...attempt};if(path==='/attempts/1/questions')return {status:'ACTIVE',items:[1,2].map(id=>({status:'ACTIVE',answer:stored[id],question:{id,number:String(id),kind:'NAT',text:'Enter a number',marks:1,options:[],images:[]}}))};if(path.includes('/questions/')){const id=Number(path.split('/').at(-1));return {status:'ACTIVE',answer:stored[id],question:{id,number:String(id),kind:'NAT',text:'Enter a number',marks:1,options:[],images:[]}}}if(path.endsWith('/answers')||(path.endsWith('/submit')&&options?.body?.items)){const items=options.body.items||[options.body];for(const x of items)if('answer' in x)stored[x.question_id]=x.answer;return options.body.items?{items:items.map(x=>({question_id:x.question_id,state:stored[x.question_id]?'ANSWERED':'VISITED'}))}:{state:stored[options.body.question_id]?'ANSWERED':'VISITED'}}return {id:2}})});
afterEach(()=>{vi.useRealTimers()});
describe('Draw button in the exam header',()=>{
 it('opens the draw layer on the question and closes on a second click, D key or Escape',async()=>{
  globalThis.ResizeObserver=class{observe(){}disconnect(){}};
  HTMLCanvasElement.prototype.getContext=()=>new Proxy({},{get:(t,k)=>k in t?t[k]:()=>{},set:(t,k,v)=>{t[k]=v;return true}});
  const w=mount(Exam,{props:{id:1},attachTo:document.body});await flushPromises();
  const btn=w.findAll('button').find(b=>b.text()==='Draw');expect(btn).toBeTruthy();
  await btn.trigger('click');await vi.dynamicImportSettled();await flushPromises();await vi.advanceTimersByTimeAsync(10);await flushPromises();
  expect(btn.attributes('aria-pressed')).toBe('true');
  expect(w.find('.question-panel').classes()).toContain('draw-host');
  expect(w.find('.question-panel .draw-layer').exists()).toBe(true);
  await btn.trigger('click');await flushPromises();
  expect(w.find('.draw-layer').exists()).toBe(false);
  window.dispatchEvent(new KeyboardEvent('keydown',{key:'d'}));await vi.dynamicImportSettled();await flushPromises();await vi.advanceTimersByTimeAsync(10);await flushPromises();
  expect(w.find('.draw-layer').exists()).toBe(true);
  window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));await flushPromises();
  expect(w.find('.draw-layer').exists()).toBe(false);
  w.unmount();
 });
 it('typing d in the answer box does not toggle draw mode',async()=>{
  const w=mount(Exam,{props:{id:1},attachTo:document.body});await flushPromises();
  const input=w.get('input.numeric-answer');input.element.dispatchEvent(new KeyboardEvent('keydown',{key:'d',bubbles:true}));await flushPromises();
  expect(w.find('.draw-layer').exists()).toBe(false);w.unmount();
 });
});
