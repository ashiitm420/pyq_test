import {test} from 'node:test';
import assert from 'node:assert/strict';
import {freeSpace,pruneStorage,setWithRoom} from '../src/storageJanitor.js';
function store(limit=Infinity){const m=new Map();const size=()=>[...m].reduce((n,[k,v])=>n+k.length+v.length,0);return {map:m,get length(){return m.size},key:i=>[...m.keys()][i]??null,getItem:k=>m.has(k)?m.get(k):null,removeItem:k=>m.delete(k),setItem(k,v){const old=m.get(k);m.set(k,String(v));if(size()>limit){old===undefined?m.delete(k):m.set(k,old);const e=new Error('QuotaExceededError');e.name='QuotaExceededError';throw e}}}}
test('a full storage makes room by dropping the oldest attempt notes, never bookmarks',()=>{
 const s=store(400);
 s.setItem('pyq-browser-bookmarks-v1','{"1":{}}');
 for(const id of [5,9,7])s.setItem('pyq-scratch-v2-'+id,'x'.repeat(100));
 assert.equal(setWithRoom('pyq-browser-progress-v1','y'.repeat(120),s),true);
 assert.equal(s.getItem('pyq-scratch-v2-5'),null);                 // oldest attempt went first
 assert.ok(s.getItem('pyq-scratch-v2-9'));
 assert.ok(s.getItem('pyq-browser-bookmarks-v1'));
});
test('gives up (false) only when nothing disposable is left',()=>{
 const s=store(50);s.setItem('pyq-browser-bookmarks-v1','z'.repeat(20));
 assert.equal(setWithRoom('pyq-browser-progress-v1','y'.repeat(80),s),false);
 assert.ok(s.getItem('pyq-browser-bookmarks-v1'));
});
test('start-up tidy keeps the newest 10 scratch pads and 10 drawings',()=>{
 const s=store();for(let i=1;i<=14;i++){s.setItem('pyq-scratch-v2-'+i,'a');s.setItem('pyq-draw-v1-'+i,'b')}s.setItem('pyq-theme','dark');
 assert.equal(pruneStorage(s),8);
 assert.equal(s.getItem('pyq-scratch-v2-4'),null);assert.ok(s.getItem('pyq-scratch-v2-5'));assert.ok(s.getItem('pyq-draw-v1-14'));
 assert.equal(s.getItem('pyq-theme'),'dark');
});
test('freeSpace never removes the key being written',()=>{
 const s=store();s.setItem('pyq-draw-v1-3','a');s.setItem('pyq-draw-v1-4','b');
 assert.equal(freeSpace('pyq-draw-v1-3',s),1);assert.ok(s.getItem('pyq-draw-v1-3'));
});
