// All messages and publications are fictional. Uses the same DOM stand-in as dashboard.test.mjs.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';

const examples={
  formatted:'• **Institution:** Alder College\n• **Course:** River Mapping\nEducational course. Course materials are free. Not employment.',
  bursary:'Scholarship：Horizon Scholars\nInstitution：Elm Institute\nThis scholarship is open to first-year students.',
  impersonation:'Employer: Spruce Systems\nPosition: Support Analyst\nFrom: Hiring <hr@private.invalid>\nA refundable recruitment fee of INR 4999 is required before joining.',
  nonjob:'Subject: Applications open for Night Sky Fellowship\nOrganizer: Star Center\nThis fellowship is not employment.',
  openCode:'Contributor program — Prism Project\nOrganizer: Glass Foundation\nOpen-source contributor program for students. No internship or employment.',
  payroll:'Employer: Drift Design\nPosition: Product Designer\nLocation: Remote\nSalary: USD 3000 per month.',
  bulletin:'Subject: Willow Summer of Code\nOrganizer: Willow Labs\nAn open-source contributor program. Participation is NOT employment or an internship.\nApply via https://willowcode.org/guide\nRegards,\nOpen Source Opportunities Bulletin',
  fellowship:'Program: Blue Ocean Fellowship\nOrganizer: Harbor Institute\nThis research fellowship is not employment.\nBest regards,\nCommunity Dispatch',
  scholarship:'Scholarship: Forest Scholars\nInstitution: Maple College\nThis scholarship covers tuition. It is not a job.',
  mentorship:'Mentorship program: North Trail\nOrganizer: Vale Studio\nMentors guide students. No internship or employment is offered.',
  ambiguous:'Subject: Civic Garden\nOrganizer: Civic Labs\nThis is a mentorship program.\nTracking number: AX-420\nRegards,\nCommunity Dispatch',
  page:'Institution: Fern College\nCourse: Plant Maps\nThis course has free course materials.',
  role:'Position: Research Analyst\nWe are hiring. Contact the office for details.',
  course:'Institution: Lake University\nPlatform: Cloud Platform\nCourse: DS42x\nThis is an educational course, not employment or an internship. Course materials are free. A verified certificate is optional and paid.\nEnroll at https://lake.edu/catalog',
  intern:'Organizer: Grove Labs\nProgram: Orbit Scholars\nThis internship runs for 8 weeks and is open to undergraduate students.\nApply at https://grove.org/catalog',
  tuition:'Institution: Vale College\nCourse: Field Sketching\nThis standalone course requires tuition of USD 300. No employment is offered.',
  agency:'From: Maya <maya@private.invalid>\nRecruiter: Pine Recruiting\nEmployer: Grove Labs\nPosition: Research Analyst\nRequisition ID: AX-1902',
  payment:'Employer: Microsoft\nFrom: Hiring <jobs@micros0ft.example>\nPosition: Software Engineer\nA refundable recruitment fee of INR 4999 is required. Submit your Aadhaar, PAN and bank account details before your interview. Respond within 24 hours. No further interview required.',
  student:'Company: Summit Works\nPart-time student job. Earn USD 450 per week for 3–4 hours per week. No experience or interview required. Reply from your personal email.',
  archive:'Date: 2018-04-01\nCompany: Vale Studio\nPosition: Research Analyst',
  incomplete:'Can you start tomorrow?',
  anonymous:'Course: Digital Botany\nAn online educational course with free course materials.',
  malformed:'From: bad@@incomplete\nEmployer: Vale Studio\nPosition: Research Analyst\nJob ID: 2027-09-01\nDeadline: 2027-09-01',
  combined:'Organizer: Nova School\nProgram: Studio Academy\nTraining and internship program with paid training and a guaranteed placement.',
  timeout:'Employer: Ridge Works\nPosition: Data Analyst',
  empty:'Company: Tidal Works\nRecruitment opportunity for new graduates.'
};
export async function runAcceptance(el,chunks) {
  const worker=spawn('../.venv/bin/python',['-I','-B','acceptance.py'],{
    cwd:new URL('../backend/',import.meta.url),stdio:['pipe','pipe','inherit']});
  const responses=createInterface({input:worker.stdout})[Symbol.asyncIterator]();
  let scenario='init',offer,report,calls,extraction,status;
  let ready;
  const health=new Promise(resolve=>{ready=resolve;});
  globalThis.fetch=async (path,options)=>{
    const body=options.body && JSON.parse(options.body);
    worker.stdin.write(JSON.stringify({path,body,scenario})+'\n');
    const reply=JSON.parse((await responses.next()).value);
    status=reply.status;
    if(path==='/health') setImmediate(ready);
    if(path==='/extract') extraction=JSON.parse(reply.data);
    if(path==='/investigate'){
      offer=body;
      calls=reply.calls;
      report=reply.data.split('\n').filter(line=>line.startsWith('data:')).map(line=>JSON.parse(line.slice(5))).find(e=>e.stage==='report');
    }
    return {ok:status===200,status,json:async()=>JSON.parse(reply.data),
      headers:{get:()=> 'text/event-stream'},body:chunks(reply.data)};
  };
  try {
    await import('./src/dashboard.js?acceptance');
    await health;
    el('investigate').onclick({preventDefault(){}});
    el('consent').showModal=()=>el('approve').onclick();
    for(scenario of Object.keys(examples)){
      report=offer=extraction=undefined;
      el('reset').onclick();
      el('message').value=examples[scenario];
      await el('details').onsubmit({preventDefault(){}});
      assert.ok(report && extraction,scenario+' failed at status '+status);
      const visible=el('summary').textContent;
      const rules=report.evidence.filter(i=>i.points).map(i=>i.rule);
      const supported=report.objectives.filter(k=>!report.unresolved.includes(k));
      assert.ok(visible.includes(report.immediate) && visible.includes(report.opportunity),scenario);
      assert.ok(el('printText').textContent.includes(report.immediate));
      assert.ok(visible.includes('Money & data') && visible.includes('objectives supported'));
      if(scenario!=='incomplete'){
        assert.equal(offer.mode,'live',scenario);
        assert.ok(calls.length>0 && calls.length<=10,scenario);
        assert.equal(report.usage.attempts,calls.length);
        assert.ok(el('attempts').children.length>=calls.length);
      }
      if(scenario!=='agency') assert.equal(offer.reference,'',scenario);
      const expected={
        bursary:['Scholarship','Horizon Scholars'],
        nonjob:['Fellowship','Night Sky Fellowship'],
        openCode:['Open-source contributor program','Prism Project'],
        formatted:['Standalone educational course','River Mapping'],
        bulletin:['Open-source contributor program','Willow Summer of Code'],
        fellowship:['Fellowship','Blue Ocean Fellowship'],scholarship:['Scholarship','Forest Scholars'],
        mentorship:['Mentorship program','North Trail'],ambiguous:['Mentorship program','Civic Garden']
      }[scenario];
      if(expected){
        assert.deepEqual([report.opportunity,offer.confirmed.program],expected);
        assert.equal(offer.title,'');
        assert.equal(el('employment').value,'');
        assert.ok(!report.objectives.includes('vacancy') && !calls.includes('gleif'));
        assert.ok(visible.includes(expected[1]));
      }
      switch(scenario){
        case 'formatted':
          assert.equal(offer.company,'Alder College');
          assert.ok(!rules.includes('payment'));
          break;
        case 'impersonation':
          assert.equal(offer.company,'Spruce Systems');
          assert.ok(rules.includes('payment') && !supported.includes('sender'));
          break;
        case 'payroll':
          assert.equal(offer.title,'Product Designer');
          assert.equal(offer.company,'Drift Design');
          assert.ok(!rules.includes('payment'));
          break;
        case 'bulletin':
          assert.ok(supported.includes('program') && supported.includes('channel'));
          assert.doesNotMatch(report.advice,/hours|pay period|employer/i);
          assert.ok(visible.includes('Program and application route supported'));
          assert.ok(!report.evidence.some(i=>i.url?.includes('willowcode.org')));
          break;
        case 'page':
          assert.ok(calls.includes('firecrawl'));
          assert.ok(report.evidence.some(i=>i.source==='firecrawl' && i.check==='materials' && i.state==='supported'));
          assert.ok(el('rows').textContent.includes('Plant Maps course materials are free'));
          break;
        case 'role':
          assert.ok(!offer.company && calls.includes('exa') && calls.includes('tavily')); break;
        case 'course':
          assert.ok(report.evidence.some(i=>i.repeats));
          assert.equal(offer.company,'Lake University');
          assert.equal(offer.title,'');
          assert.equal(report.opportunity,'Standalone educational course');
          assert.ok(!rules.includes('payment') && !calls.includes('gleif'));
          for(const key of ['program','materials','certification','channel']) assert.ok(supported.includes(key),key);
          assert.ok(visible.includes('Course and enrollment information supported'));
          assert.ok(el('printText').textContent.includes('lake.edu/catalog'));
          break;
        case 'intern':
          assert.equal(offer.title,'');
          assert.ok(supported.includes('duration') && supported.includes('program') && supported.includes('channel'));
          assert.ok(!el('location').value);
          break;
        case 'tuition': assert.ok(!rules.includes('payment') && !report.objectives.includes('vacancy')); break;
        case 'agency':
          assert.equal(offer.company,'Grove Labs');
          assert.equal(offer.domain,'private.invalid');
          assert.equal(offer.reference,'AX-1902');
          assert.equal(offer.title,'Research Analyst');
          break;
        case 'payment':
          for(const key of ['payment','identity','lookalike','pressure','selection']) assert.ok(rules.includes(key),key);
          assert.match(visible,/Do not pay/);
          for(const label of ['Aadhaar','PAN','Bank information']) assert.ok(visible.includes(label+' requested'));
          assert.equal(rules.filter(k=>k==='identity').length,1);
          for(const i of report.evidence.filter(i=>i.points)) assert.ok(visible.includes(i.detail));
          break;
        case 'student': assert.ok(rules.includes('reward')); assert.match(visible,/112.5–150/); break;
        case 'archive': assert.ok(report.historical && !offer.confirmed.title); break;
        case 'incomplete': assert.equal(offer.mode,'local'); assert.equal(calls.length,0); break;
        case 'anonymous': assert.equal(offer.confirmed.program,'Digital Botany'); break;
        case 'malformed': assert.equal(offer.domain,''); assert.ok(report.objectives.includes('employer')); break;
        case 'combined': assert.ok(report.objectives.includes('internship_terms') && report.objectives.includes('refund')); break;
        case 'timeout': assert.ok(report.trace.some(t=>t.status==='timeout') && calls.includes('tavily')); break;
        case 'empty': assert.equal(supported.length,0); assert.ok(calls.includes('tavily')); break;
      }
      console.log('Offline acceptance passed · '+scenario);
    }
  } finally {
    worker.stdin.end();
  }
}
