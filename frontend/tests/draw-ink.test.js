import {test} from 'node:test';
import assert from 'node:assert/strict';
import {laserAlpha,LASER_FADE_MS,shouldAdd,resolveColor,loadInk,saveInk,pruneOldInk,storageKey,clearInk} from '../src/drawInk.js';
const memory=()=>{const m=new Map();return {get length(){return m.size},key:i=>[...m.keys()][i]??null,getItem:k=>m.has(k)?m.get(k):null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}};
test('laser stays bright while drawing and is gone 3 seconds after lifting',()=>{
 assert.equal(LASER_FADE_MS,3000);
 assert.equal(laserAlpha(null,5000),1);
 assert.equal(laserAlpha(1000,1000),1);
 assert.ok(Math.abs(laserAlpha(1000,2500)-0.5)<1e-9);
 assert.equal(laserAlpha(1000,4000),0);
 assert.equal(laserAlpha(1000,9000),0);
});
test('dark pen follows the theme; coloured pens do not',()=>{
 assert.equal(resolveColor('ink',false),'#172943');
 assert.equal(resolveColor('ink',true),'#e8eef6');
 assert.equal(resolveColor('#d62828',true),'#d62828');
});
test('points closer than 1.5 px are skipped',()=>{
 const p=[[0.5,100]];
 assert.equal(shouldAdd([],0,0),true);
 assert.equal(shouldAdd(p,0.5,101,500),false);
 assert.equal(shouldAdd(p,0.5,102,500),true);
 assert.equal(shouldAdd(p,0.504,100,500),true);
});
test('ink is saved per question, removed when empty and cleared after submit',()=>{
 const s=memory(),key=storageKey(7);
 assert.deepEqual(loadInk(key,s),{});
 assert.equal(saveInk(key,{11:[{c:'ink',w:2.5,p:[[0.1,5]]}],12:[]},s,1000),true);
 assert.deepEqual(Object.keys(loadInk(key,s)),['11']);
 assert.equal(saveInk(key,{11:[]},s),true);
 assert.equal(s.getItem(key),null);
 saveInk(key,{11:[{c:'ink',w:2.5,p:[[0.1,5]]}]},s);clearInk(7,s);
 assert.equal(s.getItem(key),null);
});
test('oversized ink is refused instead of filling storage',()=>{
 const s=memory(),big=[{c:'ink',w:2.5,p:Array.from({length:200000},(_,i)=>[0.12345,i])}];
 assert.equal(saveInk('k',{1:big},s),false);
 assert.equal(s.getItem('k'),null);
});
test('ink older than a week is pruned; other keys are untouched',()=>{
 const s=memory(),now=Date.now();
 s.setItem('pyq-draw-v1-1',JSON.stringify({v:1,t:now-8*864e5,q:{1:[]}}));
 s.setItem('pyq-draw-v1-2',JSON.stringify({v:1,t:now,q:{1:[]}}));
 s.setItem('pyq-theme','dark');
 assert.equal(pruneOldInk(s,now),1);
 assert.equal(s.getItem('pyq-draw-v1-1'),null);
 assert.ok(s.getItem('pyq-draw-v1-2'));
 assert.equal(s.getItem('pyq-theme'),'dark');
});
import {slideZoom,SLIDE} from '../src/drawInk.js';
test('a question is scaled to fit one 16:9 slide, within 60%–150%',()=>{
 assert.equal(SLIDE.width/SLIDE.height>1.77&&SLIDE.width/SLIDE.height<1.78,true);
 assert.deepEqual(slideZoom(1076,400),{zoom:1,tall:false});           // same width as the slide: unchanged
 assert.deepEqual(slideZoom(1076,1170),{zoom:0.6,tall:true});        // too tall: 60% floor, continues on next page
 assert.equal(slideZoom(1076,700).zoom,0.836);                         // tall-ish: shrinks to fit height
 assert.equal(slideZoom(390,300).zoom,1.5);                            // phone width: enlarged, capped
 assert.equal(slideZoom(1400,300).zoom,0.769);                         // wide monitor: shrinks to fit width
});
