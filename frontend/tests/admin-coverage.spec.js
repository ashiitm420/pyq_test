import {it,expect,vi,afterEach} from 'vitest';
import {mount,flushPromises} from '@vue/test-utils';
import AdminCoverage from '../src/AdminCoverage.vue';
const mocks=vi.hoisted(()=>({api:vi.fn()}));
vi.mock('../src/api',()=>mocks);
afterEach(()=>vi.clearAllMocks());
const DATA=()=>({
 slots:[{key:'Q1',label:'Quiz 1'},{key:'Q2',label:'Quiz 2'},{key:'FN',label:'End Term FN'},{key:'AN',label:'End Term AN'}],
 terms:[{id:2,name:'Sep 2026'},{id:1,name:'May 2026'}],
 courses:[{id:10,name:'Computational Thinking',code:'CS1001',level:'Foundation'},{id:20,name:'AI Search',code:'CS3003',level:'Degree'}],
 cells:[{c:20,t:2,s:'Q1',state:'available',papers:[{id:7,name:'AI Q1',status:'AVAILABLE',state:'available'}]},{c:20,t:1,s:'Q2',state:'not_offered',papers:[]},
        {c:10,t:2,s:'Q1',state:'available',papers:[]},{c:10,t:2,s:'Q2',state:'available',papers:[]},{c:10,t:2,s:'FN',state:'available',papers:[]},{c:10,t:2,s:'AN',state:'available',papers:[]},
        {c:10,t:1,s:'Q1',state:'available',papers:[]},{c:10,t:1,s:'Q2',state:'available',papers:[]},{c:10,t:1,s:'FN',state:'available',papers:[]},{c:10,t:1,s:'AN',state:'available',papers:[]}],
 exam_type_ids:{Q1:3,Q2:4,ET:5},
});
const btn=(w,label)=>w.get(`[aria-label="${label}"]`);
it('shows the matrix with one request, summarises terms and filters gaps',async()=>{
 mocks.api.mockResolvedValue(DATA());
 const w=mount(AdminCoverage);await flushPromises();
 expect(mocks.api).toHaveBeenCalledTimes(1);expect(mocks.api).toHaveBeenCalledWith('/admin/coverage');
 expect(w.findAll('tbody tr')).toHaveLength(2);
 expect(btn(w,'AI Search Sep 2026 Quiz 1 Available').text()).toBe('✓');
 expect(btn(w,'AI Search Sep 2026 End Term AN Missing').text()).toBe('✗');
 expect(btn(w,'AI Search May 2026 Quiz 2 Not offered').text()).toBe('—');
 expect(w.text()).toContain('5 / 8 available');expect(w.text()).toContain('3 missing');
 await w.get('input[type="checkbox"]').setValue(true);
 expect(w.findAll('tbody tr')).toHaveLength(1);
 expect(w.get('a.btn-primary').attributes('href')).toBe('/api/admin/coverage/export.xlsx?terms=2%2C1');
 w.unmount();
});
it('missing cell offers upload with prefilled slot and not-offered marking',async()=>{
 mocks.api.mockResolvedValue(DATA());
 const w=mount(AdminCoverage);await flushPromises();
 await btn(w,'AI Search Sep 2026 End Term FN Missing').trigger('click');
 await w.findAll('button').find(b=>b.text()==='Upload PDF for this slot').trigger('click');
 expect(w.emitted('upload')[0]).toEqual([{course_id:20,term_id:2,exam_type_id:5,session:'FN'}]);
 mocks.api.mockResolvedValueOnce({changed:3}).mockResolvedValueOnce(DATA());
 await w.findAll('button').find(b=>b.text().startsWith('Mark whole term not offered')).trigger('click');await flushPromises();
 expect(mocks.api).toHaveBeenCalledWith('/admin/coverage/mark',{method:'POST',body:{course_id:20,term_id:2,slots:['Q2','FN','AN'],not_offered:true}});
 w.unmount();
});
