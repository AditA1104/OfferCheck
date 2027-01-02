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
  exa:['Public information','Exa','case'],
  tavily:['Independent research','Tavily','search'],
  firecrawl:['Website verification','Firecrawl','globe']
};
const labels = {
  response_checked:'Response checked',identity_research:'Independent identity research', evidence_added:'Evidence received', analysis_completed:'Rules analysis complete',discovery_started:'Discovering',
  discovery_completed:'Discovered',execution_started:'Checking',execution_completed:'Reply received',
  timeout:'Timed out',unavailable:'Unavailable',skipped:'Skipped',fallback_to_careers_search:'Fallback'
};
const checks = {region:'Published location',recruiter:'Recruiter affiliation',conditions:'Certificate requirements',
  internship_terms:'Internship terms',payment_policy:'Recruitment fee policy',sender:'Sender domain',registry:'Legal entity',employer:'Employer',
  program:'Program',materials:'Free course access',duration:'Duration',fees:'Training costs',refund:'Refund terms',conditional:'Payment for employment',
  compensation:'Compensation',eligibility:'Eligibility',issuer:'Certificate issuer',certification:'Certificate terms and recognition',
  placement:'Placement promise',partnerships:'Corporate partnership',channel:'Application channel',
  affiliation:'Institutional affiliation',vacancy:'Vacancy',vacancy_search:'Listing search',message:'Offer text',context:'External context'};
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

const attemptNodes = new Map();
function timeline() {
  attemptNodes.clear();
  $('attempts').replaceChildren();
  $('attempts').hidden=true;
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
    name = event.item.id + ' · ' + (checks[event.item.check] || event.item.check);
    appendFinding(event.item,event.mode);
  }
  if (provider !== 'local') {
    const item = $(provider);
    name = providers[provider][1];
    if(Number.isInteger(event.attempt)) {
      name='#'+event.attempt+' '+name;
      if(!attemptNodes.has(event.attempt)) {
        const card=node('details');
        card.append(node('summary'),node('p',event.phase));
        $('attempts').hidden=false;
        $('attempts').append(card);
        attemptNodes.set(event.attempt,card);
      }
      const card=attemptNodes.get(event.attempt);
      if(card) {
        card.className=stage==='response_checked'?'checked':
          ['unavailable','timeout'].includes(stage)?'interrupted':'';
        card.querySelector('summary').textContent=name+' · '+labels[stage];
        if(stage!=='discovery_started') card.append(node('small',labels[stage]+
          (event.phase?' · '+event.phase:'')+(Number.isInteger(elapsed_ms)?' · '+elapsed_ms+' ms':'')));
      }
    }
    if (stage === 'fallback_to_careers_search') item.querySelector('strong').textContent='Vacancy fallback';
    const state = stage==='response_checked' ? 'done' :
      ['skipped','timeout','unavailable'].includes(stage) ? 'warn' : 'busy';
    item.className = 'step ' + state;
    item.querySelector('.status').textContent = labels[stage];
    if (stage === 'execution_completed' && Number.isInteger(elapsed_ms))
      item.querySelector('small').textContent = name + ' · ' + elapsed_ms + ' ms';
  }
  const timing = Number.isInteger(elapsed_ms) ? ' · ' + elapsed_ms + ' ms' : '';
  $('events').append(node('li',name + ' · ' + labels[stage] + (event.phase?' · '+event.phase:'') + timing));
  $('log').hidden = false;
}
function finishSteps(ended,plan={}) {
  if(!ended) for(const card of attemptNodes.values()) {
    if(!card.className) {
      card.className='interrupted';
      card.querySelector('summary').textContent+=' · Interrupted before validation';
    }
  }
  for(const [id,reason] of Object.entries(plan)) {
    if(Object.hasOwn(providers,id)) $(id).querySelector('div').append(node('small',reason,'why'));
  }
  for (const item of $('steps').children) {
    if (item.className === 'step') {
      item.className='step skipped';
      item.querySelector('.status').textContent = ended ? 'Skipped' : 'Not run';
    }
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
function appendFinding(item,mode,parent=$('rows')) {
  const vacancy = current.title + (current.reference ? ' · #' + current.reference : '');
  const claims = {sender:current.domain || 'Not supplied',message:'Submitted message',program:current.programName || current.company || 'Program unknown',
    vacancy:vacancy || 'Role unknown',vacancy_search:vacancy};
  const row = node('details',undefined,'finding');
  const head = node('summary',undefined,'pair');
  const claim = node('div'), evidence = node('div');
  const source = providers[item.source]?.[1] || (item.source==='validated local suggestion'?'Validated suggestion':'Rules analysis');
  claim.append(node('small',(checks[item.check] || item.check)),node('strong',claims[item.check] || current.company || 'Organization unknown'));
  evidence.append(node('small',item.id + ' · ' + source),
    node('strong',states[item.state] + ' · ',Object.hasOwn(states,item.state) ? item.state : ''),
    node('span',item.detail));
  head.append(claim,evidence);
  const more = node('div',undefined,'inside');
  more.append(node('strong',item.points ? '+' + item.points + ' heuristic points' : 'No points added'),
    node('p',limits[item.check] || limits.context));
  const passage=item.context_span || item.span;
  if (Array.isArray(passage) && passage.length===2) {
    const [start,end]=passage;
    const chars=Array.from(current.message);
    if (Number.isInteger(start) && Number.isInteger(end) && start>=0 && end<=chars.length && end>start)
      more.append(node('blockquote','“'+chars.slice(start,end).join('')+'”'));
  }
  const url = citation(item.url,mode);
  if(item.publisher) more.append(node('p',attribution(item)));
  if(item.title) more.append(node('strong',item.title));
  if(item.excerpt) more.append(node('blockquote',item.excerpt));
  if (url) {
    const link = node('a','Open source · ' + url.hostname + ' ↗');
    link.href=url.href; link.rel='noopener noreferrer'; link.target='_blank';
    more.append(link);
  } else more.append(node('p',mode==='synthetic' ? 'Demo · No external citation.' : 'No direct public link available.'));
  row.append(head,more);
  parent.append(row);
  return row;
}
function sourceLabel(report) {
  if(report.hosted && report.mode==='live') return report.local_only?
    'Hosted research · No usable provider checks':'Hosted live investigation';
  if(report.hosted) return 'Hosted rules analysis · No public research';
  if(report.mode==='synthetic') return 'DEMO  /  Synthetic provider evidence';
  if(report.local_only || report.mode==='local') return 'Local-only analysis · Limited verification coverage';
  return 'Live investigation';
}
const ledgerErrors={
  ledger_locked:'Usage database busy or locked.',
  ledger_persistence:'Usage database unavailable. Check storage and permissions.',
  ledger_accounting:'Usage accounting conflict. Review the ledger before continuing.'
};
function capacityText(u) {
  if(!Number.isInteger(u?.remaining)) return '';
  let text='Execution capacity · '+u.remaining+' available';
  if(Number.isInteger(u.session_remaining)) text+=' · Session '+u.session_remaining+'/'+u.session_limit+
    ' left · Installation '+u.application_remaining+'/'+u.application_limit+' left';
  if(u.reserved) text+=' · '+u.reserved+' reserved across active or interrupted cases';
  return text;
}
function usageLines(report) {
  if(report.accounting_error) return [ledgerErrors[report.accounting_error]+' Final counts unknown. Do not repeat.'];
  const u=report.usage;
  if(!u) return [];
  const lines=[u.discoveries+' discovery attempts · '+u.attempts+' execution attempts · '+
    u.confirmed+' provider responses · Produck credit usage unconfirmed'];
  if(Number.isInteger(u.session_attempts)) lines.push('Execution attempts · '+u.session_attempts+
    ' this server session · '+u.application_attempts+' across the installation');
  if(capacityText(u)) lines.push(capacityText(u));
  if(u.attempts>u.confirmed) lines.push('Some submissions have unknown outcomes. Do not repeat them.');
  return lines;
}
function verdict(report) {
  if(report.headline) return report.headline;
  return report.risk === 'Inconclusive' ? 'Inconclusive — insufficient evidence' : report.band || report.risk;
}
function combination(report) {
  const pair=report.interaction;
  if(!pair) return [];
  return [pair.evidence.join(' + ')+' · '+pair.reason+'. Minimum '+pair.floor+
    ' heuristic points (+'+pair.added+'). Only the strongest combination applies.'];
}
function traceLine(step) {
  return (step.attempt?'#'+step.attempt+' ':'')+step.provider+' · '+step.purpose+' · '+step.status+
    (step.outcome?' · '+step.outcome:'')+(Number.isInteger(step.elapsed_ms)?' · '+step.elapsed_ms+' ms':'')+(step.phase?' · '+step.phase:'')+
    (step.returned===undefined?'':' · '+step.returned+' records · '+step.relevant+' relevant links · '+step.findings+' findings');
}
function coverage(report) {
  if(report.hosted && report.mode==='local') return 'Rules only · No external verification requested';
  const total=(report.objectives || report.unresolved).length;
  if(report.budgetBlocked) return 'Verification paused · Execution limit reached';
  return 'Verification coverage · '+(total-report.unresolved.length)+'/'+total+' objectives supported';
}
function payLines(report) {
  const {pay,workload,hourly}=report.economics || {};
  const lines=[];
  if(pay) lines.push('Advertised pay · '+pay.currency+' '+pay.amount+(pay.frequency?' per '+pay.frequency:' · frequency unclear'));
  if(workload) lines.push('Workload · '+(workload.min_hours===workload.max_hours?workload.min_hours:workload.min_hours+'–'+workload.max_hours)+' hours'+
    (workload.frequency?' per '+workload.frequency:' · frequency unclear'));
  if(hourly && pay) lines.push('Implied hourly rate · '+pay.currency+' '+(hourly[0]===hourly[1]?hourly[0]:hourly[0]+'–'+hourly[1])+' · Based on the message only');
  return lines;
}
function groups(report) {
  const facts=report.evidence.filter(i=>i.state==='supported' && !report.unresolved.includes(i.check));
  const names=items=>[...new Set(items.map(i=>checks[i.check] || i.check))].join(', ') || 'None';
  return ['Confirmed facts · '+names(facts.filter(i=>!i.authority)),
    'Organizer disclosures · '+names(facts.filter(i=>i.authority==='organizer')),
    'Independently corroborated · '+names(facts.filter(i=>i.authority==='independent')),
    'Unverified claims and gaps · '+(report.unresolved.map(k=>checks[k] || k).join(', ') || 'None'),
    'Contradictory evidence · '+names(report.evidence.filter(i=>i.state==='contradicted'))];
}
function attribution(item) {
  const kind=({organizer:'Organizer publication',independent:'Independent source'})[item.authority] || 'Research lead';
  return kind+' · '+item.publisher+(item.repeats?' · Repeats '+item.repeats+' (counted once)':'');
}
export function reportText(report, offer, timestamp) {
  const lines = ['INVESTIGATION REPORT  /  '+timestamp,
    sourceLabel(report),...usageLines(report),
    [offer.company,offer.programName || offer.title].filter(Boolean).join(' · ') || 'Subject unknown',
    'Extraction · '+offer.engine+'   /   Scoring · Fixed rules',
    report.opportunity || 'Opportunity unspecified',
    ...(report.historical ? ['Current records cannot establish historical facts.'] : []),
    '',verdict(report)+(report.risk==='Inconclusive'?'':' · '+report.heuristic_points+'/100 heuristic points'),
    report.immediate || '',...(report.inputNotes || []),
    ...(report.dimensions || []).map(d=>d.label+' · '+d.description),
    ...(report.key_findings || []).map(k=>(k.id || 'Open')+' · '+(k.text || checks[k.check] || k.check)),
    ...groups(report),...combination(report),report.warning, 'Missing evidence adds zero points. Total capped at 100.',
    report.summary || '',coverage(report),...payLines(report),...(report.trace || []).map(traceLine),
    ...Object.entries(report.diagnostics || {}).map(([key,value])=>key+' · '+value),
    report.advice,'','EVIDENCE'];
  for (const item of report.evidence) {
    lines.push('',item.id+'   '+(checks[item.check] || item.check)+' · '+states[item.state]+' · +'+item.points+
      ' · '+(providers[item.source]?.[1] || 'Rules analysis'),item.detail);
    if(item.documents) for(const label of Object.keys(item.documents)) lines.push('Requested · '+label);
    if(item.publisher) lines.push(attribution(item));
    if(item.title || item.excerpt) lines.push(item.title || '',item.excerpt || '');
    if(item.why) lines.push(item.why);
    const url=citation(item.url,report.mode);
    if(url) lines.push(url.href);
  }
  lines.push('','A registered employer or genuine listing cannot authenticate a sender.',
    'Original message, sender address and local reference omitted.');
  return lines.map(line=>line.replace(/[\u0000-\u001f\u007f-\u009f\u2028-\u202e\u2066-\u2069]/g,' ')).join('\n');
}
function render(report) {
  const box = $('summary'), points = report.heuristic_points;
  const heading = node('div',undefined,'row');
  const score = node('div',points,'score');
  score.append(node('small','/ 100'));
  heading.append(node('h2',verdict(report),points >= 40 ? 'suspicious' : report.headline && !report.headline.includes('unverified') && !points ? 'supported' : report.unresolved.length || points>=20 ? 'unverified' : ''),...(report.risk==='Inconclusive'?[]:[score]));
  const meter = node('progress');
  meter.max=100; meter.className=points>=40?'danger':points>=20?'caution':'neutral'; meter.value=points;
  meter.setAttribute('aria-label','Heuristic risk points');
  box.replaceChildren(node('div',sourceLabel(report),'kicker'),
    node('strong',[current.company,current.programName || current.title,report.opportunity].filter(Boolean).join(' · ')),
    heading,...(report.risk==='Inconclusive'?[]:[meter]),node('strong',coverage(report),'coverage'),
    node('p',report.summary || ''),...((report.inputNotes || []).map(note=>node('p',note,'unverified'))));
  if(report.immediate) box.append(node('div',report.immediate,'nextAction'+(points>=40?' urgent':'')));
  const destinations=new Map();
  function indexEvidence(item,group) {
    const row=appendFinding(item,report.mode,group);
    destinations.set(item.id,()=>{
      if(group) group.open=true;
      row.open=true;
      row.querySelector('summary').focus();
      row.scrollIntoView({block:'center'});
    });
  }
  const highlights=node('ul',undefined,'highlights');
  for(const k of report.key_findings || []) {
    const line=node('li',k.text || (checks[k.check] || k.check)+' unresolved',k.state);
    if(k.id && report.evidence.some(item=>item.id===k.id)) {
      const jump=node('button','Evidence '+k.id,'jump');
      jump.type='button';
      jump.onclick=()=>destinations.get(k.id)?.();
      line.append(jump);
    }
    highlights.append(line);
  }
  const grid=node('div',undefined,'dimensions');
  for(const d of report.dimensions || []) {
    const tile=node('div');
    tile.append(node('small',d.label),node('strong',d.description,d.state));
    grid.append(tile);
  }
  box.append(highlights,grid,node('p',report.warning));
  box.classList.add('assessed');
  const timestamp=new Date().toISOString();
  const text=reportText(report,current,timestamp);
  const printout=$('printText');
  printout.replaceChildren();
  for(const line of text.split('\n')) {
    const heading=['EVIDENCE','INVESTIGATION REPORT'].some(prefix=>line.startsWith(prefix));
    const item=node(heading?'h2':'p',line);
    if(/^E\d+   /.test(line)) item.className='evidenceHeading';
    printout.append(item);
  }
  const actions=node('div',undefined,'exports');
  const print=node('button','Print / Save PDF'), download=node('button','Download text');
  print.onclick=()=>window.print();
  download.onclick=()=>{
    const link=node('a');
    link.href=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));
    link.download='OfferCheck-report.txt';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  };
  actions.append(print,download);
  const reasons = report.evidence.filter(item=>item.points).sort((a,b)=>b.points-a.points);
  if(reasons.length) box.append(node('h3','All detected concerns'));
  const breakdown=node('details');
  breakdown.append(node('summary','Individual weights and supporting excerpts'));
  for (const item of reasons) {
    const reason = node('div',undefined,'row reason');
    reason.append(node('span',item.id + ' · ' + item.detail),node('strong','+' + item.points,'suspicious'));
    box.append(reason);
    if(item.documents) for(const label of Object.keys(item.documents))
      box.append(node('div','• '+label+' requested · '+item.id,'suspicious'));
    if(item.why) breakdown.append(node('p',item.id+' · '+item.why));
    if(item.basis) breakdown.append(node('p',item.basis));
    for(const span of [item.context_span || item.span,item.related_span].filter(Boolean)) {
      const quote=Array.from(current.message || '').slice(...span).join('');
      if(quote) breakdown.append(node('blockquote','“'+quote+'”'));
    }
  }
  if(reasons.length) box.append(breakdown);
  for(const explanation of combination(report)) {
    box.append(node('h3','Combined risk'),node('p',explanation));
  }
  for(const item of report.evidence.filter(i=>i.state==='contradicted' && !i.points)) {
    box.append(node('p',item.id+' · '+item.detail,'contradicted'));
  }
  if(!reasons.length && !report.headline) {
    const context=report.evidence.filter(i=>i.check==='message' && i.state==='unverified');
    box.append(node('p',context.find(i=>i.detail.startsWith('Work and fees'))?.detail ||
      context[0]?.detail || 'No scored indicators detected. Missing evidence adds no points.'));
  }
  const detail=node('details');
  detail.append(node('summary','Claim coverage and further checks'),...groups(report).map(line=>node('p',line)),
    node('p',report.advice));
  box.append(...payLines(report).map(line=>node('p',line)),detail);
  const technical=node('details');
  technical.append(node('summary','Execution and scoring details'),...usageLines(report).map(line=>node('p',line)),
    node('p','Few 0–19 · Caution 20–39 · High 40–69 · Very high 70–89 · Critical 90–100 · Capped at 100'));
  for(const step of report.trace || []) technical.append(node('p',traceLine(step)));
  box.append(technical);
  if (current.employment && report.opportunity!=='Standalone educational course') box.append(node('p','Employment type: '+current.employment+(report.hosted?' · Submitted detail.':' · Local only.')));
  if (current.historical) box.append(node('p','Check the offer against records from its original date. Current job searches were skipped.'));
  else if (!report.program && report.unresolved.includes('vacancy')) box.append(node('p','Compare the reference and job title with the official careers site.'));
  if (current.location) box.append(node('p','Claimed location: ' + current.location + ' · Local only, not verified.'));
  box.append(node('p','Extraction · '+current.engine+' · Fixed scoring rules'),
    actions,node('p','Exports include employer, role, normalized pay and evidence. Review before sharing.'));
  resetRows(report.mode);
  const buckets=new Map();
  for(const item of report.evidence) {
    const key=item.check==='message' && item.points ? item.id : item.check;
    if(!buckets.has(key)) buckets.set(key,[]);
    buckets.get(key).push(item);
  }
  for(const items of buckets.values()) {
    if(items.length===1 || report.evidence.length<7) {
      for(const item of items) indexEvidence(item);
      continue;
    }
    const group=node('details',undefined,'evidenceGroup');
    group.append(node('summary',(checks[items[0].check] || items[0].check)+' · '+items.length+' findings'));
    for(const item of items) indexEvidence(item,group);
    $('rows').append(group);
  }
  $('title').textContent='Investigation report';
  $('actions').hidden=false;
  $('title').focus();
}
function resetRows(mode) {
  const header = node('div',undefined,'pair');
  header.append(node('span','Offer claim'),node('span',mode==='synthetic' ? 'Demo evidence' : 'Investigation evidence'));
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
  return fetch(path,{method:'POST',redirect:'error',cache:'no-store',credentials:document.documentElement?.dataset?.hosted==='true' &&
      (path==='/access' || path==='/investigate' && data.mode==='live')?'same-origin':'omit',signal,
    headers:{'Content-Type':type,'X-OfferCheck':'1'},body:type==='application/json'?JSON.stringify(data):data});
}
function notice(text='') {
  $('error').textContent=text;
  $('error').hidden=!text;
}
function showOrigins(result,text) {
  const list=$('origins'), chars=Array.from(text);
  list.replaceChildren();
  const extracted={company:'Organization',domain:'Sender domain',reference:'Job reference',title:'Role',
    employment:'Employment type',location:'Location'};
  for(const [key,source] of Object.entries(result.field_sources || {})) {
    if(!extracted[key]) continue;
    const value=source.span?chars.slice(...source.span).join(''):result.fields[key];
    const method=source.method==='labelled'?'Explicit label':source.method==='suggestion'?'Local suggestion · review':'Inferred · review';
    list.append(node('p',extracted[key]+' · '+method),node('strong',value));
  }
  const roles={program:'Program',organizer:'Organizer',employer:'Employer',sender:'Sender display',
    recruiter:'Recruiter',platform:'Platform',course_code:'Course code',certificate:'Credential',
    deadline:'Deadline',issuer:'Issuer claim',affiliation:'Affiliation claim',partnerships:'Partnership claim'};
  for(const [key,spans] of Object.entries(result.entities || {})) {
    if(!roles[key]) continue;
    for(const span of spans) list.append(node('p',roles[key]+' · Message excerpt'),node('strong',chars.slice(...span).join('').trim()));
  }
  $('fieldOrigins').hidden=!list.children.length;
}
function init() {
  fingerprint();
  const hosted=document.documentElement?.dataset?.hosted==='true';
  document.querySelectorAll('[data-icon]').forEach(el=>icon(el,el.dataset.icon));
  let mode='local', tab='paste', ready=false, liveAvailable=false, vision=false;
  let historical=false, busy=false, pending=false, generation=0, debounce, parsed='', spans=[];
  let year=null, programTerms=null, partnerOption=null, availability="configuration";
  let pdf=false, samples={}, engine='Local rules only', fileNote='';
  const corrected=new Set();
  let checking=false, retryTimer, pilot=false, access='', invitations=false;
  function connectionLabel() {
    return hosted ? liveAvailable?'Hosted · Live available':'Hosted rules' : 'Local server connected';
  }
  function applyAccess(data) {
    const u=data.usage;
    if(!Number.isInteger(u?.remaining) || !['trial','invitation'].includes(u.access) ||
       !Number.isInteger(data.execution_limit)) throw Error();
    access=u.access;
    invitations=data.invitations===true;
    caseLimit=data.execution_limit;
    availability=u.availability;
    liveAvailable=u.remaining>0 && availability==='ready';
    showCapacity(u);
  }
  async function checkAccess(code='') {
    const response=await post('/access',code?{code}:{},'application/json',AbortSignal.timeout(7000));
    if(!response.ok) throw new Error('access',{cause:response.status});
    const data=await response.json();
    if(data.verify_cookie) {
      const probe=await post('/access',{verify:data.usage.access},'application/json',AbortSignal.timeout(5000));
      if(probe.status!==204) throw new Error('access',{cause:'cookie'});
    }
    applyAccess(data);
  }
  $('rulesOnly').onchange=()=>select();
  $('inviteCode').onkeydown=event=>{
    if(event.key==='Enter') {
      event.preventDefault();
      $('redeem').onclick();
    }
  };
  $('redeem').onclick=async()=>{
    const code=$('inviteCode').value.trim();
    $('inviteCode').value='';
    if(!code || busy || pending || checking || !pilot) return;
    busy=true; controls();
    $('inviteStatus').textContent='Checking invitation…';
    try {
      await checkAccess(code);
      $('inviteStatus').textContent='Invitation accepted.';
      $('rulesOnly').checked=false;
    } catch(error) {
      $('inviteStatus').textContent=error.cause==='cookie'?'First-party cookies are required for research.':error.cause===403?'Invitation not recognized.':'Could not verify access. Refresh status.';
    } finally {busy=false; select();}
  };
  function controls() {
    const examples=ready && Object.keys(samples).length>0;
    $('rulesOnly').disabled=busy || checking;
    $('redeem').disabled=$('reconnect').disabled=checking || busy || pending;
    $('reconnect').textContent=checking?'Connecting…':ready?'Refresh status':'Reconnect';
    $('editor').setAttribute('aria-busy',String(pending));
    $('extractDetails').hidden=!hosted;
    $('extractDetails').disabled=!ready || busy || pending || !$('message').value.trim() ||
      parsed===$('message').value;
    $('extractDetails').textContent=pending?'Extracting…':'Extract details';
    $('home').disabled=busy;
    $('tryDemo').setAttribute('aria-disabled',String(!examples || busy));
    $('start').disabled=!ready || busy || pending || (mode==='live' && !liveAvailable);
    for (const id of ['fields','message','scenario','sample','clear','paste','manual','image','file'])
      $(id).disabled=busy;
    $('scenario').disabled=$('sample').disabled=!examples || busy;
    $('browse').disabled=!ready || !(vision || pdf) || busy;
    $('cta').textContent=busy ? 'Processing…' : pending ? 'Reading message…' : !ready ? checking?'Connecting…':'Reconnect to analyze' :
      mode==='live' ? 'Review public terms' : hosted ? 'Analyze text' : 'Analyze locally';
  }
  let caseLimit=10, capacity='';
  function showCapacity(usage) {
    const text=capacityText(usage); capacity=text;
    $('capacity').hidden=!text;
    $('capacity').textContent=text;
    $('limit').textContent=String(Math.min(caseLimit,usage?.remaining ?? caseLimit));
  }
  function select() {
    mode=liveAvailable && !(hosted && $('rulesOnly').checked)?'live':'local';
    $('rulesChoice').hidden=!hosted || !ready || !liveAvailable;
    $('invitation').hidden=!ready || !pilot || !invitations || access==='invitation' || availability==='spent';
    if(ready) $('connection').textContent=connectionLabel();
    if(!ready) {
      $('modeNote').textContent=checking?'Checking available services…':'Connect to the server to analyze text.';
      controls();
      return;
    }
    if(hosted) {
      const reason=({...ledgerErrors,rate:'Rate limit reached. Refresh status in a minute.',
        refresh:'Refresh status before any new research.', paused:'Research paused.',budget:'Research allowance used.',reserved:'Capacity reserved.',
        cookie:'First-party cookie unavailable. Trial access could not be confirmed.',
        access_denied:'The site blocked the access check. Verify the service address.',
        database_checked:'Database checked at startup. Research is switched off.',
        expired:'The research window has ended.',
        ledger_persistence:'Usage database unavailable. You can still analyze redacted text.',
        invite_required:'An invitation is required for research.',
        spent:'The single investigation has been used. Do not resubmit.',
        billing:'Free-only billing has not been confirmed.',setup:'Research configuration unavailable.',
        configuration:'Live research disabled.'})[availability] || 'Research unavailable.';
      $('modeNote').textContent=mode==='live'?
        (access==='invitation'?'Invitation access':'One trial per browser')+' · Review public terms before research. Examples use the same allowance.':
        'Hosted rules only · '+(liveAvailable?'Trial saved.':reason)+' No provider calls.';
      controls();
      return;
    }
    $('modeNote').textContent=liveAvailable ?
      'Live research · Approve public terms first. Fictional examples use real searches too.' :
      'Local-only analysis · '+({...ledgerErrors,ledger:'Usage tracking unavailable.',reserved:'Capacity currently held by investigations.',budget:'No execution capacity available.',
        configuration:'Live access is not configured.'}[availability] || 'Public verification unavailable.')+' No provider calls.';
    controls();
  }
  function switchTab(next) {
    tab=next;
    for(const name of ['paste','manual','image']) $(name).setAttribute('aria-pressed',String(name===tab));
    $('editor').hidden=tab!=='paste';
    $('upload').hidden=tab!=='image';
    $('manualNote').hidden=tab!=='manual';
    $('annotation').hidden=tab==='manual' || !spans.length;
    $('analysisNote').hidden=tab==='manual';
    if (tab==='manual') $('company').focus();
    if (tab==='paste') $('message').focus();
  }
  function count() {
    $('length').textContent=$('message').value.length.toLocaleString('en-US')+' / 8,000';
  }
  function reset(clear) {
    if(clear) {
      generation++; clearTimeout(debounce); pending=false; corrected.clear();
      partnerOption=null; $('partnerValue').textContent=''; $('sharePartner').checked=false;
      $('shareYear').checked=false; $('yearValue').textContent='';
      $('fieldOrigins').hidden=true; $('origins').replaceChildren();
      $('details').reset(); $('preview').replaceChildren(); spans=[]; programTerms=null; parsed=''; historical=false; year=null; $('analysisNote').textContent='';
      $('annotation').hidden=true; $('parseStatus').textContent='Awaiting input';
      $('reviewNote').textContent=hosted?'Select Extract details after redacting, or enter public details manually.':
        'Details fill in as you paste. Check and correct them here.';
      switchTab('paste');
    }
    current=null;
    for(const id of ['printText','rows','summary','marked','terms','suggestions']) $(id).replaceChildren();
    for(const id of ['results','summary','comparison','actions','original']) $(id).hidden=true;
    $('stop').hidden=true;
    $('entry').hidden=false;
    $('title').textContent='Investigate an offer';
    $('subtitle').textContent='Check a job offer, internship, fellowship, contributor program or course before responding.';
    $('eyebrow').textContent='Recruitment forensics';
    count(); timeline(); notice(); select();
  }
  function invalidate(replaced=false) {
    generation++; clearTimeout(debounce);
    parsed=null; spans=[]; programTerms=partnerOption=year=null; historical=false;
    if(replaced) {
      corrected.clear();
      $('archive').checked=false;
    }
    for(const id of Object.values(fieldIds)) if(!corrected.has(id)) $(id).value='';
    $('shareYear').checked=$('sharePartner').checked=false;
    $('annotation').hidden=$('fieldOrigins').hidden=true;
    $('origins').replaceChildren(); $('preview').replaceChildren();
    $('analysisNote').textContent='';
    $('reviewNote').textContent='Review the details before continuing.';
    notice();
  }
  async function extract() {
    const text=$('message').value;
    invalidate();
    const ticket=generation;
    count();
    pending=true; controls(); $('parseStatus').textContent=hosted?'Extracting details…':'Reading locally…';
    try {
      const reply=await post('/extract',{message:text});
      if(ticket!==generation) return;
      if(!reply.ok) throw new Error('HTTP',{cause:reply.status});
      const result=await reply.json();
      if(ticket!==generation) return;
      if(!result?.fields || !Array.isArray(result.spans) || !Array.isArray(result.ambiguous)) throw Error();
      for(const [key,id] of Object.entries(fieldIds)) {
        if(!corrected.has(id)) $(id).value=result.fields[key] || '';
      }
      showOrigins(result,text);
      parsed=text; spans=result.spans; programTerms=result.opportunity?.terms || null;
      partnerOption=result.opportunity?.partner_option || null;
      historical=Boolean(result.historical); year=result.archive_year || null;
      engine=hosted?'Hosted rules':result.engine==='on-device'?'Apple on-device AI suggestions + rules':'Local rules only · AI unavailable or skipped';
      $('analysisNote').textContent=text ? engine + (result.opportunity ? ' · '+result.opportunity.kind : '') +
        (result.suggested?.length ? ' · Confirm suggested '+result.suggested.join(', ') : '')+
        (historical ? ' · Old or uncertain date. Current vacancy checks will be skipped.' : '') : '';
      if(programTerms?.program) $('analysisNote').textContent+=' · Research subject · '+programTerms.program;
      annotate($('preview'),text,spans);
      $('annotation').hidden=tab==='manual'||!spans.length;
      const n=Object.keys(result.fields).length;
      $('parseStatus').textContent=text ? n+' details · '+spans.length+' flagged phrases' : 'Awaiting input';
      $('reviewNote').textContent=result.ambiguous.length ?
        'Multiple values for '+result.ambiguous.join(', ')+'. Confirm manually.' :
        'Check these details before continuing. Your corrections take priority.';
    } catch(error) {
      if(ticket===generation) {
        invalidate();
        pending=false;
        $('parseStatus').textContent='Extraction failed';
        if([400,413,422].includes(error.cause)) notice('Check the message length or use manual entry.');
        else disconnected(problem(error,error.cause)+' Reconnect, then review the text or use manual entry.');
        select();
      }
    } finally {
      if(ticket===generation) { pending=false; controls(); }
    }
  }
  for(const id of Object.values(fieldIds)) $(id).oninput=()=>corrected.add(id);
  $('extractDetails').onclick=()=>{
    if(hosted && !$('extractDetails').disabled) return extract();
  };
  $('message').oninput=event=>{
    const empty=!$('message').value.trim();
    invalidate(empty || event?.inputType==='insertFromPaste');
    count(); pending=!hosted && !empty && ready; controls();
    if(hosted && !empty) {
      $('parseStatus').textContent='Draft in this tab · Remove private details before sending';
      return;
    }
    if(!pending) {
      $('parseStatus').textContent=empty?'Awaiting input':'Connect to extract details';
      return;
    }
    $('parseStatus').textContent=hosted?'Extracting details…':'Reading locally…';
    debounce=setTimeout(extract,350);
  };
  function replaceOK() {
    return !['message',...Object.values(fieldIds)].some(id=>$(id).value.trim()) ||
      window.confirm('Replace the current message and details?');
  }
  $('sample').onclick=async()=>{
    if(!ready || busy || !replaceOK()) return;
    const choice=$('scenario').value;
    const sample=Object.hasOwn(samples,choice)?samples[choice]:Object.values(samples)[0];
    if(!sample) return notice('Examples unavailable. Refresh status or paste text.');
    reset(true);
    $('scenario').value=choice || Object.keys(samples)[0];
    $('message').value=sample;
    await extract();
  };
  for (const name of ['paste','image','manual']) $(name).onclick=()=>switchTab(name);
  function workspace(show) {
    $('landing').hidden=$('navigation').hidden=show;
    $('workspace').hidden=!show;
    if(show) $('title').focus();
    else $('home').focus();
    window.scrollTo(0,0);
  }
  $('home').onclick=()=>{if(!busy) workspace(false);};
  $('investigate').onclick=event=>{
    event.preventDefault();
    workspace(true);
    if(!$('results').hidden && replaceOK()) reset(true);
  };
  $('tryDemo').onclick=async event=>{
    event.preventDefault();
    if(busy) return;
    if(!ready || !Object.keys(samples).length) {
      $('reconnect').focus();
      return;
    }
    workspace(true);
    await $('sample').onclick();
  };
  $('edit').onclick=()=>{reset(false); $('company').focus();};
  $('reset').onclick=$('clear').onclick=()=>reset(true);
  $('help').onclick=()=>$('guide').showModal();
  $('close').onclick=()=>$('guide').close();
  $('theme').onclick=()=>{
    const dark=document.documentElement.classList.toggle('dark');
    $('theme').setAttribute('aria-pressed',String(dark));
  };
  async function readFile(file) {
    if($('workspace').hidden || busy || !$('results').hidden) return;
    const isPDF=file?.type==='application/pdf';
    if(isPDF ? !pdf : !vision) return notice('Local reader unavailable for this format. Paste text or use manual entry.');
    if(!file || !['image/png','image/jpeg','application/pdf'].includes(file.type) || file.size>5*1024*1024)
      return notice('Select one PNG, JPEG or PDF up to 5 MiB.');
    if(!replaceOK()) return;
    busy=true; controls(); notice(); switchTab('image');
    $('ocrNote').textContent=isPDF?'Reading PDF text locally…':'Reading screenshot with local Vision…';
    try {
      const response=await post(isPDF?'/pdf':'/ocr',file,file.type);
      if(response.status===503) return notice('Local reader is unavailable. Paste the text or enter the details manually.');
      if(!response.ok) throw Error();
      const data=await response.json();

      reset(true);
      $('message').value=data.message;
      await extract();
    } catch {
      notice(isPDF?'Use an unencrypted text PDF with up to 12 pages and 8,000 characters.':'Vision could not read this image. Try a clear, upright crop under 16 megapixels or paste the text.');
    } finally {
      busy=false; controls();
      $('ocrNote').textContent=fileNote;
    }
  }
  $('browse').onclick=()=>$('file').click();
  $('file').onchange=()=>{
    const file=$('file').files[0]; $('file').value='';
    if(file) return readFile(file);
  };
  document.ondragover=event=>{
    event.preventDefault();
    if(!busy && !$('workspace').hidden) $('drop').classList.add('drag');
  };
  document.ondragleave=()=>$('drop').classList.remove('drag');
  document.ondrop=event=>{
    event.preventDefault(); document.ondragleave();
    if(event.dataTransfer.files.length===1) return readFile(event.dataTransfer.files[0]);
    notice('Drop a single PNG, JPEG or PDF. Paste text directly into the editor.');
  };
  document.onpaste=event=>{
    const files=event.clipboardData?.files;
    if(!files?.length) return;
    event.preventDefault();
    if(files.length===1) return readFile(files[0]);
    notice('Paste a single screenshot.');
  };
  function confirmPublic(terms,archiveYear,partner) {
    $('partnerOption').hidden=!partner;
    $('sharePartner').checked=false;
    $('partnerValue').textContent=partner || '';
    $('yearOption').hidden=!archiveYear;
    $('shareYear').checked=false;
    $('yearValue').textContent=archiveYear || '';
    $('terms').replaceChildren();
    for(const [field,label] of [['company','Organization'],['legal','Registry name'],['title','Job title'],['program','Program'],['region','Public program location'],['sites','Reviewed site candidates'],['research','Exa terms'],['reviews','Tavily terms'],['partner','Claimed partner'],['partners','Additional partner searches'],['publication','Publication domain'],['alternative','Alternative if corroborated'],['followups','Possible follow-up terms']]) {
      if(terms[field]) $('terms').append(node('dt',label),node('dd',terms[field]));
    }
    return new Promise(resolve=>{
      const dialog=$('consent');
      dialog.onclose=()=>{ $('terms').replaceChildren(); resolve(dialog.returnValue); };
      $('cancel').onclick=()=>dialog.close('cancel');
      $('localOnly').onclick=()=>dialog.close('local');
      $('approve').onclick=()=>dialog.close('approve');
      dialog.returnValue='cancel';
      dialog.showModal();
      $('cancel').focus();
    });
  }
  function begin(offer) {
    $('summary').classList.remove('assessed');
    current=offer; timeline(); resetRows(mode);
    $('entry').hidden=true;
    $('results').hidden=$('comparison').hidden=$('summary').hidden=false;
    $('summary').replaceChildren(node('h2','Evaluating evidence…'),node('p','Risk points appear when the assessment is complete.'));
    $('eyebrow').textContent=mode==='live'?'Live investigation':hosted?'Hosted rules':'Local-only analysis';
    $('title').textContent='Investigation in progress';
    $('subtitle').textContent=[offer.company,offer.title].filter(Boolean).join(' · ');
    $('title').focus();
    $('phase').textContent='Investigating…';
    $('phaseNote').textContent=hosted && mode==='local'?'Checking the submitted text…':(mode==='live'?'Live provider activity':'Local checks only')+' · Completed calls can leave claims unresolved.';
    $('original').hidden=!offer.message;
    $('originNote').textContent='Highlighted phrases are rules-based indicators. Links are plain text.';
    annotate($('marked'),offer.message,spans);
    $('suggestions').replaceChildren();
    for (const s of spans.filter(s=>s.advisory)) {
      const quote=Array.from(offer.message).slice(s.start,s.end).join('');
      if(quote) $('suggestions').append(node('p','Apple on-device suggestion · '+s.label+
        ' · Checked against local rules'),node('blockquote','“'+quote+'”'));
    }
    $('results').classList.add('running');
  }
  $('details').onsubmit=async event=>{
    event.preventDefault();
    if(busy || !ready || !$('results').hidden || mode==='live' && !liveAvailable) return;
    const message=tab==='manual' || !$('message').value.trim()?'':$('message').value;
    if(pending) return;
    if(message && parsed!==message) {
      await extract();
      if(!ready || parsed!==message || busy || pending || tab==='manual' || $('workspace').hidden) return;
    }
    const domain=senderDomain($('sender').value) ?? '';
    const offer={company:$('company').value.trim(),title:$('role').value.trim(),
      historical:Boolean($("archive").checked || (message && historical)),domain,reference:$('ref').value.trim(),message,mode};
    if(message) offer.suggestions=spans.filter(s=>s.advisory && s.kind).map(s=>({
      kind:s.kind,quote:Array.from(message).slice(s.start,s.end).join('')
    }));
    const noSubject=!offer.company && !(message && programTerms?.program) && (!offer.title || offer.historical);
    if(noSubject) offer.mode=mode='local';
    if(!offer.company && !message.trim()) return notice('Enter an employer or paste a recruitment message.');
    busy=true; controls(); notice();
    let timer, deadline, started=false, cancelled=false, rejected=false, previewUnavailable=false;
    let failure='Investigation interrupted. No complete report received.';
    try {
      if(mode==='live') {
        const program=message && programTerms;
        let terms;
        if(hosted) {
          const response=await post('/preview',{company:offer.company,title:offer.title,message,historical:offer.historical});
          if(response.status===422) {previewUnavailable=true; offer.mode=mode='local';}
          else if(response.ok) terms=await response.json();
          else throw Error();
        } else if(!offer.company && program?.program) {
          terms={company:'',legal:'',title:'',...program};
        } else {
          const title=offer.historical || program ? '' : offer.title;
          let response=await post('/preview',{company:offer.company,title});
          if(response.status===422 && offer.company && title) {
            response=await post('/preview',{company:'',title});
          }
          if(!response.ok) {
            if(response.status!==422) throw Error();
            // Reuse only the public subject independently reconstructed by the backend.
            if(program?.program) terms={company:'',legal:'',title:'',...program};
            else offer.mode=mode='local';
          } else {
            terms=await response.json();
            if(program) Object.assign(terms,program);
          }
        }
        if(terms) {
        const archiveYear=message && offer.historical ? year : null;
        const choice=await confirmPublic(terms,archiveYear,program && partnerOption);
        if(choice==='local') offer.mode=mode='local';
        else if(choice==='approve') {
          if(archiveYear && $('shareYear').checked) terms.year=archiveYear;
          if(program && partnerOption && $('sharePartner').checked) terms.partner=partnerOption;
          offer.confirmed=terms;
          if(hosted) offer.approved_limit=Number($('limit').textContent);
          offer.request_id=crypto.randomUUID().replaceAll('-','');
        } else return;
        }
      }
      started=true;
      begin({...offer,programName:message && programTerms?.program,engine:message?engine:'Manual entry',employment:$('employment').value.trim(),location:$('location').value.trim()});
      const start=performance.now();
      function tick() {
        const seconds=Math.floor((performance.now()-start)/1000);
        $('timer').textContent=[Math.floor(seconds/60),seconds%60].map(n=>String(n).padStart(2,'0')).join(':');
      }
      tick(); timer=setInterval(tick,1000);
      const controller=new AbortController();
      $('stop').hidden=false;
      $('stop').onclick=()=>{ cancelled=true; controller.abort(); };
      deadline=setTimeout(()=>controller.abort(),55000);
      const response=await post('/investigate',offer,'application/json',controller.signal);
      if(!response.ok) {
        if(response.status>=500 && response.status!==503) disconnected(problem(null,response.status));
        rejected=[403,409,413,422,429].includes(response.status);
        failure=({403:'Live research unavailable or execution budget exhausted.',409:'Duplicate or unresolved submission blocked. Do not repeat it.',503:'Usage tracking unavailable.',413:'Offer text is too large.',422:'Check the public terms, domain and reference.',
          429:'Investigation or rate limit reached.'})[response.status] || failure;
        if(response.status===503 && response.json) {
          const detail=await response.json();
          if(Object.hasOwn(ledgerErrors,detail.reason)) { failure=ledgerErrors[detail.reason]; rejected=true; }
        }
        if(hosted && mode==='live' && [403,429,503].includes(response.status)) {
          liveAvailable=false;
          availability=({403:'paused',429:'rate',503:'ledger_persistence'})[response.status];
          showCapacity(null);
          if(response.status===403) failure='Trial or invitation unavailable. Check cookies and refresh status.';
        } else if(response.status===403) {
          failure=problem(null,403)+' Check service availability before continuing.';
          disconnected(failure);
        }
        throw Error();
      }
      if(!response.headers.get('content-type')?.startsWith('text/event-stream')) throw Error();
      const report=await readEvents(response.body,mode,activity);
      if(Boolean(report.hosted)!==hosted) throw Error();
      if(!hosted && report.mode==='local' && availability==='budget'){
        if(!report.heuristic_points) report.headline='Local assessment · Research budget exhausted';
        report.inputNotes=[...(report.inputNotes || []),'External checks did not run. The execution budget is exhausted. '+capacity];
        report.budgetBlocked=true;
      }
      if(report.usage) showCapacity(report.usage);
      if(report.accounting_error) {
        liveAvailable=false; availability=report.accounting_error; showCapacity(null);
      }
      if(report.usage?.remaining===0) {liveAvailable=false; availability=report.usage.availability || (report.usage.reserved?'reserved':'budget');}
      if($('sender').value.trim() && !domain) report.inputNotes=[...(report.inputNotes || []),'Sender domain omitted because its format was invalid.'];
      if(previewUnavailable) report.inputNotes=[...(report.inputNotes || []),'No public search ran. Check the organization, program or role and remove personal details.'];
      if(noSubject && liveAvailable) report.inputNotes=[...(report.inputNotes || []),'No public subject was available. Add a public organization or program to research it.'];
      $('eyebrow').textContent=sourceLabel(report);
      if(report.budgetBlocked) $('phaseNote').textContent='Execution limit reached · Local checks only';
      else if(hosted && report.mode==='local') $('phaseNote').textContent='Rules only · No provider calls';
      else if(report.local_only) $('phaseNote').textContent='Limited coverage · No usable public checks.';
      if(report.accounting_error) $('phaseNote').textContent=usageLines(report)[0];
      else if(report.usage) $('phaseNote').textContent=capacityText(report.usage)+' · Credits unconfirmed';
      tick(); finishSteps(true,report.providers);
      for(const step of report.trace || []) {
        const card=attemptNodes.get(step.attempt);
        if(card && step.status==='valid response') {
          card.append(node('p',(step.returned ?? 0)+' returned · '+(step.relevant ?? 0)+' relevant · '+(step.findings ?? 0)+' findings'));
          card.className=step.outcome==='evidence'?'checked':step.outcome==='contradiction'?'contradicted':'unverified';
        }
        if(card && Object.hasOwn(providers,step.provider)) card.querySelector('summary').textContent='#'+step.attempt+' '+providers[step.provider][1]+
          ' · '+(step.outcome || [step.phase,step.status].filter(Boolean).join(' · ')).replaceAll('_',' ');
      }
      for(const [id,state] of Object.entries(report.diagnostics || {})) {
        if(!Object.hasOwn(providers,id)) continue;
        const step=$(id);
        step.querySelector('div').append(node('small',state.replaceAll('_',' '),'why'));
        const attempts=(report.trace || []).filter(call=>call.provider===id);
        const valid=attempts.filter(call=>call.status==='valid response').length;
        if(valid && valid<attempts.length) {
          step.className='step warn';
          step.querySelector('.status').textContent=valid+'/'+attempts.length+' valid';
        } else if(state.includes('contradiction')) {
          step.className='step conflict';
          step.querySelector('.status').textContent='Conflict';
        } else if(state.includes('inconclusive') && !state.includes('evidence')) {
          step.className='step warn';
          step.querySelector('.status').textContent='Inconclusive';
        } else if(state.startsWith('skipped')) step.className='step skipped';
      }
      render(report);
      $('phase').textContent=hosted && report.mode==='local'?'Text analysis complete':report.mode==='local'?'Local analysis complete':
        report.evidence.some(i=>i.state==='unavailable')?'Partial results':'Investigation complete';
    } catch(error) {
      if(!cancelled && (error instanceof TypeError || error.name==='TimeoutError' || error.name==='AbortError'))
        disconnected(problem(error));
      if(!started) {
        if(hosted && ready) $('rulesOnly').checked=true;
        return notice('Unable to prepare a public preview. No investigation started. You can use rules only.');
      }
      if(hosted && mode==='live' && liveAvailable) {
        liveAvailable=false; availability='refresh'; showCapacity(null);
      }
      finishSteps(false); $('phase').textContent='Interrupted';
      $('summary').replaceChildren(node('h2','No final assessment'));
      $('title').textContent='Investigation interrupted';
      $('actions').hidden=false;
      notice((cancelled?'Investigation cancelled.':failure)+
        (mode==='live' && !rejected?' A provider call may have completed. Do not repeat.':''));
      if(mode==='live' && ready) {
        const local=node('button',hosted?'Use rules only':'Analyze locally');
        local.onclick=()=>{reset(false); mode='local'; $('details').requestSubmit();};
        $('summary').append(local);
      }
      $('error').scrollIntoView({block:'center'});
    } finally {
      $('stop').hidden=true; $('stop').onclick=null;
      clearTimeout(deadline); clearInterval(timer); $('results').classList.remove('running');
      busy=false; select();
    }
  };
  reset(true);
  $('workspace').hidden=true;
  function problem(error,status) {
    if(status===403 || status===401) return 'Access denied. Check the site address and request permissions.';
    if(status===429) return 'Too many requests. Wait before reconnecting.';
    if(status>=500) return 'Server unavailable (HTTP '+status+'). It may be starting up.';
    if(status) return 'Service returned HTTP '+status+'. Check the app address.';
    if(error?.name==='TimeoutError' || error?.name==='AbortError') return 'Request timed out. The server may still be starting.';
    if(globalThis.navigator?.onLine===false) return 'Device appears offline. Check your network.';
    if(error instanceof TypeError) return hosted?
      'Server unreachable or request blocked. Check network and site-specific browser restrictions.':
      'Cannot reach the local server. Check that it is running and requests are allowed.';
    return 'Unexpected service response. Check the app address and version.';
  }
  function disconnected(reason) {
    ready=liveAvailable=vision=pdf=false;
    $('connection').textContent='Disconnected'; $('connection').className='failed';
    $('diagnostic').textContent=reason;
    showCapacity(null);
  }
  async function connect(attempt=0) {
    if(checking || busy || pending) return;
    clearTimeout(retryTimer);
    checking=true; ready=liveAvailable=vision=pdf=false;
    $('connection').textContent='Connecting'; $('connection').className='';
    $('diagnostic').textContent='Checking service · '+(attempt+1)+' of 3';
    select();
    let status, warming=false;
    try {
      const response=await fetch('/health',{credentials:'omit',redirect:'error',cache:'no-store',
        signal:AbortSignal.timeout(hosted?30000:5000)});
      warming=hosted && response.headers?.get('content-type')?.startsWith('text/html') &&
        (response.ok || response.status===503);
      if(!response.ok || warming) { status=response.status; throw Error(); }
      const data=await response.json();
      if(data?.ready!==true || data.hosted!==hosted || typeof data.live_available!=='boolean' ||
         (hosted && data.live_available)) throw Error();
      for(const [id,values] of [['companies',data.companies],['roles',data.roles]]) {
        const list=$(id) || node('datalist');
        if(!$(id)) {list.id=id; document.body.append(list);}
        list.replaceChildren();
        if(Array.isArray(values)) for(const value of values)
          if(typeof value==='string') list.append(new Option(value,value));
      }
      availability=data.availability || 'configuration';
      vision=!hosted && data.ocr===true; liveAvailable=data.live_available===true;
      caseLimit=data.execution_limit || 10; showCapacity(data.usage);
      const choice=$('scenario').value;
      samples=Object.fromEntries(Object.entries(data.samples || {}).filter(([name,value])=>
        name && typeof value==='string' && value.trim() && value.length<=8000));
      $('scenario').replaceChildren();
      for(const key of Object.keys(samples)) $('scenario').append(new Option(key,key));
      if(Object.hasOwn(samples,choice)) $('scenario').value=choice;
      pdf=!hosted && data.pdf===true;
      fileNote=[vision?'PNG / JPEG':'',pdf?'Text PDF · 12 pages':''].filter(Boolean).join(' · ');
      fileNote=fileNote?'Local macOS · '+fileNote+' · 5 MiB max':'Readers unavailable. Paste text or enter details manually.';
      $('ocrNote').textContent=fileNote;
      pilot=hosted && data.pilot===true;
      invitations=false;
      if(pilot) {
        try { await checkAccess(); }
        catch(error) {
          availability=({429:'rate',403:'access_denied',cookie:'cookie'})[error.cause] || 'ledger_persistence';
          liveAvailable=false; showCapacity(null);
        }
      }
      ready=true;
      $('connection').textContent=connectionLabel(); $('connection').className='online';
      $('diagnostic').textContent=Object.keys(samples).length?'':'Examples unavailable. Paste text or enter details.';
      if($('parseStatus').textContent==='Connect to extract details' || $('parseStatus').textContent==='Extraction failed')
        $('parseStatus').textContent='Edit or submit to extract details';
    } catch(error) {
      const retry=attempt<2 && (warming || !status || status>=500 || status===408);
      const wait=warming?[15000,45000][attempt]:[1500,4000][attempt];
      const reason=warming?'The host returned a web page instead of service status. It may be waking up.':problem(error,status);
      disconnected(reason+(retry?' Checking again in '+Math.ceil(wait/1000)+' seconds.':''));
      if(retry) retryTimer=setTimeout(()=>connect(attempt+1),wait);
    } finally {
      checking=false; select();
    }
  }
  $('reconnect').onclick=()=>connect();
  connect();
}
if(typeof document!=='undefined') init();
