// Snapshot of the permanent anonymous analytics ledger, captured 25 Dec 2026.
// Start dates use IST; completion cutoff is 25 Dec 2026 00:00 IST.
// hours = completed sessions only, each capped at 3 h; answered = daily question outcome totals;
// bank = AVAILABLE questions at capture time; topCourses = sessions started per course.
export const quizRecap=Object.freeze({from:'11 Oct',through:'24 Dec 2026',updated:'25 Dec 2026',
 starts:5941,completed:1462,papers:627,browsers:1043,courses:58,hours:1189,answered:22885,bank:26482,
 topCourses:Object.freeze([
  Object.freeze({name:'AI: Search Methods for Problem Solving',sessions:841}),
  Object.freeze({name:'Software Testing',sessions:720}),
  Object.freeze({name:'Game Theory and Strategy',sessions:649}),
  Object.freeze({name:'Deep Learning',sessions:601}),
  Object.freeze({name:'Strategies for Professional Growth',sessions:450}),
 ])});

// Public figures are rounded DOWN so the page never overstates activity.
export function floorFigure(n){return n>=100?Math.floor(n/100)*100:Math.floor(n/10)*10}
