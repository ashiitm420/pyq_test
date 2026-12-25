// Opens the browser print dialog with only the annotated questions.
// Loaded on demand: nothing here runs until a student asks for the PDF.
import {createApp,h} from 'vue';
import PrintNotes from './PrintNotes.vue';
import {notedIds} from './drawInk.js';

export function annotatedItems(items,ink){
 const ids=new Set(notedIds(ink));
 return (items||[]).filter(item=>item?.question&&ids.has(String(item.question.id)));
}

export function printNotes({title='',subtitle='',items=[],ink={}}){
 const chosen=annotatedItems(items,ink);
 if(!chosen.length)return Promise.resolve(false);
 return new Promise(resolve=>{
  const host=document.createElement('div');host.className='print-notes-host';document.body.appendChild(host);
  const html=document.documentElement,theme=html.getAttribute('data-theme');
  let done=false;
  function cleanup(){
   if(done)return;done=true;
   html.classList.remove('pn-printing');
   if(theme!==null)html.setAttribute('data-theme',theme);
   window.removeEventListener('afterprint',cleanup);
   setTimeout(()=>{app.unmount();host.remove()},0);
   resolve(true);
  }
  const app=createApp({render:()=>h(PrintNotes,{title,subtitle,items:chosen,ink,onReady(){
   html.classList.add('pn-printing');
   if(theme!==null)html.removeAttribute('data-theme');   // print on white, whatever the screen theme
   window.addEventListener('afterprint',cleanup);
   try{window.print()}catch{cleanup();return}
   // Some mobile browsers return before printing and never fire afterprint.
   setTimeout(()=>{if(!done&&!window.matchMedia?.('print').matches)window.addEventListener('focus',cleanup,{once:true})},500);
  }})});
  app.mount(host);
 });
}
