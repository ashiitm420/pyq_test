import {describe,it,expect,vi,beforeEach,afterEach} from 'vitest';
import {mount,flushPromises} from '@vue/test-utils';
import DrawLayer from '../src/DrawLayer.vue';
function pointer(type,{id=1,x=10,y=10,pointerType='mouse',button=0}={}){
 const e=new Event(type,{bubbles:true,cancelable:true});
 Object.assign(e,{pointerId:id,clientX:x,clientY:y,pointerType,button});return e;
}
let host;
beforeEach(()=>{
 localStorage.clear();
 HTMLCanvasElement.prototype.getContext=function(){const calls=this._calls||(this._calls=[]);return new Proxy({},{get:(t,k)=>k in t?t[k]:(...a)=>calls.push(k),set:(t,k,v)=>{t[k]=v;return true}})};
 globalThis.ResizeObserver=class{observe(){}disconnect(){}};
 vi.stubGlobal('requestAnimationFrame',cb=>setTimeout(()=>cb(performance.now()),0));
 vi.stubGlobal('cancelAnimationFrame',id=>clearTimeout(id));
 host=document.createElement('section');host.innerHTML='<div class="comprehension-layout"><div class="question-content" style="overflow:auto"></div></div>';document.body.append(host);
});
afterEach(()=>{host.remove();vi.unstubAllGlobals()});
const saved=()=>JSON.parse(localStorage.getItem('pyq-draw-v1-5')||'{"q":{}}').q;
async function stroke(w,{laser=false,id=1}={}){
 const c=w.get('canvas').element;
 c.dispatchEvent(pointer('pointerdown',{id,x:10,y:10}));
 c.dispatchEvent(pointer('pointermove',{id,x:40,y:30}));
 c.dispatchEvent(pointer('pointermove',{id,x:80,y:60}));
 c.dispatchEvent(pointer('pointerup',{id,x:80,y:60}));
 await vi.advanceTimersByTimeAsync(500);
}
describe('draw on question',()=>{
 beforeEach(()=>vi.useFakeTimers());
 afterEach(()=>vi.useRealTimers());
 it('shows four pens, laser, eraser, undo, clear and exit',async()=>{
  const w=mount(DrawLayer,{props:{storageKey:'pyq-draw-v1-5',questionId:1,host}});await flushPromises();
  for(const label of ['Dark pen','Red pen','Blue pen','Green pen','Eraser','Undo','Clear this question','Exit draw mode'])expect(w.find(`[aria-label="${label}"]`).exists()).toBe(true);
  expect(w.text()).toContain('Laser');
  await w.get('[aria-label="Exit draw mode"]').trigger('click');expect(w.emitted('close')).toHaveLength(1);
  w.unmount();
 });
 it('keeps ink per question and brings it back',async()=>{
  const w=mount(DrawLayer,{props:{storageKey:'pyq-draw-v1-5',questionId:1,host}});await flushPromises();
  await w.get('[aria-label="Red pen"]').trigger('click');
  await stroke(w);
  expect(saved()[1]).toHaveLength(1);expect(saved()[1][0].c).toBe('#d62828');expect(w.get('canvas').element._calls).toContain('stroke');expect(saved()[1][0].p.length).toBeGreaterThan(1);
  await w.setProps({questionId:2});await flushPromises();
  await stroke(w);expect(saved()[2]).toHaveLength(1);expect(saved()[1]).toHaveLength(1);
  w.unmount();
  const again=mount(DrawLayer,{props:{storageKey:'pyq-draw-v1-5',questionId:1,host}});await flushPromises();
  expect(again.vm.ink[1]).toHaveLength(1);again.unmount();
 });
 it('laser strokes are never saved; picking a pen turns laser off',async()=>{
  const w=mount(DrawLayer,{props:{storageKey:'pyq-draw-v1-5',questionId:1,host}});await flushPromises();
  const laser=w.findAll('button').find(b=>b.text().includes('Laser'));
  await laser.trigger('click');expect(laser.attributes('aria-pressed')).toBe('true');
  await stroke(w);await vi.advanceTimersByTimeAsync(3500);
  expect(saved()[1]).toBeUndefined();
  await w.get('[aria-label="Blue pen"]').trigger('click');expect(laser.attributes('aria-pressed')).toBe('false');
  await stroke(w);expect(saved()[1]).toHaveLength(1);
  w.unmount();
 });
 it('undo and clear work per question, and undo restores a clear',async()=>{
  const w=mount(DrawLayer,{props:{storageKey:'pyq-draw-v1-5',questionId:1,host}});await flushPromises();
  await stroke(w);await stroke(w);expect(saved()[1]).toHaveLength(2);
  await w.get('[aria-label="Undo"]').trigger('click');await vi.advanceTimersByTimeAsync(500);expect(saved()[1]).toHaveLength(1);
  await w.get('[aria-label="Clear this question"]').trigger('click');await vi.advanceTimersByTimeAsync(500);expect(saved()[1]).toBeUndefined();
  await w.get('[aria-label="Undo"]').trigger('click');await vi.advanceTimersByTimeAsync(500);expect(saved()[1]).toHaveLength(1);
  w.unmount();
 });
 it('two fingers scroll the question instead of drawing',async()=>{
  const w=mount(DrawLayer,{props:{storageKey:'pyq-draw-v1-5',questionId:1,host}});await flushPromises();
  const c=w.get('canvas').element;
  c.dispatchEvent(pointer('pointerdown',{id:1,x:10,y:100,pointerType:'touch'}));
  c.dispatchEvent(pointer('pointerdown',{id:2,x:60,y:100,pointerType:'touch'}));
  c.dispatchEvent(pointer('pointermove',{id:1,x:10,y:60,pointerType:'touch'}));
  c.dispatchEvent(pointer('pointerup',{id:1,pointerType:'touch'}));c.dispatchEvent(pointer('pointerup',{id:2,pointerType:'touch'}));
  await vi.advanceTimersByTimeAsync(500);
  expect(saved()[1]).toBeUndefined();
  w.unmount();
 });
 it('stores the drawing frame on each stroke and offers a PDF export',async()=>{
  const w=mount(DrawLayer,{props:{storageKey:'pyq-draw-v1-5',questionId:1,host}});await flushPromises();
  await stroke(w);expect(saved()[1][0].k).toBe('c');
  await w.get('[aria-label="Export notes as PDF"]').trigger('click');expect(w.emitted('export')).toHaveLength(1);
  w.unmount();
 });
 it('Escape exits draw mode',async()=>{
  const w=mount(DrawLayer,{props:{storageKey:'pyq-draw-v1-5',questionId:1,host}});await flushPromises();
  window.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));expect(w.emitted('close')).toHaveLength(1);w.unmount();
 });
});
