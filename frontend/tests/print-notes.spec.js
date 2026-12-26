import {describe,it,expect,vi} from 'vitest';
import {mount,flushPromises} from '@vue/test-utils';
import PrintNotes from '../src/PrintNotes.vue';
import {annotatedItems} from '../src/printNotes.js';
import {notedIds,inkFrame,paintStrokes} from '../src/drawInk.js';
const q=(id,extra={})=>({question:{id,number:String(id),kind:'MCQ',text:'Question '+id,images:[],marks:2,options:[{key:'a',text:'Alpha'},{key:'b',text:'Beta'}],answers:['b'],...extra.question},answer:['a'],...extra});
const ink={1:[{c:'#d62828',w:2.5,p:[[0.1,10],[0.5,12]],sw:900,k:'c'}],2:[{c:'ink',w:22,e:1,p:[[0.1,10],[0.2,10]]}],3:[]};
describe('notes PDF',()=>{
 it('includes only questions with pen ink (eraser-only and empty do not count)',()=>{
  expect(notedIds(ink)).toEqual(['1']);
  expect(annotatedItems([q(1),q(2),q(3),q(4)],ink).map(i=>i.question.id)).toEqual([1]);
 });
 it('remembers the frame the ink was drawn in',()=>{
  expect(inkFrame(ink[1])).toEqual({width:900,kind:'c'});
  expect(inkFrame([],700)).toEqual({width:700,kind:'c'});
 });
 it('paints strokes with the dark pen resolved for paper',()=>{
  const calls=[];const ctx=new Proxy({},{get:(t,k)=>k in t?t[k]:(...a)=>calls.push([k,...a]),set:(t,k,v)=>{t[k]=v;calls.push(['set',k,v]);return true}});
  paintStrokes(ctx,[{c:'ink',w:3,p:[[0.5,10],[1,20]]}],200,false);
  expect(calls).toContainEqual(['set','strokeStyle','#172943']);
  expect(calls).toContainEqual(['moveTo',100,10]);expect(calls).toContainEqual(['lineTo',200,20]);
 });
 it('renders the question, options, your answer and (on review) the correct answer, then signals ready',async()=>{
  HTMLCanvasElement.prototype.getContext=()=>new Proxy({},{get:(t,k)=>k in t?t[k]:()=>{},set:(t,k,v)=>{t[k]=v;return true}});
  HTMLCanvasElement.prototype.toDataURL=()=>'data:image/png;base64,AAAA';
  vi.stubGlobal('requestAnimationFrame',cb=>setTimeout(cb,0));
  const w=mount(PrintNotes,{props:{title:'Paper',subtitle:'Score 2 / 4',items:[{...q(1),outcome:'INCORRECT',showCorrect:true}],ink}});
  for(let n=0;n<150&&!w.emitted('ready');n++){await new Promise(r=>setTimeout(r,10));await flushPromises()}
  expect(w.text()).toContain('Question 1');expect(w.text()).toContain('Alpha');
  expect(w.find('.pn-foot').text()).toBe('Your answer: A · Correct: B');
  expect(w.find('.pn-ink').attributes('src')).toContain('data:image/png');
  expect(w.find('.pn-q').attributes('style')).toContain('width: 900px');
  expect(w.findAll('.pn-slide')).toHaveLength(1);expect(w.find('.pn-paper').text()).toBe('Paper · Score 2 / 4 · 1/1');
  expect(w.emitted('ready')).toHaveLength(1);
  vi.unstubAllGlobals();
 });
 it('hides correct answers in a mid-attempt export',async()=>{
  vi.stubGlobal('requestAnimationFrame',cb=>setTimeout(cb,0));
  const w=mount(PrintNotes,{props:{items:[{...q(1),showCorrect:false}],ink}});
  for(let n=0;n<150&&!w.emitted('ready');n++){await new Promise(r=>setTimeout(r,10));await flushPromises()}
  expect(w.text()).not.toContain('Correct:');
  vi.unstubAllGlobals();
 });
});
