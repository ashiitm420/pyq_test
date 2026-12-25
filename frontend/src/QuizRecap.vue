<script setup>
import {ref,onMounted,onUnmounted} from 'vue';
import {Users,TrendingUp,CheckCircle2,BookOpen,Clock3,ListChecks,GraduationCap,Database} from 'lucide-vue-next';
import {quizRecap as recap,floorFigure} from './quizRecap';
// Rounded DOWN from the recorded snapshot; animation never invents activity.
const metrics=[
 {label:'Learner reach*',value:floorFigure(recap.browsers),icon:Users},
 {label:'Practice sessions started',value:floorFigure(recap.starts),icon:TrendingUp},
 {label:'Tests completed',value:floorFigure(recap.completed),icon:CheckCircle2},
 {label:'Papers practised',value:floorFigure(recap.papers),icon:BookOpen},
 {label:'Hours practised',value:floorFigure(recap.hours),icon:Clock3,unit:'hrs'},
 {label:'Questions attempted',value:floorFigure(recap.answered),icon:ListChecks},
 {label:'Courses covered',value:floorFigure(recap.courses),icon:GraduationCap},
 {label:'Questions in the bank',value:floorFigure(recap.bank),icon:Database},
];
const topMax=Math.max(1,...recap.topCourses.map(c=>c.sessions));
const topCourses=recap.topCourses.map(c=>({...c,shown:floorFigure(c.sessions),width:Math.round(c.sessions/topMax*100)}));
const root=ref(null),values=ref(metrics.map(m=>m.value)),progress=ref(1);let observer,frame,started=false;
function animate(){
 if(started)return;started=true;observer?.disconnect();
 if(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)return;
 values.value=metrics.map(()=>0);progress.value=0;let first;
 function tick(now){first??=now;const p=Math.min(1,(now-first)/850),eased=1-(1-p)**3;values.value=metrics.map(m=>Math.floor(m.value*eased));progress.value=eased;if(p<1)frame=requestAnimationFrame(tick)}
 frame=requestAnimationFrame(tick);
}
onMounted(()=>{if(typeof IntersectionObserver==='undefined')return;observer=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting))animate()},{threshold:.2});observer.observe(root.value)});
onUnmounted(()=>{observer?.disconnect();if(frame)cancelAnimationFrame(frame)});
</script>
<template><section ref="root" class="quiz-recap" aria-labelledby="reach-title"><div class="recap-heading"><div><span class="eyebrow">MAURYAHUB IN NUMBERS</span><h2 id="reach-title">More practice. More confidence.</h2><p class="muted">A growing community, preparing together.</p></div><span class="recap-date">Updated {{recap.updated}}</span></div><div class="recap-grid"><div v-for="(m,n) in metrics" :key="m.label" class="reach-metric"><component :is="m.icon" :size="22" aria-hidden="true"/><strong :aria-label="m.value.toLocaleString('en-IN')+' plus'"><span aria-hidden="true">{{values[n].toLocaleString('en-IN')}}<small>+</small><small v-if="m.unit" class="metric-unit">hrs</small></span></strong><span>{{m.label}}</span><div class="metric-track" aria-hidden="true"><i :style="{transform:'scaleX('+progress+')'}"/></div></div></div><div class="recap-courses"><h3>Most practised courses</h3><ol><li v-for="c in topCourses" :key="c.name"><span class="course-name">{{c.name}}</span><span class="course-bar" aria-hidden="true"><i :style="{width:c.width+'%',transform:'scaleX('+progress+')'}"/></span><span class="course-count">{{c.shown.toLocaleString('en-IN')}}+ sessions</span></li></ol></div><p class="recap-note">Across MauryaHub practice and exams · *Reach estimated from participating browsers. Hours count completed sessions only, each capped at 3 hours. Recorded through {{recap.through}}.</p></section></template>
<style scoped>
.quiz-recap{margin:24px 0 12px;padding:28px;border:1px solid var(--line,#dce4ef);border-radius:18px;background:var(--panel,#fff)}.recap-heading{display:flex;justify-content:space-between;align-items:center;gap:16px}.recap-heading h2{font-size:1.5rem;margin:8px 0}.recap-heading p{margin:0;font-size:.9rem}.recap-date{color:var(--muted,#64748b);font-size:.75rem;white-space:nowrap}.recap-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:18px;margin:24px 0}.reach-metric{background:color-mix(in srgb,var(--panel,#fff),#168575 5%);border-radius:12px;padding:18px;color:#258f80}.reach-metric strong{display:block;margin-top:12px;font-size:2.3rem;line-height:1.3;color:var(--text,#173555);font-variant-numeric:tabular-nums}.reach-metric strong small{font-size:1.4rem;margin-left:3px;color:#258f80}.reach-metric>span{font-size:.86rem;color:var(--muted,#64748b)}.metric-track{height:3px;background:#16857518;border-radius:8px;margin-top:18px;overflow:hidden}.metric-track i{display:block;height:100%;background:#258f80;transform-origin:left}.metric-unit{font-size:1rem!important;margin-left:4px!important;font-weight:600}.recap-courses{border:1px solid var(--line,#dce4ef);border-radius:12px;padding:16px 18px;margin:0 0 16px}.recap-courses h3{font-size:1rem;margin:0 0 10px;color:var(--text,#173555)}.recap-courses ol{list-style:none;margin:0;padding:0;display:grid;gap:9px}.recap-courses li{display:grid;grid-template-columns:minmax(0,21rem) minmax(0,1fr) 7.5rem;gap:12px;align-items:center;font-size:.86rem}.course-name{color:var(--text,#173555);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.course-bar{height:8px;border-radius:6px;background:#16857518;overflow:hidden}.course-bar i{display:block;height:100%;background:#258f80;border-radius:6px;transform-origin:left}.course-count{color:var(--muted,#64748b);font-variant-numeric:tabular-nums;text-align:right}.recap-note{margin:0;font-size:.72rem;color:var(--muted,#64748b)}@media(max-width:700px){.course-name{white-space:normal}.metric-unit{font-size:.9rem!important}.recap-courses li{grid-template-columns:minmax(0,1fr) auto;gap:4px 10px}.course-bar{grid-column:1 / -1;grid-row:2}.recap-courses{padding:14px}.quiz-recap{padding:20px}.recap-heading{align-items:start;flex-direction:column;gap:10px}.recap-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.reach-metric{padding:14px}.reach-metric strong{font-size:1.8rem}}
</style>
