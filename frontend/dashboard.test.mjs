// Run with the synthetic FastAPI stream from tests/test_dashboard.py on stdin.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {readEvents, senderDomain, citation} from './src/dashboard.js';

const response = readFileSync(0, 'utf8');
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
assert.equal(report.heuristic_points,65);
assert.equal(report.risk,'Very high risk');
assert.deepEqual(report.unresolved,['sender']);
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
const calls = [];
globalThis.fetch = async (path,options)=>{
  calls.push(path);
  if (path==='/health') return {json:async()=>({ready:true,companies:['Microsoft'],
    roles:['Software Engineer'],live_available:false,ocr:true})};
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
  assert.equal(body.mode,'synthetic');
  assert.ok(!Object.hasOwn(body,'location'));
  assert.ok(!Object.hasOwn(body,'confirmed'));
  return {ok:true,body:chunks(response),headers:{get:()=> 'text/event-stream'}};
};
await import('./src/dashboard.js?ui-test');
await new Promise(resolve=>setImmediate(resolve));
assert.equal(el('start').disabled,false);
el('live').onclick();
assert.equal(el('start').disabled,true);
el('demo').onclick();
await el('sample').onclick();
assert.equal(el('location').value,'Bengaluru');
assert.ok(el('preview').querySelector('mark'));
assert.equal(el('annotation').hidden,false);
el('location').value='Mumbai';
el('location').oninput();
await el('details').onsubmit({preventDefault(){}});
assert.deepEqual(calls,['/health','/extract','/investigate']);
assert.equal(el('summary').hidden,false);
assert.ok(el('rows').querySelector('details'));
assert.ok(el('summary').textContent.includes('Mumbai'));
assert.ok(el('summary').textContent.includes('Very high risk'));
assert.ok(el('summary').textContent.includes('Sender domain'));
assert.equal(el('rows').children.length,report.evidence.length+1);
assert.equal(el('events').children.length,events.length);
assert.equal(el('steps').children.filter(item=>item.classList.contains('done')).length,5);
el('edit').onclick();
assert.equal(el('company').value,'Microsoft');
assert.equal(el('summary').hidden,true);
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
  if(path==='/health') return {json:async()=>({ready:true,roles:[],companies:[],live_available:true})};
  assert.equal(path,'/preview');
  assert.deepEqual(JSON.parse(options.body),{company:'Orbit',title:'Research Fellow'});
  return {ok:true,json:async()=>({company:'Orbit',legal:'Orbit',title:'Research Fellow'})};
};
await import('./src/dashboard.js?consent-test');
await new Promise(resolve=>setImmediate(resolve));
el('live').onclick();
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
