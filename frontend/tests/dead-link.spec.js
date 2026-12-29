import {describe,it,expect,vi,beforeEach} from 'vitest';
import {flushPromises,mount} from '@vue/test-utils';
const go=vi.fn();
const api=vi.fn();
vi.mock('../src/api',async()=>{const {reactive}=await import('vue');return {api:(...a)=>api(...a),go:(...a)=>go(...a),session:reactive({user:null,csrf:'',storageWarning:'',notice:''})}});
import Exam from '../src/Exam.vue';
import {session} from '../src/api';
describe('shared or expired attempt link',()=>{
 beforeEach(()=>{go.mockReset();api.mockReset();session.notice=''});
 it('opens the paper instead of an error',async()=>{
  api.mockImplementation(async path=>{
   if(path==='/attempts/6774?bootstrap=1'){const e=new Error('Not found');e.status=404;throw e}
   if(path==='/attempts/6774/paper')return {paper_id:1502,name:'Quiz 2'};
   throw new Error('unexpected '+path);
  });
  const w=mount(Exam,{props:{id:6774}});await flushPromises();
  expect(go).toHaveBeenCalledWith('/paper/1502');
  expect(session.notice).toContain('opened instead');
  w.unmount();
 });
 it('shows the error when the paper cannot be found either',async()=>{
  api.mockImplementation(async()=>{const e=new Error('This link is no longer available.');e.status=404;throw e});
  const w=mount(Exam,{props:{id:1}});await flushPromises();
  expect(go).not.toHaveBeenCalled();expect(w.text()).toContain('no longer available');
  w.unmount();
 });
});
