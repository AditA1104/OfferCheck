// No storage or third-party requests. The report and timings come from FastAPI.
const $ = id => document.getElementById(id);
const icons = {
  image:'M3 4h18v16H3zM3 16l5-5 5 5 3-3 5 5M16 8h.1',
  moon:'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z',
  pen:'M3 21l5-1L21 7l-4-4L4 16zM14 6l4 4',
  pin:'M12 22S4 14 4 9a8 8 0 1 1 16 0c0 5-8 13-8 13M15 9a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 5 2l-2 2v1m0 3h.01',
  flask:'M9 3h6m-5 0v7L4 20q0 1 2 1h12q2 0 2-1l-6-10V3M8 14h8',
  pulse:'M2 12h5l3-9 4 18 3-9h5',
  file:'M14 2H5v20h14V7l-5-5v6h5M9 12h6m-6 4h5',
  wand:'M3 19 15 7l3 3L6 22zM12 10l3 3M6 3v6M3 6h6m11-4v4m-2-2h4m-3 11v6m-3-3h6',
  building:'M3 21h18M5 21V3h10v18m0-13h5v13M9 7h2m-2 4h2m-2 4h2',
  case:'M3 7h18v13H3zM9 7V4h6v3M3 12q9 4 18 0m-9 1v2',
  mail:'M2 5h20v14H2zM2 6l10 7L22 6',
  hash:'M5 9h16M3 15h16M10 3 7 21M17 3l-3 18',
  lock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3m-4 5v2',
  scan:'M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5M2 12h20',
  arrow:'M4 12h16m-6-6 6 6-6 6',
  registry:'M2 8l10-6 10 6H2m3 3v7m5-7v7m4-7v7m5-7v7M2 21h20',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6',
  globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-9 10 0 20 9-10 0-20'
};
const providers = {
  companyenrich:['Employer identity','CompanyEnrich','building'],
  gleif:['Legal registration','GLEIF','registry'],
  exa:['Official vacancies','Exa','case'],
  tavily:['Independent research','Tavily','search'],
  firecrawl:['Website verification','Firecrawl','globe']
};
const labels = {
  identity_research:'Independent identity research', evidence_added:'Evidence received', analysis_completed:'Local analysis complete',discovery_started:'Discovering',
  discovery_completed:'Discovered',execution_started:'Checking',execution_completed:'Complete',
  timeout:'Timed out',unavailable:'Unavailable',skipped:'Skipped',fallback_to_careers_search:'Fallback'
};
const checks = {sender:'Sender domain',registry:'Legal entity',employer:'Employer',
  vacancy:'Vacancy',vacancy_search:'Listing search',message:'Offer text',context:'External context'};
const states = {supported:'Supported',unavailable:'Unavailable',unverified:'Unverified',
  suspicious:'Suspicious',contradicted:'Contradicted'};

function node(tag, content, css) {
  const el = document.createElement(tag);
  if (content !== undefined) el.textContent = content;
  if (css) el.className = css;
  return el;
}
function icon(el, name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  const path = document.createElementNS(svg.namespaceURI,'path');
  for (const [attr,value] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor',
    'stroke-width':'1.8','stroke-linejoin':'round','stroke-linecap':'round','aria-hidden':'true'}))
    svg.setAttribute(attr,value);
  path.setAttribute('d',icons[name]);
  svg.append(path);
  el.append(svg);
  return el;
}

// No links in synthetic reports. Never fetch, preview or embed citations.
export function citation(value,mode) {
  if (mode !== 'live' || typeof value !== 'string' || value.length > 512 ||
      !/^https:\/\/(?:[a-z0-9-]+\.)+[a-z]{2,}(?:\/[a-z0-9._~/-]*)?$/i.test(value)) return null;
  try {
    const url = new URL(value);
    if (url.href !== value && url.href !== value + '/') return null;
    if (/\.(local|internal|localhost|test|invalid|example|lan|home|arpa)$/.test(url.hostname)) return null;
    return url;
  } catch { return null; }
}

export function senderDomain(value) {
  const parts = value.trim().split('@');
  if (parts.length > 2 || (parts.length === 2 && !parts[0])) return null;
  const domain = parts.at(-1);
  if (!value.trim()) return '';
  return domain.length <= 253 && /^[\p{L}\p{N}-]+(?:\.[\p{L}\p{N}-]+)+$/u.test(domain)
    ? domain.toLowerCase() : null;
}

export async function readEvents(stream, mode, update) {
  const decoder = new TextDecoder('utf-8',{fatal:true});
  const reader = stream.getReader();
  let buffer = '', total = 0;
  try {
    while (true) {
      const {done,value} = await reader.read();
      if (done) throw Error('incomplete');
      total += value.length;
      if (total > 262144) throw Error('size');
      buffer += decoder.decode(value,{stream:true});
      const frames = buffer.split(/\r?\n\r?\n/);
      buffer = frames.pop();
      for (const frame of frames) {
        if (!frame.startsWith('data: ')) throw Error('format');
        const event = JSON.parse(frame.slice(6));
        if (event.mode !== mode) throw Error('mode');
        if (event.stage === 'report') {
          if (!Array.isArray(event.evidence) || !Array.isArray(event.unresolved) ||
              !Number.isInteger(event.heuristic_points) || event.heuristic_points < 0 ||
              event.heuristic_points > 100) throw Error('report');
          return event;
        }
        if (!Object.hasOwn(labels,event.stage) ||
            (event.provider !== 'local' && !Object.hasOwn(providers,event.provider))) throw Error('event');
        update(event);
      }
    }
  } finally { await reader.cancel().catch(()=>{}); }
}

function timeline() {
  $('steps').replaceChildren();
  $('events').replaceChildren();
  $('log').hidden = true;
  $('log').open = false;
  for (const [id,[name,provider,symbol]] of Object.entries(providers)) {
    const item = node('li',undefined,'step');
    item.id = id;
    const text = node('div');
    text.append(node('strong',name),node('small',provider));
    item.append(icon(node('i'),symbol),text,node('span','Pending','status'));
    $('steps').append(item);
  }
}
function activity(event) {
  const {provider,stage,elapsed_ms} = event;
  let name = 'OfferCheck';
  if (stage === 'evidence_added') {
    name = event.item.id + ' · ' + checks[event.item.check];
    appendFinding(event.item,event.mode);
  }
  if (provider !== 'local') {
    const item = $(provider);
    name = providers[provider][1];
    if (stage === 'fallback_to_careers_search') item.querySelector('strong').textContent='Vacancy fallback';
    const state = stage === 'execution_completed' ? 'done' :
      ['skipped','timeout','unavailable'].includes(stage) ? 'warn' : 'busy';
    item.className = 'step ' + state;
    item.querySelector('.status').textContent = labels[stage];
    if (stage === 'execution_completed' && Number.isInteger(elapsed_ms))
      item.querySelector('small').textContent = name + ' · ' + elapsed_ms + ' ms';
  }
  const timing = Number.isInteger(elapsed_ms) ? ' · ' + elapsed_ms + ' ms' : '';
  $('events').append(node('li',name + ' · ' + labels[stage] + timing));
  $('log').hidden = false;
}
function finishSteps(ended) {
  for (const item of $('steps').children) {
    if (item.className === 'step') item.querySelector('.status').textContent = ended ? 'Not needed' : 'Not run';
    if (item.classList.contains('busy')) {
      item.className = 'step warn';
      item.querySelector('.status').textContent = 'Incomplete';
    }
  }
}
let current;
const fieldIds = {company:'company',title:'role',domain:'sender',reference:'ref',location:'location',employment:'employment'};
const limits = {
  employer:'A company directory cannot verify who sent an email.',
  sender:'The From line can be spoofed. Contact the company using an independently sourced address.',
  registry:'An active legal entity does not authenticate its recruiters.',
  context:'Search results are leads. Check the publisher and date before relying on them.',
  vacancy_search:'Listings can expire. A similar job title alone cannot confirm a specific offer.',
  vacancy:'A real listing can be copied. Verify the exact job ID and recruitment channel.',
  message:'Local language rules can miss context. Review the highlighted wording below.'
};
function appendFinding(item,mode) {
  const vacancy = current.title + (current.reference ? ' · #' + current.reference : '');
  const claims = {sender:current.domain || 'Not supplied',message:'Recruitment message',
    vacancy,vacancy_search:vacancy};
  const row = node('details',undefined,'finding');
  const head = node('summary',undefined,'pair');
  const claim = node('div'), evidence = node('div');
  const source = providers[item.source]?.[1] || 'Local analysis';
  claim.append(node('small',checks[item.check]),node('strong',claims[item.check] || current.company));
  evidence.append(node('small',item.id + ' · ' + source),
    node('strong',states[item.state] + ' · ',Object.hasOwn(states,item.state) ? item.state : ''),
    node('span',item.detail));
  head.append(claim,evidence);
  const more = node('div',undefined,'inside');
  more.append(node('strong',item.points ? '+' + item.points + ' heuristic points' : 'No points added'),
    node('p',limits[item.check]));
  if (Array.isArray(item.span) && item.span.length===2) {
    const [start,end]=item.span;
    const chars=Array.from(current.message);
    if (Number.isInteger(start) && Number.isInteger(end) && start>=0 && end<=chars.length && end>start)
      more.append(node('blockquote','“'+chars.slice(start,end).join('')+'”'));
  }
  const url = citation(item.url,mode);
  if (url) {
    const link = node('a','Open source · ' + url.hostname + ' ↗');
    link.href=url.href; link.rel='noopener noreferrer'; link.target='_blank';
    more.append(link);
  } else more.append(node('p',mode==='synthetic' ? 'Demo · No external citation.' : 'No direct public link available.'));
  row.append(head,more);
  $('rows').append(row);
}
function render(report) {
  const box = $('summary'), points = report.heuristic_points;
  const heading = node('div',undefined,'row');
  const score = node('div',points,'score');
  score.append(node('small','/ 100'));
  heading.append(node('h2',report.risk,points >= 35 ? 'suspicious' : ''),score);
  const meter = node('meter');
  meter.max=100; meter.low=15; meter.high=35; meter.optimum=0; meter.value=points;
  meter.setAttribute('aria-label','Heuristic risk points');
  box.replaceChildren(node('div',report.mode === 'live' ? 'Live assessment' : 'Demo · Synthetic provider evidence','kicker'),
    heading,meter,node('p',report.warning),node('h3','What affected the score'));
  const reasons = report.evidence.filter(item=>item.points);
  for (const item of reasons) {
    const reason = node('div',undefined,'row reason');
    reason.append(node('span',item.id + ' · ' + item.detail),node('strong','+' + item.points,'suspicious'));
    box.append(reason);
  }
  if (!reasons.length) box.append(node('p','No scored indicators detected. Missing evidence adds no points.'));
  box.append(node('h3','Unresolved checks'),node('p',report.unresolved.map(k=>checks[k]).join(' · ') ||
    'All core checks have support. The recruiter’s identity still needs confirmation.'),
    node('h3','Recommended action'),node('p',report.advice));
  if (report.unresolved.includes('sender')) box.append(node('p','Find the employer’s contact independently. Avoid replying to the supplied address until confirmed.'));
  if (current.employment) box.append(node('p','Employment type: '+current.employment+' · Local only.'));
  if (current.historical) box.append(node('p','Check the offer against records from its original date. Current job searches were skipped.'));
  else if (report.unresolved.includes('vacancy')) box.append(node('p','Compare the reference and job title with the official careers site.'));
  if (current.location) box.append(node('p','Claimed location: ' + current.location + ' · Local only, not verified.'));
  if ($('rows').children.length !== report.evidence.length+1) {
    resetRows(report.mode);
    for (const item of report.evidence) appendFinding(item,report.mode);
  }
  $('title').textContent='Investigation report';
  $('actions').hidden=false;
  $('title').focus();
}
function resetRows(mode) {
  const header = node('div',undefined,'pair');
  header.append(node('span','Offer claim'),node('span',mode==='live' ? 'Investigation evidence' : 'Demo evidence'));
  $('rows').replaceChildren(header);
}
function annotate(box,text,spans) {
  // Python indices count Unicode code points rather than JavaScript UTF-16 units.
  const chars=Array.from(text);
  let last=0;
  box.replaceChildren();
  for (const {start,end,label} of spans) {
    if (start<last || end>chars.length || end<=start) continue;
    const mark=node('mark',chars.slice(start,end).join(''));
    mark.title=label;
    box.append(node('span',chars.slice(last,start).join('')),mark);
    last=end;
  }
  box.append(node('span',chars.slice(last).join('')));
}
function fingerprint() {
  for(let i=1;i<24;i++) {
    const r=i*3.2;
    const path=document.createElementNS('http://www.w3.org/2000/svg','path');
    path.setAttribute('d','M '+(-r-9)+' 82 C '+(-r+19)+' 46 '+(-r)+' 21 '+(-r)+' 0 a '+r+' '+r+' 0 0 1 '+2*r+' 0 Q '+(r+7)+' 45 '+(r-8)+' 84');
    if(i%3===0) path.setAttribute('stroke-dasharray','46 7 90 4');
    $('ridges').append(path);
  }
}
function post(path,data,type='application/json',signal=AbortSignal.timeout(20000)) {
  return fetch(path,{method:'POST',redirect:'error',cache:'no-store',credentials:'omit',signal,
    headers:{'Content-Type':type,'X-OfferCheck':'1'},body:type==='application/json'?JSON.stringify(data):data});
}
function notice(text='') {
  $('error').textContent=text;
  $('error').hidden=!text;
}
function init() {
  fingerprint();
  document.querySelectorAll('[data-icon]').forEach(el=>icon(el,el.dataset.icon));
  let mode='synthetic', tab='paste', ready=false, liveAvailable=false, vision=false;
  let historical=false, busy=false, pending=false, generation=0, debounce, parsed='', spans=[];
  const corrected=new Set();
  function controls() {
    $('start').disabled=!ready || busy || pending || (mode==='live' && !liveAvailable);
    for (const id of ['fields','message','sample','clear','live','demo','paste','manual','image','file'])
      $(id).disabled=busy;
    $('browse').disabled=!vision || busy;
    $('cta').textContent=busy ? 'Processing…' : pending ? 'Reading message…' :
      mode==='live' ? 'Review public terms' : 'Run investigation';
  }
  function select(next) {
    mode=next;
    const demo=mode==='synthetic';
    $('demo').setAttribute('aria-pressed',String(demo));
    $('live').setAttribute('aria-pressed',String(!demo));
    $('sample').hidden=!demo;
    $('modeNote').textContent=demo ? 'Demo mode · Synthetic provider results, no external calls.' :
      liveAvailable ? 'Confirm public search terms before any live requests.' :
      'Live mode unavailable. Start a fresh server with --live-free-credits.';
    controls();
  }
  function switchTab(next) {
    tab=next;
    for(const name of ['paste','manual','image']) $(name).setAttribute('aria-pressed',String(name===tab));
    $('editor').hidden=tab!=='paste';
    $('upload').hidden=tab!=='image';
    $('manualNote').hidden=tab!=='manual';
    $('annotation').hidden=tab==='manual' || !spans.length;
    if (tab==='manual') $('company').focus();
    if (tab==='paste') $('message').focus();
  }
  function count() {
    $('length').textContent=$('message').value.length.toLocaleString('en-US')+' / 8,000';
  }
  function reset(clear) {
    if(clear) {
      generation++; clearTimeout(debounce); pending=false; corrected.clear();
      $('details').reset(); $('preview').replaceChildren(); spans=[]; parsed=''; historical=false; $('analysisNote').textContent='';
      $('annotation').hidden=true; $('parseStatus').textContent='Awaiting input';
      $('reviewNote').textContent='Details fill in as you paste. Check and correct them here.';
      switchTab('paste');
    }
    current=null;
    for(const id of ['rows','summary','marked','terms','suggestions']) $(id).replaceChildren();
    for(const id of ['results','summary','comparison','actions','original']) $(id).hidden=true;
    $('entry').hidden=$('modes').hidden=false;
    $('title').textContent='Investigate an offer';
    $('subtitle').textContent='Check the sender, employer and vacancy before you trust a job offer.';
    $('eyebrow').textContent='Recruitment forensics';
    count(); timeline(); notice(); select(clear || !liveAvailable?'synthetic':mode);
  }
  async function extract() {
    const text=$('message').value, ticket=++generation;
    clearTimeout(debounce); count(); spans=[]; $('annotation').hidden=true;
    pending=true; controls(); $('parseStatus').textContent='Reading locally…';
    try {
      const reply=await post('/extract',{message:text});
      if(!reply.ok) throw Error();
      const result=await reply.json();
      if(ticket!==generation) return;
      for(const [key,id] of Object.entries(fieldIds)) {
        if(!corrected.has(id)) $(id).value=result.fields[key] || '';
      }
      parsed=text; spans=result.spans;
      historical=Boolean(result.historical);
      const engine=result.engine==='on-device'?'Apple on-device review + rules':'Local rules';
      $('analysisNote').textContent=text ? engine +
        (result.suggested?.length ? ' · Confirm suggested '+result.suggested.join(', ') : '')+
        (historical ? ' · Old or uncertain date. Current vacancy checks will be skipped.' : '') : '';
      annotate($('preview'),text,spans);
      $('annotation').hidden=tab==='manual'||!spans.length;
      const n=Object.keys(result.fields).length;
      $('parseStatus').textContent=text ? n+' details · '+spans.length+' flagged phrases' : 'Awaiting input';
      $('reviewNote').textContent=result.ambiguous.length ?
        'Multiple values for '+result.ambiguous.join(', ')+'. Confirm manually.' :
        'Check these details before continuing. Your corrections take priority.';
    } catch {
      if(ticket===generation) {
        $('parseStatus').textContent='Extraction failed';
        notice('Could not read the message locally. Check its length or use manual entry.');
      }
    } finally {
      if(ticket===generation) { pending=false; controls(); }
    }
  }
  for(const id of Object.values(fieldIds)) $(id).oninput=()=>corrected.add(id);
  $('message').oninput=()=>{
    generation++; clearTimeout(debounce); count(); pending=true; controls();
    $('annotation').hidden=true;
    $('parseStatus').textContent='Reading locally…';
    debounce=setTimeout(extract,350);
  };
  function replaceOK() {
    return !['message',...Object.values(fieldIds)].some(id=>$(id).value.trim()) ||
      window.confirm('Replace the current message and details?');
  }
  $('sample').onclick=async()=>{
    if(!replaceOK()) return;
    reset(true);
    $('message').value=['From: Recruiting <recruitment@micr0soft.example>',
      'Subject: Job offer – Software Engineer at Microsoft','Location: Bengaluru','',
      'Congratulations! Please pay a registration fee of ₹2,500 to receive your offer letter.'].join('\n');
    await extract();
  };
  for (const name of ['paste','image','manual']) $(name).onclick=()=>switchTab(name);
  $('edit').onclick=()=>{reset(false); $('company').focus();};
  $('reset').onclick=$('clear').onclick=()=>reset(true);
  $('help').onclick=()=>$('guide').showModal();
  $('close').onclick=()=>$('guide').close();
  $('theme').onclick=()=>{
    const dark=document.documentElement.classList.toggle('dark');
    $('theme').setAttribute('aria-pressed',String(dark));
  };
  $('demo').onclick=()=>{select('synthetic'); if(ready) notice();};
  $('live').onclick=()=>{select('live'); if(ready) notice(liveAvailable?'':'Live checks are disabled or already used. Demo mode remains available.');};
  async function readImage(file) {
    if(busy || !$('results').hidden) return;
    if(!vision) return notice('Vision is unavailable. Paste text or use manual entry.');
    if(!file || !['image/png','image/jpeg'].includes(file.type) || file.size>5*1024*1024)
      return notice('Select one PNG or JPEG up to 5 MiB.');
    if(!replaceOK()) return;
    busy=true; controls(); notice(); switchTab('image');
    $('ocrNote').textContent='Reading screenshot with local Vision…';
    try {
      const response=await post('/ocr',file,file.type);
      if(response.status===503) return notice('Local Vision is unavailable. Paste the text or enter the details manually.');
      if(!response.ok) throw Error();
      const data=await response.json();
      const previousMode=mode;
      reset(true); select(previousMode);
      $('message').value=data.message;
      await extract();
    } catch {
      notice('Vision could not read this image. Try a clear, upright crop under 16 megapixels or paste the text.');
    } finally {
      busy=false; controls();
      $('ocrNote').textContent='Local macOS Vision · PNG or JPEG · 5 MiB max';
    }
  }
  $('browse').onclick=()=>$('file').click();
  $('file').onchange=()=>{
    const file=$('file').files[0]; $('file').value='';
    if(file) return readImage(file);
  };
  document.ondragover=event=>{
    event.preventDefault();
    if(!busy) $('drop').classList.add('drag');
  };
  document.ondragleave=()=>$('drop').classList.remove('drag');
  document.ondrop=event=>{
    event.preventDefault(); document.ondragleave();
    if(event.dataTransfer.files.length===1) return readImage(event.dataTransfer.files[0]);
    notice('Drop a single PNG or JPEG. Paste text directly into the editor.');
  };
  document.onpaste=event=>{
    const files=event.clipboardData?.files;
    if(!files?.length) return;
    event.preventDefault();
    if(files.length===1) return readImage(files[0]);
    notice('Paste a single screenshot.');
  };
  function confirmPublic(terms) {
    $('terms').replaceChildren();
    for(const [field,label] of [['company','Employer'],['legal','Registry name'],['title','Job title']]) {
      if(terms[field]) $('terms').append(node('dt',label),node('dd',terms[field]));
    }
    return new Promise(resolve=>{
      const dialog=$('consent');
      dialog.onclose=()=>{ $('terms').replaceChildren(); resolve(dialog.returnValue==='approve'); };
      $('cancel').onclick=()=>dialog.close('cancel');
      $('approve').onclick=()=>dialog.close('approve');
      dialog.returnValue='cancel';
      dialog.showModal();
      $('cancel').focus();
    });
  }
  function begin(offer) {
    current=offer; timeline(); resetRows(mode);
    $('entry').hidden=$('modes').hidden=true;
    $('results').hidden=$('comparison').hidden=$('summary').hidden=false;
    $('summary').replaceChildren(node('h2','Evaluating evidence…'),node('p','Risk points appear when the assessment is complete.'));
    $('eyebrow').textContent=mode==='live'?'Live investigation':'Demo · Synthetic provider evidence';
    $('title').textContent='Investigation in progress';
    $('subtitle').textContent=[offer.company,offer.title].filter(Boolean).join(' · ');
    $('title').focus();
    $('phase').textContent='Investigating…';
    $('phaseNote').textContent=mode==='live'?'Live provider activity':'Demo · Simulated activity';
    $('original').hidden=!offer.message;
    $('originNote').textContent='Highlighted phrases are local indicators. Links are plain text.';
    annotate($('marked'),offer.message,spans);
    $('suggestions').replaceChildren();
    for (const s of spans.filter(s=>s.advisory)) {
      const quote=Array.from(offer.message).slice(s.start,s.end).join('');
      if(quote) $('suggestions').append(node('p','Apple on-device suggestion · '+s.label+
        ' · No points added'),node('blockquote','“'+quote+'”'));
    }
    $('results').classList.add('running');
  }
  $('details').onsubmit=async event=>{
    event.preventDefault();
    if(busy || !ready || !$('results').hidden || mode==='live' && !liveAvailable) return;
    const message=tab==='manual'?'':$('message').value;
    if(tab!=='manual' && (pending || parsed!==message)) {
      await extract();
      if(parsed!==message || busy || pending) return;
    }
    const domain=senderDomain($('sender').value);
    if(domain===null) return notice('Enter a sender domain without a URL or path.');
    const offer={company:$('company').value.trim(),title:$('role').value.trim(),
      historical:Boolean($("archive").checked || (message && historical)),domain,reference:$('ref').value.trim(),message,mode};
    if(!offer.company) return notice('Enter or confirm the employer before investigating.');
    busy=true; controls(); notice();
    let timer, deadline, started=false;
    let failure='Investigation interrupted. No complete report received.';
    try {
      if(mode==='live') {
        const response=await post('/preview',{company:offer.company,title:offer.historical ? '' : offer.title});
        if(!response.ok) return notice('Use short public names without contact details, links or long numbers.');
        const terms=await response.json();
        if(!await confirmPublic(terms)) return;
        offer.confirmed=terms;
        liveAvailable=false;
      }
      started=true;
      begin({...offer,employment:$('employment').value.trim(),location:$('location').value.trim()});
      const start=performance.now();
      function tick() {
        const seconds=Math.floor((performance.now()-start)/1000);
        $('timer').textContent=[Math.floor(seconds/60),seconds%60].map(n=>String(n).padStart(2,'0')).join(':');
      }
      tick(); timer=setInterval(tick,1000);
      const controller=new AbortController();
      deadline=setTimeout(()=>controller.abort(),55000);
      const response=await post('/investigate',offer,'application/json',controller.signal);
      if(!response.ok) {
        failure=({403:'Live mode unavailable.',413:'Offer text is too large.',422:'Check the public terms, domain and reference.',
          429:'Another investigation is running.'})[response.status] || failure;
        throw Error();
      }
      if(!response.headers.get('content-type')?.startsWith('text/event-stream')) throw Error();
      const report=await readEvents(response.body,mode,activity);
      tick(); finishSteps(true); render(report);
      $('phase').textContent=report.evidence.some(i=>i.state==='unavailable')?'Partial results':'Investigation complete';
    } catch {
      if(!started) return notice('Unable to prepare a public preview. No investigation started.');
      finishSteps(false); $('phase').textContent='Interrupted';
      $('summary').replaceChildren(node('h2','No final assessment'));
      $('title').textContent='Investigation interrupted';
      $('actions').hidden=false;
      notice(failure+(mode==='live'?' A provider call may have completed. Do not repeat automatically.':' Check the local server.'));
      $('error').scrollIntoView({block:'center'});
    } finally {
      clearTimeout(deadline); clearInterval(timer); $('results').classList.remove('running');
      busy=false; select(mode);
    }
  };
  reset(true);
  fetch('/health',{credentials:'omit',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(5000)})
    .then(response=>response.json()).then(data=>{
      if(!data.ready) throw Error();
      for(const [id,values] of [['companies',data.companies],['roles',data.roles]]) {
        const list=node('datalist'); list.id=id;
        for (const value of values) list.append(new Option(value,value));
        document.body.append(list);
      }
      ready=true; vision=data.ocr===true; liveAvailable=data.live_available===true;
      if(!vision) $('ocrNote').textContent='Vision unavailable. Paste the text or enter details manually.';
      $('connection').textContent='Local server connected'; $('connection').className='online';
      select(mode);
    }).catch(()=>{ $('connection').textContent='Offline'; notice('Cannot reach OfferCheck. Start the local server and reload.'); });
}
if(typeof document!=='undefined') init();
