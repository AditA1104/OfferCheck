// Run with the synthetic FastAPI stream from tests/test_dashboard.py on stdin.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {readEvents, senderDomain, citation, reportText} from './src/dashboard.js';

let [response,localStream] = JSON.parse(readFileSync(0, 'utf8'));
assert.ok(response.length > 0);
function chunks(text) {
  const bytes = new TextEncoder().encode(text);
  return new ReadableStream({start(controller) {
    for (let i = 0; i < bytes.length; i += 13) controller.enqueue(bytes.slice(i, i+13));
    controller.close();
  }});
}
const events = [];
const report = await readEvents(chunks(response),'synthetic',event=>events.push(event));
assert.equal(report.heuristic_points,90);
assert.equal(report.risk,'Critical risk');
assert.equal(report.interaction.added,20);
assert.equal(report.interaction.floor,90);
assert.equal(report.interaction.evidence.length,2);
assert.deepEqual(report.unresolved,['payment_policy','sender']);
assert.equal(events.filter(e=>e.stage==='execution_completed').length,5);
assert.equal(events.filter(e=>e.stage==='discovery_started').length,5);
assert.equal(events[0].stage,'analysis_completed');
assert.ok(report.evidence.every(e=>!citation(e.url,report.mode)));
assert.ok(!response.includes('private-marker'));
for (const bad of ['', 'data: {}\n\n', 'data: junk\n\n',response.split('data: {"stage": "report"')[0],
  'data: {"stage":"failed","mode":"synthetic"}\n\n','a'.repeat(262145)])
  await assert.rejects(readEvents(chunks(bad),'synthetic',()=>{}));
await assert.rejects(readEvents(chunks(response),'live',()=>{}));
assert.equal(senderDomain('name@Company.com'),'company.com');
assert.equal(senderDomain('one@two@three.com'),null);
assert.equal(senderDomain('https://evil.example/'),null);
assert.equal(senderDomain(''), '');
const safe = 'https://apply.careers.microsoft.com/careers/job/123456';
assert.equal(citation(safe,'live').href,safe);
assert.equal(citation(safe,'synthetic'),null);
for (const bad of ['javascript:alert(1)','https://victim.com@evil.org','https://127.0.0.1/',
  'https://internal.local/', 'http://example.com/', 'https://example.com/../a',
  'https://example.com/?x=1','https://example.com:8080/'])
  assert.equal(citation(bad,'live'),null);
console.log('Passed: FastAPI stream, chunk boundaries, risk, error paths, privacy, citation safety.');

// Small in-memory DOM stand-in. No browser, packages, network or stored user data.
const elements = new Map();
class Element {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.className = '';
    this.value = '';
    this.dataset = {};
    this._text = '';
    this.classList = {
      contains: name=>this.className.split(' ').includes(name),
      add: name=>this.className += ' ' + name,
      remove: name=>this.className = this.className.replace(name,'')
    };
  }
  set id(key) { elements.set(key,this); }
  get textContent() { return this._text + this.children.map(c=>c.textContent).join(' '); }
  set textContent(value) { this._text=String(value); this.children=[]; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children=items; }
  setAttribute(name,value) { this[name]=value; }
  querySelector(selector) {
    for (const el of this.children) {
      if (selector === el.tag || selector === '.' + el.className) return el;
      const nested = el.querySelector(selector);
      if (nested) return nested;
    }
  }
  focus() {}
  scrollIntoView() {}
  reset() { for (const el of elements.values()) el.value=''; }
}
const html = readFileSync(new URL('./src/index.html',import.meta.url),'utf8');
for (const [,tag,key] of html.matchAll(/<(\w+)[^>]*?\sid="([^"]+)"/g)) new Element(tag).id=key;
const el = id=>elements.get(id);
globalThis.document = {
  getElementById:el,createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag),
  querySelectorAll:()=>[],body:new Element('body')
};
globalThis.Option = Element;
globalThis.window={scrollTo(){},confirm:()=>true};
const localEvents=[];
const localReport=await readEvents(chunks(localStream),'local',event=>localEvents.push(event));
assert.ok(localEvents.every(e=>e.provider==='local'));
assert.equal(localReport.local_only,true);
response=localStream;
const calls = [];
globalThis.fetch = async (path,options)=>{
  calls.push(path);
  if (path==='/health') return {ok:true,json:async()=>({ready:true,hosted:false,companies:['Microsoft'],
    roles:['Software Engineer'],live_available:false,ocr:true,samples:{fee:"Please pay a registration fee"}})};
  if (path==='/ocr') {
    assert.equal(options.headers['Content-Type'],'image/png');
    return {ok:true,json:async()=>({message:'Company: Microsoft'})};
  }
  if (path==='/extract') {
    const text=JSON.parse(options.body).message;
    const start=text.indexOf('pay a registration fee');
    return {ok:true,json:async()=>({fields:{company:'Microsoft',title:'Software Engineer',
      domain:'micr0soft.example',location:'Bengaluru'},ambiguous:[],
      spans:start<0?[]:[{start,end:start+22,label:'Upfront fee request'}]})};
  }
  assert.equal(path,'/investigate');
  assert.equal(options.headers['X-OfferCheck'],'1');
  const body=JSON.parse(options.body);
  assert.equal(body.domain,'micr0soft.example');
  assert.equal(body.mode,'local');
  assert.ok(!Object.hasOwn(body,'location'));
  assert.ok(!Object.hasOwn(body,'confirmed'));
  return {ok:true,body:chunks(response),headers:{get:()=> 'text/event-stream'}};
};
await import('./src/dashboard.js?ui-test');
await new Promise(resolve=>setImmediate(resolve));
assert.equal(el('start').disabled,false);
assert.ok(!el('live') && !el('demo'));
assert.match(el('modeNote').textContent,/Local-only/);
assert.equal(el('workspace').hidden,true);
await document.ondrop({preventDefault(){},dataTransfer:{files:[{type:'image/png',size:120}]}});
assert.deepEqual(calls,['/health']);
el('investigate').onclick({preventDefault(){}});
assert.equal(el('landing').hidden,true);
el('home').onclick();
assert.equal(el('workspace').hidden,true);
await el('tryDemo').onclick({preventDefault(){}});
assert.equal(el('workspace').hidden,false);
assert.equal(el('location').value,'Bengaluru');
assert.ok(el('preview').querySelector('mark'));
assert.equal(el('annotation').hidden,false);
el('location').value='Mumbai';
el('location').oninput();
await el('details').onsubmit({preventDefault(){}});
assert.deepEqual(calls,['/health','/extract','/investigate']);
assert.equal(el('summary').hidden,false);
assert.ok(el('summary').querySelector('progress'));
assert.ok(el('printText').textContent.includes('90/100'));
assert.ok(!el('printText').textContent.includes('private-marker'));
assert.ok(el('steps').querySelector('.why'));
assert.ok(el('rows').querySelector('details'));
const jump=el('summary').querySelector('.jump');
assert.ok(jump);
jump.onclick();
assert.ok(el('rows').children.some(row=>row.open && row.textContent.includes(jump.textContent.split(' ')[1])));
assert.ok(el('summary').textContent.includes('Mumbai'));
assert.ok(el('summary').textContent.includes('Critical risk'));
for(const id of ['summary','printText']) {
  const text=el(id).textContent;
  for(const label of ['Minimum 90 heuristic points (+20)', 'direct financial loss',
                      'Points are not a probability',localReport.interaction.evidence.join(' + ')])
    assert.ok(text.includes(label));
}
assert.match(el('summary').textContent,/Local-only analysis/);
assert.equal(el('rows').children.length,localReport.evidence.length+1);
assert.equal(el('events').children.length,localEvents.length);
assert.equal(el('steps').children.filter(item=>item.classList.contains('done')).length,0);
el('edit').onclick();
assert.equal(el('company').value,'Microsoft');
assert.equal(el('summary').hidden,true);
const originalStream=response;
const uncertain={...localReport,interaction:null,risk:'Inconclusive',band:'Few detected warning signs',heuristic_points:0,
  opportunity:'Combined training and internship program',program:true,
  unresolved:['sender','vacancy','employer','registry'],
  evidence:[{id:'E1',check:'message',state:'unverified',points:0,detail:'Fee disclosure',span:[0,5]}]};
response='data: '+JSON.stringify(uncertain)+'\n\n';
await el('details').onsubmit({preventDefault(){}});
for(const id of ['summary','printText']) {
  const content=el(id).textContent;
  for(const value of ['Inconclusive — insufficient evidence','Combined training','Confirmed facts','Unverified claims','Contradictory evidence'])
    assert.ok(content.includes(value));
  assert.doesNotMatch(content,/0\s*\/\s*100|Few detected/);
}
assert.ok(!el('summary').querySelector('progress'));
response=originalStream;
el('reset').onclick();
assert.equal(el('message').value,'');
assert.equal(el('rows').children.length,0);
console.log('Passed: mode gating, sample submission, timeline, report rendering, edit and reset.');
const image = {type:'image/png',size:120};
await document.ondrop({preventDefault(){},dataTransfer:{files:[image]}});
assert.equal(el('message').value,'Company: Microsoft');
el('reset').onclick();
await document.onpaste({preventDefault(){},clipboardData:{files:[image]}});
assert.equal(el('company').value,'Microsoft');
el('manual').onclick();
assert.equal(el('editor').hidden,true);
const count=calls.length;
await document.ondrop({preventDefault(){},dataTransfer:{files:[{type:'image/svg+xml',size:100}]}});
assert.equal(calls.length,count);
console.log('Passed: review corrections, highlights, inspector, drag/drop, clipboard, manual entry and rejected files.');

// A cancelled live preview must never submit to the investigation endpoint.
const previewCalls=[];
globalThis.fetch=async (path,options)=>{
  previewCalls.push(path);
  if(path==='/health') return {ok:true,json:async()=>({ready:true,hosted:false,roles:[],companies:[],live_available:true})};
  assert.equal(path,'/preview');
  assert.deepEqual(JSON.parse(options.body),{company:'Orbit',title:'Research Fellow'});
  return {ok:true,json:async()=>({company:'Orbit',legal:'Orbit',title:'Research Fellow'})};
};
await import('./src/dashboard.js?consent-test');
await new Promise(resolve=>setImmediate(resolve));
el('investigate').onclick({preventDefault(){}});
el('manual').onclick();
el('company').value='Orbit';
el('role').value='Research Fellow';
el('sender').value='private.example';
el('consent').close=value=>{el('consent').returnValue=value;el('consent').onclose();};
el('consent').showModal=()=>el('cancel').onclick();
await el('details').onsubmit({preventDefault(){}});
assert.deepEqual(previewCalls,['/health','/preview']);
assert.equal(el('start').disabled,false);
console.log('Passed: preview field minimization and cancelled live consent.');

const exported=reportText(report,{company:'Microsoft',title:'Software Engineer',
  message:'private-marker',domain:'hidden.example',reference:'private-id',
  engine:'Local rules only'},'2026-01-01');
for(const value of ['90/100','3/5','DEMO','Local rules only','Sender domain','E1'])
  assert.ok(exported.includes(value));
for(const value of ['private-marker','hidden.example','private-id','https://'])
  assert.ok(!exported.includes(value));
console.log('Passed: report coverage, engine attribution and export privacy.');

// Exercise consent twice on fictional inputs. Mock transport never opens a connection.
const submitted=[];
const example='Company: Orbit\nRole: Research Fellow';
globalThis.fetch=async (path,options)=>{
  if(path==='/health') return {ok:true,json:async()=>({ready:true,hosted:false,roles:[],companies:[],
    live_available:true,execution_limit:2,samples:{example}})};
  const body=JSON.parse(options.body);
  if(path==='/extract') return {ok:true,json:async()=>({fields:{company:'Orbit',title:'Research Fellow'},
    ambiguous:[],spans:[]})};
  if(path==='/preview') return {ok:true,json:async()=>({...body,legal:body.company})};
  submitted.push(body);
  const event={stage:'report',mode:'live',risk:'Inconclusive',heuristic_points:0,
    unresolved:['vacancy','employer','registry','sender'],evidence:[],providers:{},
    warning:'Limited verification',advice:'Verify independently.',usage:{attempts:1,confirmed:1,
      discoveries:1,credits:null,remaining:3},local_only:submitted.length===2};
  return {ok:true,body:chunks('data: '+JSON.stringify(event)+'\n\n'),headers:{get:()=> 'text/event-stream'}};
};
await import('./src/dashboard.js?example-test');
await new Promise(resolve=>setImmediate(resolve));
el('consent').showModal=()=>el('approve').onclick();
await el('tryDemo').onclick({preventDefault(){}});
assert.equal(submitted.length,0);
assert.equal(el('cta').textContent,'Review public terms');
await el('details').onsubmit({preventDefault(){}});
assert.equal(submitted.length,1);
assert.equal(submitted[0].mode,'live');
assert.equal(submitted[0].message,example);
assert.deepEqual(submitted[0].confirmed,{company:'Orbit',legal:'Orbit',title:'Research Fellow'});
assert.match(submitted[0].request_id,/^[a-f0-9]{32}$/);
assert.match(el('summary').textContent,/Produck credit usage unconfirmed/);
el('edit').onclick();
el('company').value='Pine';
await el('details').onsubmit({preventDefault(){}});
assert.equal(submitted.length,2);
assert.notEqual(submitted[0].request_id,submitted[1].request_id);
assert.match(el('printText').textContent,/Local-only analysis/);
assert.doesNotMatch(el('printText').textContent,/Synthetic|DEMO/);
console.log('Passed: live-first examples, repeated consent, distinct request IDs and local fallback.');
el('edit').onclick();
el('company').value='Alder';
assert.equal(el('cta').textContent,'Review public terms');
await el('details').onsubmit({preventDefault(){}});
assert.equal(submitted.length,3);
assert.equal(submitted[2].mode,'live');
assert.match(el('summary').textContent,/Live investigation/);
const programExport=reportText({...report,program:true,
  objectives:['program','fees','certification','partnerships','channel','eligibility'],
  unresolved:['partnerships','fees','certification','channel','eligibility'],
  economics:{pay:{currency:'USD',amount:450,frequency:'week'},hourly:[112.5,150]},
  diagnostics:{exa:'timeout · initialization'}},{company:'Alder'},'test');
for (const phrase of ['1/6 objectives supported','Corporate partnership','112.5–150','timeout · initialization'])
  assert.ok(programExport.includes(phrase));
console.log('Passed: live recovery after local fallback and objective-specific reporting.');

const sourceExport=reportText({...report,mode:'live',economics:{workload:{min_hours:60,max_hours:60}},
  trace:[{provider:'exa',purpose:'Search domain',status:'valid response',returned:3,relevant:2,findings:1}],
  evidence:[{id:'E1',source:'exa',check:'program',points:0,state:'supported',title:'Lake Lab catalog',
    excerpt:'Our program runs for eight weeks.',url:'https://example.edu/catalog',detail:'Organizer disclosure'}]},
  {company:'Lake Lab'},'test');
assert.ok(!sourceExport.includes('60–60'));
for(const phrase of ['60 hours','Lake Lab catalog','eight weeks','https://example.edu/catalog','2 relevant links'])
  assert.ok(sourceExport.includes(phrase));
console.log('Passed: single workload values, source excerpts and adaptive trace in exports.');

// Partial follow-up must keep the earlier finding and its attempt visible.
el('edit').onclick();
globalThis.fetch=async (path,options)=>{
  if(path==='/preview') return {ok:true,json:async()=>({company:'Lake',legal:'Lake',title:''})};
  const frames=[
    {provider:'exa',attempt:1,stage:'discovery_started',phase:'Public program'},
    {provider:'exa',attempt:1,stage:'response_checked',phase:'One finding'},
    {provider:'exa',attempt:2,stage:'discovery_started',phase:'Follow-up'},
    {provider:'exa',attempt:2,stage:'unavailable',phase:'ledger_locked'},
    {stage:'report',risk:'Inconclusive',heuristic_points:0,evidence:[],unresolved:['channel'],
      objectives:['program','channel'],headline:'Program supported · Application route unverified',
      diagnostics:{exa:'#1 evidence · #2 unavailable ledger_locked'},
      trace:[{attempt:1,provider:'exa',purpose:'Public program',status:'valid response',outcome:'evidence'},
             {attempt:2,provider:'exa',purpose:'Follow-up',status:'unavailable',phase:'ledger_locked'}],
      usage:{discoveries:1,attempts:1,confirmed:1,remaining:1,session_remaining:1,session_limit:15,
        application_remaining:10,application_limit:40},providers:{},warning:'Check applicability',advice:'Verify channel.'}
  ];
  return {ok:true,headers:{get:()=> 'text/event-stream'},body:chunks(frames.map(frame=>
    'data: '+JSON.stringify({...frame,mode:'live'})+'\n\n').join(''))};
};
await el('details').onsubmit({preventDefault(){}});
assert.equal(el('attempts').children.length,2);
assert.match(el('attempts').textContent,/#1 Exa · evidence/);
assert.match(el('attempts').textContent,/#2 Exa · ledger locked/);
assert.match(el('summary').textContent,/Program supported · Application route unverified/);
assert.match(el('capacity').textContent,/Session 1\/15 left/);
assert.equal(el('limit').textContent,'1');
console.log('Passed: partial follow-up visualization, program headline and capacity.');

// Exhausted installation capacity is not a negative search finding.
globalThis.fetch=async path=>{
  if(path==='/health') return {ok:true,json:async()=>({ready:true,hosted:false,companies:[],roles:[],live_available:false,
    availability:'budget',usage:{application_remaining:0,application_limit:96,remaining:0,session_remaining:15,session_limit:15}})};
  assert.equal(path,'/investigate');
  return {ok:true,headers:{get:()=> 'text/event-stream'},body:chunks(localStream)};
};
await import('./src/dashboard.js?budget-test');
await new Promise(resolve=>setImmediate(resolve));
el('investigate').onclick({preventDefault(){}});
el('company').value='Oak Studio';
await el('details').onsubmit({preventDefault(){}});
assert.match(el('summary').textContent,/Verification paused/);
assert.match(el('printText').textContent,/Installation 0\/96 left/);
assert.doesNotMatch(el('summary').textContent,/objectives supported/);
console.log('Passed: exhausted installation capacity is distinct from unsuccessful research.');

if(process.argv.includes('--acceptance')) {
  const {runAcceptance}=await import('./acceptance.mjs');
  await runAcceptance(el,chunks);
}

// Simulate a sleeping hosted service with a deterministic timer queue.
const realTimer=globalThis.setTimeout, realClear=globalThis.clearTimeout;
const timers=[];
globalThis.setTimeout=(fn,ms)=>{
  const timer={fn,ms};
  timers.push(timer);
  return timer;
};
globalThis.clearTimeout=timer=>{
  const index=timers.indexOf(timer);
  if(index>=0) timers.splice(index,1);
};
document.documentElement={dataset:{hosted:'true'}};
let probes=0, submissions=0, extracts=0;
const capability={ready:true,hosted:true,live_available:false,samples:{first:'A',second:'B'}};
globalThis.fetch=async(path,options)=>{
  if(path==='/health'){
    assert.equal(options.credentials,'omit');
    assert.equal(options.redirect,'error');
    probes++;
    if(probes===1) throw new TypeError('private-marker');
    if(probes<=3) return {ok:false,status:503};
    return {ok:true,json:async()=>capability};
  }
  if(path==='/extract'){
    extracts++;
    return {ok:true,json:async()=>({fields:{company:'Studio'},spans:[],ambiguous:[]})};
  }
  assert.equal(path,'/investigate');
  assert.equal(JSON.parse(options.body).mode,'local');
  submissions++;
  throw new TypeError('private-marker');
};
await import('./src/dashboard.js?recovery');
assert.equal(el('sample').disabled,true);
assert.equal(el('start').disabled,true);
await new Promise(resolve=>setImmediate(resolve));
assert.match(el('diagnostic').textContent,/blocked/);
assert.doesNotMatch(el('diagnostic').textContent,/private-marker/);
for(const ms of [1500,4000]){
  const retry=timers.shift();
  assert.equal(retry.ms,ms);
  await retry.fn();
}
assert.equal(probes,3);
assert.equal(timers.length,0);
assert.match(el('diagnostic').textContent,/503/);
await el('reconnect').onclick();
await el('reconnect').onclick();
assert.equal(el('scenario').children.length,2);
assert.equal(el('connection').textContent,'Hosted rules');
el('investigate').onclick({preventDefault(){}});
el('scenario').value='second';
await el('sample').onclick();
assert.equal(el('message').value,'B');
assert.equal(el('company').value,'Studio');
el('company').value='Edited';
el('company').oninput();
el('message').value='Replacement';
el('message').oninput({inputType:'insertFromPaste'});
assert.equal(el('company').value,'');
assert.equal(timers.length,0);
assert.equal(extracts,1);
assert.match(el('parseStatus').textContent,/Draft/);
await el('extractDetails').onclick();
assert.equal(extracts,2);
await el('details').onsubmit({preventDefault(){}});
assert.equal(el('connection').textContent,'Disconnected');
await el('reconnect').onclick();
assert.equal(submissions,1);
assert.equal(extracts,2);
assert.equal(timers.length,0);
assert.equal(el('message').value,'Replacement');
assert.equal(el('phase').textContent,'Interrupted');
el('edit').onclick();
globalThis.fetch=async path=>{
  assert.equal(path,'/extract');
  return {ok:false,status:502};
};
await el('sample').onclick();
assert.equal(el('start').disabled,true);
assert.equal(el('company').value,'');
assert.equal(el('reconnect').disabled,false);
assert.match(el('diagnostic').textContent,/502/);
assert.equal(timers.length,0);
globalThis.fetch=async()=>({ok:false,status:403});
await el('reconnect').onclick();
assert.match(el('diagnostic').textContent,/Access denied/);
assert.equal(timers.length,0);
globalThis.fetch=async()=>({ok:true,json:async()=>({...capability,hosted:false,live_available:true})});
await el('reconnect').onclick();
assert.equal(el('start').disabled,true);
assert.match(el('diagnostic').textContent,/Unexpected/);
let coldCalls=0;
globalThis.fetch=async path=>{
  assert.equal(path,'/health');
  if(++coldCalls<3) return {ok:true,status:200,headers:{get:()=> 'text/html'}};
  return {ok:true,json:async()=>({...capability,hosted:true,live_available:false})};
};
await el('reconnect').onclick();
for(const delay of [15000,45000]) {
  const next=timers.shift();
  assert.equal(next.ms,delay);
  assert.match(el('diagnostic').textContent,/waking up/);
  await next.fn();
}
assert.equal(el('connection').textContent,'Hosted rules');
assert.equal(coldCalls,3);
globalThis.setTimeout=realTimer;
globalThis.clearTimeout=realClear;
console.log('Passed: bounded probes, reconnect, scenario refresh, replacement paste and no replay.');

// Hosted capability and consent contract. No network or browser.
const hostedCalls=[];
let databaseDown=false;
globalThis.fetch=async(path,options)=>{
  hostedCalls.push(path);
  if(path==='/health') return {ok:true,json:async()=>({...capability,pilot:true,hosted:true,live_available:false})};
  const body=JSON.parse(options.body);
  if(path==='/access'){
    assert.equal(options.credentials,'same-origin');
    if(databaseDown) return {ok:false,status:503};
    return {ok:true,json:async()=>({invitations:true,execution_limit:5,
      usage:{access:body.code?'invitation':'trial',remaining:2,availability:'ready'}})};
  }
  if(path==='/preview'){
    assert.equal(options.credentials,'omit');
    return {ok:true,json:async()=>({company:'Orbit',legal:'Orbit',title:'Data Analyst'})};
  }
  assert.equal(path,'/investigate');
  assert.equal(options.credentials,'same-origin');
  assert.equal(body.approved_limit,2);
  assert.equal(body.mode,'live');
  assert.equal(body.confirmed.company,'Orbit');
  assert.ok(!Object.hasOwn(body,'code'));
  const result={stage:'report',mode:'live',hosted:true,local_only:false,heuristic_points:0,
    risk:'Inconclusive',unresolved:['sender'],evidence:[],providers:{},warning:'Limited',advice:'Check the sender',
    usage:{discoveries:1,attempts:1,confirmed:1,availability:'budget',remaining:0}};
  return {ok:true,body:chunks('data: '+JSON.stringify(result)+'\n\n'),headers:{get:()=> 'text/event-stream'}};
};
await import('./src/dashboard.js?hosted-pilot');
await new Promise(resolve=>setImmediate(resolve));
assert.match(el('connection').textContent,/Live available/);
assert.match(el('modeNote').textContent,/trial/);
el('investigate').onclick({preventDefault(){}});
el('rulesOnly').checked=true;
el('rulesOnly').onchange();
assert.equal(el('cta').textContent,'Analyze text');
el('rulesOnly').checked=false;
el('rulesOnly').onchange();
el('company').value='Orbit';
el('role').value='Data Analyst';
el('consent').showModal=()=>el('cancel').onclick();
await el('details').onsubmit({preventDefault(){}});
assert.deepEqual(hostedCalls,['/health','/access','/preview']);
el('consent').showModal=()=>el('approve').onclick();
await el('details').onsubmit({preventDefault(){}});
assert.match(el('eyebrow').textContent,/Hosted live investigation/);
assert.doesNotMatch(el('printText').textContent,/No public research/);
el('edit').onclick();
assert.equal(el('cta').textContent,'Analyze text');
el('inviteCode').value='fixture';
await el('redeem').onclick();
assert.equal(el('inviteCode').value,'');
assert.match(el('modeNote').textContent,/Invitation access/);
const previousFetch=globalThis.fetch;
globalThis.fetch=async(path,options)=>path==='/access'?
  {ok:true,json:async()=>({invitations:true,execution_limit:5,
    usage:{access:'invitation',remaining:0,availability:'spent'}})}:previousFetch(path,options);
await el('reconnect').onclick();
assert.equal(el('invitation').hidden,true);
assert.equal(el('cta').textContent,'Analyze text');
assert.match(el('modeNote').textContent,/Do not resubmit/);
globalThis.fetch=previousFetch;
databaseDown=true;
await el('reconnect').onclick();
assert.equal(el('start').disabled,false);
assert.equal(el('cta').textContent,'Analyze text');
assert.match(el('modeNote').textContent,/database unavailable/);
assert.equal(hostedCalls.filter(path=>path==='/investigate').length,1);
console.log('Passed: hosted trial, optional invitation, consent, execution cap and rules fallback.');

// A rejected first-party cookie must never produce a live CTA.
const probesOnly=[];
globalThis.fetch=async(path,options)=>{
  probesOnly.push(path);
  if(path==='/health') return {ok:true,json:async()=>({...capability,pilot:true,hosted:true,live_available:false})};
  assert.equal(path,'/access');
  if(JSON.parse(options.body).verify) return {ok:false,status:403};
  return {ok:true,json:async()=>({verify_cookie:true,execution_limit:3,
    usage:{remaining:3,access:'trial',availability:'ready'}})};
};
await el('reconnect').onclick();
assert.deepEqual(probesOnly,['/health','/access','/access']);
assert.match(el('modeNote').textContent,/cookie unavailable/);
assert.equal(el('cta').textContent,'Analyze text');
assert.equal(el('start').disabled,false);
console.log('Passed: blocked first-party cookie leaves rules available without trial admission.');
