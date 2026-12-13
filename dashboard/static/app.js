'use strict';
const $ = (selector) => document.querySelector(selector);
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (value, digits = 0) => value == null ? 'No data' : Number(value).toLocaleString('en-US', {maximumFractionDigits: digits});
const money = (value) => value == null ? 'No data' : '$' + Number(value).toFixed(6);
const missing = '<span class="missing">No data</span>';
const show = value => value == null ? missing : escapeHtml(value);
const time = (seconds) => seconds == null ? 'No data' : `${Math.floor(seconds / 3600).toString().padStart(2,'0')}:${Math.floor(seconds % 3600 / 60).toString().padStart(2,'0')}:${Math.floor(seconds % 60).toString().padStart(2,'0')}`;
const pages = {overview:['Overview','Experiment overview','A clear view of coverage, model activity and the cost of discovery.'],analytics:['LLM Analytics','Inside the model activity','Follow every call, token and roadblock across the experiment.'],comparison:['Experiment Comparison','Compare the experiments','Inspect conditions and outcomes across AFL, HyLLfuzz and Smart.']};
let runs = [], activeKey = '0', currentPage = 'overview', inFlight = false, charts = [];
const empty = (message = 'No data', detail = 'This artifact is not available for the selected experiment.') => `<div class="empty">${escapeHtml(message)}<span>${escapeHtml(detail)}</span></div>`;
const panel = (title, subtitle, body, extra = '', cls = '') => `<section class="panel ${cls}"><div class="panel-head"><div><h2>${escapeHtml(title)}</h2><p>${escapeHtml(subtitle)}</p></div>${extra}</div><div class="panel-body">${body}</div></section>`;
const row = (label, value) => `<div class="stat-row"><span>${escapeHtml(label)}</span><strong>${show(value)}</strong></div>`;
const badge = (text, cls = '') => `<span class="badge ${cls}">${escapeHtml(text)}</span>`;
function kpi(label, value, note, icon, accent = false) { return `<article class="kpi"><div class="kpi-heading">${escapeHtml(label)}<span class="kpi-icon" aria-hidden="true">${icon}</span></div><div class="kpi-value ${accent?'mint':''} ${String(value).length>9?'small':''}">${value==='No data'?missing:escapeHtml(value)}</div><div class="kpi-foot">${escapeHtml(note)}</div></article>`; }
function chart(points, key, label, {color='var(--mint)', percent=false, compact=false, duration=null, step=false} = {}) {
  if (!points?.length) return empty('No data', `No ${label.toLowerCase()} samples have been recorded.`);
  const index = charts.length;
  charts.push({points,key,label,color,percent,duration,step});
  return `<svg class="chart ${compact?'compact':''}" data-chart="${index}" role="img" aria-label="${escapeHtml(label)}"><title>${escapeHtml(label)}</title></svg>`;
}
function drawCharts() {
  document.querySelectorAll('[data-chart]').forEach(svg => {
    const spec = charts[Number(svg.dataset.chart)];
    if (!spec) return;
    const {points,key,label,color,percent,duration,step} = spec;
    const width = Math.max(260, svg.clientWidth), height = svg.clientHeight || 240;
    const left=48, right=16, top=17, bottom=32, w=width-left-right, h=height-top-bottom;
    const xmax=Math.max(1,duration||0,...points.map(p=>p.elapsed_sec));
    const maxValue=Math.max(0,...points.map(p=>p[key]));
    const ymax=maxValue===0?1:maxValue*1.15;
    const x = n => left+n/xmax*w, y = n => top+h-n/ymax*h;
    let grid='';
    for(let i=0;i<=4;i++) {
      const v=ymax*i/4, py=y(v), tx=xmax*i/4;
      const value=percent?fmt(v,2)+'%':(v>=1000?fmt(v/1000,1)+'k':fmt(v,1));
      grid+=`<line class="grid" x1="${left}" y1="${py}" x2="${width-right}" y2="${py}"/><text x="${left-10}" y="${py+3}" text-anchor="end">${value}</text><text x="${x(tx)}" y="${height-8}" text-anchor="${i===0?'start':i===4?'end':'middle'}">${fmt(tx/60,0)}m</text>`;
    }
    let path=step?`M ${x(0)} ${y(0)}`:'';
    points.forEach((p,i) => {path += step?` H ${x(p.elapsed_sec)} V ${y(p[key])}`:` ${i?'L':'M'} ${x(p.elapsed_sec)} ${y(p[key])}`;});
    if(step) path+=` H ${x(xmax)}`;
    const fill=step?'':`<path d="${path} L ${x(points.at(-1).elapsed_sec)} ${y(0)} L ${x(points[0].elapsed_sec)} ${y(0)} Z" fill="${color}" opacity=".065"/>`;
    const dots=points.map(p=>`<circle cx="${x(p.elapsed_sec)}" cy="${y(p[key])}" r="3" fill="var(--panel)" stroke="${color}" stroke-width="1.7"><title>${escapeHtml(label)} · ${fmt(p.elapsed_sec,1)}s: ${fmt(p[key],percent?2:0)}${percent?'%':''}</title></circle>`).join('');
    svg.setAttribute('viewBox',`0 0 ${width} ${height}`);
    svg.innerHTML=`<title>${escapeHtml(label)}; ${points.length} samples; final value ${fmt(points.at(-1)[key],percent?2:0)}${percent?' percent':''}</title>${grid}${fill}<path d="${path}" fill="none" stroke="${color}" stroke-width="2.3" stroke-linejoin="round"/>${dots}`;
  });
}
function outcomes(m) {
  if(!m) return empty();
  return `<div class="summary-strip">${['solved','unsolved','error'].map(k=>`<div class="summary-stat"><span>${k[0].toUpperCase()+k.slice(1)}</span><strong class="outcome-${k}">${fmt(m.results[k])}</strong></div>`).join('')}</div>` +
    `<svg width="100%" height="7" class="horizontal-bar" role="img" aria-label="Call outcomes"><rect width="100%" height="7" fill="var(--border)"/>${(() => {let offset=0;return ['solved','unsolved','error'].map((k,i)=>{const width=m.calls?m.results[k]/m.calls*100:0;const out=`<rect x="${offset}%" width="${width}%" height="7" fill="${['var(--mint)','var(--amber)','var(--red)'][i]}"/>`;offset+=width;return out;}).join('');})()}</svg>`+
    row('Skipped decisions',fmt(m.skip))+row('Deferred decisions',fmt(m.defer))+row('Dictionary attempts / solved',`${fmt(m.dictionary.attempts)} / ${fmt(m.dictionary.solved)}`)+row('Unique roadblocks solved',fmt(m.solved_roadblocks));
}
function metadata(run) {
  const m=run.meta, methods=m.methods && typeof m.methods==='object'?Object.entries(m.methods).filter(([,v])=>v===true).map(([k])=>k.toUpperCase()).join(' · '):null;
  return row('Target / fuzzer',m.target && m.fuzzer?`${m.target} / ${m.fuzzer}`:null)+row('Base fuzzer',m.base_fuzzer)+row('Model',m.model)+row('Enabled methods',methods||null)+row('Queue timestamps',run.queue.length?`${run.queue.length} entries`:null)+row('Commit',typeof m.commit==='string'?m.commit.slice(0,12):null);
}
function finalMetrics(run) {
  const inv=run.imports, config=run.configuration, metrics=run.metrics;
  const interval=config.interval_override!=null ? config.interval_override+' s (recorded override)' :
    config.inferred_default_sec!=null ? config.inferred_default_sec+' s (inferred default)' : null;
  return panel('Call and import accounting','Direct queue entries and recorded calls are separate units',
    row('Project C1 / normalized C1',money(metrics?.cost_usd)+' / '+money(metrics?.normalized_cost_usd))+
    (metrics?.recorded_subtotal ? row('Recorded tokens only · unresolved alias (excluded)',money(metrics.recorded_subtotal.usd)) : '')+
    row('P1 gcovr branches covered',fmt(run.p1?.covered))+
    row('P3 solved roadblocks / C6 USD',fmt(metrics?.solved_roadblocks)+' / '+money(metrics?.cost_per_solved_usd))+
    row('Calls / direct sync:agent imports',fmt(metrics?.calls)+' / '+fmt(inv.agent_imports))+
    (config.m5_enabled ? row('Agent queue IDs / calls with imports',fmt(inv.linked?.queued_ids)+' / '+fmt(inv.linked?.import_calls))+
      row('+cov inputs / calls with +cov',fmt(inv.linked?.cov_inputs)+' / '+fmt(inv.linked?.cov_calls))+
      '<p class="subtle-note">M5 can produce many inputs per call. One timely import qualifies. Final queue counts do not revise logged results.</p>' : '')+
    row('Imports per call',fmt(inv.imports_per_call,3))+row('Project cost per import',money(inv.usd_per_import))+
    row('Exact / incidental successes','N/A · no linked verdicts')+
    row('Minimum interval during stalls',interval)+
    '<p class="subtle-note">Normalized C1 removes the cache-write premium. Imports per call can exceed one. The interval is a configuration hint, not a timing measurement.</p>','','full');
}
function overview(run) {
  const m=run.metrics;
  const partial=run.log_state==='partial';
  const cards=kpi('ELAPSED TIME',time(run.duration_sec),run.state==='completed'?'Completed timestamps · Check B5 status':`Execution: ${run.state}`,'◷')+
    kpi('LLM CALLS',fmt(m?.calls),m?`${m.records} recorded events${partial?' · Partial log':''}`:'Awaiting call records','⌁')+
    kpi('TOTAL TOKENS',fmt(m?.tokens.total),'Input (including cache) + output','≋')+
    kpi('API EQUIVALENT COST',money(m?.cost_usd),m?.cost_usd!=null?'USD · Evaluation rate, Dec 02 2026':'Unavailable for this dataset','$')+
    kpi('AFL BITMAP COVERAGE',run.bitmap_percent==null?'No data':fmt(run.bitmap_percent,2)+'%','Bitmap occupancy · Not P1','◈',true);
  const coverage=panel('Coverage over time','AFL bitmap coverage · Percentage of the instrumentation bitmap',chart(run.plot,'bitmap_percent','AFL bitmap coverage',{percent:true,duration:run.duration_sec}),'<div class="chart-meta"><span><i class="chart-key"></i>AFL bitmap</span>'+badge('AFL 2.57b','neutral')+'</div>','full');
  const calls=panel('Cumulative LLM calls','All recorded calls, including errors and retries',chart(m?.cumulative,'calls','Cumulative LLM calls',{compact:true,duration:run.duration_sec,step:true}),`<span class="event-count">${fmt(m?.calls)} calls</span>`);
  const tokens=panel('Cumulative token usage','Cache tokens are already included in the input total',chart(m?.cumulative,'tokens','Cumulative tokens',{color:'var(--blue)',compact:true,duration:run.duration_sec,step:true}),`<div class="chart-meta"><span><i class="chart-key blue"></i>Total tokens</span></div>`);
  return `<div class="kpi-grid">${cards}</div>${coverage}<div class="notice">AFL bitmap coverage is a live fuzzer indicator, not gcovr branch coverage (P1). Recorded calls can appear late while their outcomes are being resolved.</div><div class="two-col equal">${calls}${tokens}</div><div class="two-col">${panel('Call outcomes','What happened after the model was called',outcomes(m))}${panel('Experiment configuration','Conditions recorded by the experiment runner',metadata(run))}</div>${finalMetrics(run)}`;
}
function usagePanel(run) {
  const report=run.method_analysis?.usage;
  const u=report?.runs.length===1?report.runs[0]:null;
  if(!u) return panel('Usage reliability','Run-scoped usage',empty('No comparable run','Missing data or mixed run IDs; no roadblocks are pooled.'),'','full');
  const pct=v=>v==null?'No data':(100*v).toFixed(1)+'%';
  const top=u.concentration;
  const summary=row('Top 5 / 10 roadblocks token share',`${pct(top.top_5.token_share)} / ${pct(top.top_10.token_share)}`)+
    row('Top 10% / 20% roadblocks token share',`${pct(top.top_10_percent.token_share)} / ${pct(top.top_20_percent.token_share)}`)+
    row('No recorded solution: tokens / API cost',`${fmt(u.roadblock_outcomes.no_recorded_solution.tokens.total)} / ${money(u.roadblock_outcomes.no_recorded_solution.cost_usd)}`)+
    row('Error-call subset API cost (overlaps outcomes)',money(u.error_calls.cost_usd))+
    row('Unpriced readable calls / tokens',`${fmt(u.unpriced_calls)} / ${fmt(u.unpriced_tokens)}`);
  const levels=`<div class="table-wrap"><table><thead><tr><th>Context</th><th>Calls</th><th>Input</th><th>Output</th><th>API cost</th></tr></thead><tbody>${Object.entries(u.levels).map(([k,v])=>`<tr><td>${escapeHtml(k==='null'?'Unknown / disabled':k)}</td><td>${fmt(v.calls)}</td><td>${fmt(v.tokens.input)}</td><td>${fmt(v.tokens.output)}</td><td>${money(v.cost_usd)}</td></tr>`).join('')}</tbody></table></div>`;
  return panel('Token concentration and recorded outcomes','Supplementary analysis · '+report.state,summary+levels+
    '<p class="subtle-note">Readable records only. Top fractions round up. Recorded solved means AFL acceptance, not proven target-branch success. Error costs overlap outcome costs; do not add them. Call-end order is not invocation order.</p>','','full');
}

function analytics(run) {
  const m=run.metrics;
  const cards=kpi('SOLVED',fmt(m?.results.solved),'Calls accepted by AFL','✓',true)+kpi('UNSOLVED',fmt(m?.results.unsolved),'No acceptance within the result window','−')+kpi('ERROR',fmt(m?.results.error),'Included in calls and token totals','!')+kpi('SKIP',fmt(m?.skip),'Retry-limit decisions','↷')+kpi('DEFER',fmt(m?.defer),'Deferred, not excluded','»');
  let tokenBody=empty(), levelBody=empty(), table=empty();
  if(m) {
    const parts=[['uncached','Uncached input','var(--mint)'],['cache_write','Cache write','var(--blue)'],['cache_read','Cache read','var(--purple)'],['output','Output','var(--amber)']];
    tokenBody=`<div class="token-rows">${parts.map(([k,title,color])=>`<div><div class="token-row-title"><span>${title}</span><strong>${fmt(m.tokens[k])}</strong></div><svg class="token-track" width="100%" height="5" aria-label="${title}: ${m.tokens[k]}"><rect width="100%" height="5" fill="var(--border)"/><rect width="${m.tokens.total?m.tokens[k]/m.tokens.total*100:0}%" height="5" fill="${color}"/></svg></div>`).join('')}</div><p class="subtle-note">${fmt(m.tokens.input)} input tokens, including cache. ${fmt(m.tokens.total)} total tokens.</p>`;
    levelBody=`<div class="level-grid">${['0','1','2','disabled'].map(k=>`<div class="level"><span>${k==='disabled'?'Disabled':'Level '+k}</span><strong>${fmt(m.context_levels[k]||0)}</strong></div>`).join('')}</div><p class="subtle-note">Counts include failed calls. Environment failures do not necessarily count toward the five-attempt limit.</p>`;
    table=`<div class="table-wrap"><table><thead><tr><th>Roadblock</th><th>Calls</th><th>Solved calls</th><th>Errors</th><th>Total tokens</th></tr></thead><tbody>${Object.entries(m.roadblocks).sort((a,b)=>b[1].calls-a[1].calls).map(([name,r])=>`<tr><td class="mono">${escapeHtml(name)}</td><td>${fmt(r.calls)}</td><td class="outcome-solved">${fmt(r.solved)}</td><td class="outcome-error">${fmt(r.errors)}</td><td>${fmt(r.tokens)}</td></tr>`).join('')}</tbody></table></div>`;
  }
  const ma=run.method_analysis;
  const methodPanel=ma?.usage?.runs.length===1?panel('Method Analytics','Recorded outcomes; not independent causal effects',row('Dictionary attempts',fmt(ma.dictionary.attempts))+row('Dictionary solved without recorded call',fmt(ma.dictionary.solved_without_recorded_call))+row('Deferred roadblocks',fmt(ma.deferred_roadblocks))+row('Later called',fmt(ma.deferred_called))+row('Later recorded solved',fmt(ma.deferred_recorded_solved))+row('No later call in available log',fmt(ma.not_called_in_available_log))+row('Mean / median input tokens',`${fmt(ma.input_mean)} / ${fmt(ma.input_median)}`)+row('Mean / median output tokens',`${fmt(ma.output_mean)} / ${fmt(ma.output_median)}`)+Object.entries(ma.context_levels).map(([level,v])=>row('Level '+level+' calls / tokens / recorded solved rate',`${fmt(v.calls)} / ${fmt(v.tokens)} / ${fmt(v.recorded_solved_rate)}`)).join('')+`<p class="subtle-note">${escapeHtml(ma.limitations)}</p>`,'','full'):'';
  const latency=panel('Call latency','Response or failure latency per call · Seconds',chart(m?.latency,'seconds','Call latency',{color:'var(--purple)',duration:run.duration_sec}),badge(`${fmt(m?.wait_sec)}s total wait`,'neutral'),'full');
  return `<div class="kpi-grid">${cards}</div><div class="two-col equal">${panel('Token composition','Disjoint token categories used in the cost formula',tokenBody)}${panel('Context levels','Model calls by context expansion level',levelBody)}</div>${methodPanel}${usagePanel(run)}${latency}${panel('Roadblock activity','All calls counted, including failures and retries',table,'','full')}<div class="notice">The log records error outcomes without an error-type field. Timeout, rate-limit and format-error breakdowns cannot be inferred reliably.</div>`;
}
const methodKey = run => run.meta.methods && typeof run.meta.methods==='object' ? ['m1','m2','m3','m4','m5'].filter(m=>run.meta.methods[m]===true).join(', ') || 'none' : 'unknown';
let study=null, studyPending=false, revision=0;
function statusLabel(r) {
  if(r.stale) return 'Delayed snapshot';
  if(r.state==='completed' && r.runner_status==='absent' && r.meta.exit_code==null) return 'End recorded · exit unverified';
  return r.state==='completed'?'● Completed':r.state;
}
async function refreshStudy() {
  if(studyPending || !runs.length) return;
  studyPending=true;
  const requested=revision;
  try {
    const response=await fetch('/api/comparisons',{cache:'no-store',signal:AbortSignal.timeout(15000)});
    const result=response.ok?await response.json():null;
    if(requested===revision) study=result;
  } catch {study=null;}
  finally {studyPending=false;}
  if(currentPage==='comparison') {
    if(requested!==revision) refreshStudy();
    else render();
  }
}
function studyPanel(selected) {
  const index=study?.keys.indexOf(selected.key);
  const cohort=selected.stale?null:study?.cohorts[index];
  const issues=study?.issues[index]||[];
  const pairs=study?.pairs.filter(p=>cohort && p.cohort===cohort && (!$('#m5-only').checked || p.first.startsWith('smart[m5]'))) || [];
  const ratio=(metric,field)=>metric?.[field]==null?'N/A':
    fmt(metric[field],2)+'% · n='+metric.n_first+'/'+metric.n_baseline+
      (Math.min(metric.n_first,metric.n_baseline)<5?' · incomplete':'');
  const body=pairs.map(p=>'<h3>'+escapeHtml(p.first)+' vs '+escapeHtml(p.second)+'</h3>'+
    row('Project C1 reduction',ratio(p.relative.C1_usd,'reduction_percent'))+
    row('Normalized C1 reduction',ratio(p.relative.normalized_C1_usd,'reduction_percent'))+
    row('P1 retention',ratio(p.relative.P1_branches,'retention_percent'))).join('');
  return panel('Matched comparisons','B6 independent runs · strict duration and provenance · Smart / HyLLfuzz',
    (body||empty('No matching comparison','Check group availability, actual duration, commit and model.'))+
    issues.map(msg=>row('Selected run · B6',msg)).join(''),'','full');
}
function comparison() {
  const selected=runs.find(r=>r.key===activeKey)||runs[0];
  const target=selected?.meta.target;
  const conditionKey=r=>JSON.stringify(['target','duration_sec','seed_dir','commit','machine','cores','base_fuzzer'].map(k=>r.meta[k]??null).concat([r.synthetic,r.preliminary ? r.meta.run_id : null,r.duration_sec,r.reproducibility?.source_sha256??null,r.reproducibility?.explicit_parameters??null]));
  const relevant=runs.filter(r=>r.meta.target===target && conditionKey(r)===conditionKey(selected) &&
    (!$('#m5-only').checked || r.meta.fuzzer!=='smart' || r.configuration.m5_only));
  const smartMethods=[...new Set(relevant.filter(r=>r.meta.fuzzer==='smart').map(methodKey))].sort();
  const cards=[['afl',null],['hyllfuzz',null],...(smartMethods.length?smartMethods:['unknown']).map(m=>['smart',m])].map(([fuzzer,methods])=> {
    const group=relevant.filter(r=>r.meta.fuzzer===fuzzer && (fuzzer!=='smart'||methodKey(r)===methods));
    const names={afl:'AFL',hyllfuzz:'HyLLfuzz',smart:'Smart Fuzzer'};
    let body=empty('No data',`No ${names[fuzzer]} run is loaded for this target.`);
    if(group.length) {
      const matched=new Set(group.map(r=>r.meta.model)).size===1 && new Set(group.map(r=>r.meta.run_id)).size===group.length;
      const allCosts=matched && group.every(r=>!r.stale && r.state==='completed' && r.metrics?.cost_usd!=null);
      const allCalls=matched && group.every(r=>!r.stale && r.metrics!=null && r.state==='completed' && r.log_state==='ok');
      body=`<div class="metric-large">${allCosts?money(group.reduce((n,r)=>n+r.metrics.cost_usd,0)):missing}</div><p class="subtle-note">Total API equivalent cost · ${group.length} loaded run${group.length===1?'':'s'}</p>`+row('Total recorded calls',allCalls?fmt(group.reduce((n,r)=>n+r.metrics.calls,0)):null)+row('Runs with P1 measurement',`${group.filter(r=>r.p1).length} / ${group.length}`);
    }
    return `<section class="panel compare-card ${fuzzer}"><span class="compare-label">${fuzzer==='afl'?'Fuzzer baseline':fuzzer==='hyllfuzz'?'LLM baseline':'Optimized strategy'}</span><h2>${names[fuzzer]}</h2>${methods?`<p class="subtle-note">Methods: ${escapeHtml(methods)}</p>`:''}${body}</section>`;
  }).join('');
  const table=`<div class="table-wrap"><table><thead><tr><th>Run</th><th>Fuzzer</th><th>Duration</th><th>Calls</th><th>Tokens</th><th>API cost</th><th>P1 branches covered</th><th>Execution / data quality</th></tr></thead><tbody>${relevant.map(r=>`<tr><td class="mono">${escapeHtml(r.label)}</td><td>${show(r.meta.fuzzer)}</td><td>${time(r.duration_sec)}</td><td>${fmt(r.metrics?.calls)}</td><td>${fmt(r.metrics?.tokens.total)}</td><td>${money(r.metrics?.cost_usd)}</td><td>${r.p1?`${fmt(r.p1.covered)} / ${fmt(r.p1.total)} (${fmt(r.p1.percent,2)}%)`:missing}</td><td>${badge(statusLabel(r),'neutral')} ${badge(r.runner_status==='absent'?'No B5 status':`B5: ${r.runner_status}`,'neutral')} ${badge(r.warnings.length?'Review warnings':'Available',r.warnings.length?'amber':'')}</td></tr>`).join('')}</tbody></table></div>`;
  const condition=`<div class="table-wrap"><table><thead><tr><th>Run</th><th>Model / base</th><th>Methods</th><th>Cores</th><th>Seed source</th><th>Machine</th><th>Commit</th><th>P1 source</th></tr></thead><tbody>${relevant.map(r=>`<tr><td class="mono">${escapeHtml(r.label)}</td><td>${show(r.meta.model)}<br><span class="muted">${show(r.meta.base_fuzzer)}</span></td><td>${r.meta.methods&&typeof r.meta.methods==='object'?escapeHtml(Object.entries(r.meta.methods).map(([k,v])=>`${k}: ${v===true?'on':'off'}`).join(', ')):missing}</td><td>${show(r.meta.cores)}</td><td>${show(r.meta.seed_dir)}</td><td>${show(r.meta.machine)}</td><td class="mono">${show(r.meta.commit)}</td><td>${show(r.p1?.source)}</td></tr>`).join('')}</tbody></table></div>`;
  return `<div class="notice">Target: <strong>${escapeHtml(target||'No data')}</strong>. Only runs matching the selected target, planned duration, seed path, commit and hardware are shown. Raw totals are not statistical evidence. Smart configurations are separate. Incomplete runs suppress group cost totals. Match model, seeds, hardware, cores and duration before interpreting differences. Missing LLM logs remain “No data”, including AFL-only runs.</div><div class="compare-grid">${cards}</div>${studyPanel(selected)}${panel('Run comparison','P1 requires complete and consistent B4 artifacts; failed runs are excluded',table,'','full')}${panel('Experimental conditions','Inspect the recorded conditions before drawing conclusions',condition,'','full')}`;
}
function render() {
  const run=runs.find(r=>r.key===activeKey)||runs[0];
  if(!run) {charts=[];$('#run-context').textContent='';$('#diagnostics').hidden=true;$('#content').innerHTML=empty('No experiments loaded');return;}
  const page=pages[currentPage];
  $('#page-title').textContent=page[1];$('#page-subtitle').textContent=page[2];$('#breadcrumb').textContent=page[0];
  document.title=`${page[0]} · HyLL Observatory`;
  document.querySelectorAll('nav a').forEach(a=>{a.classList.toggle('active',a.dataset.page===currentPage);if(a.dataset.page===currentPage)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
  const fixture=run.synthetic;
  $('#run-context').innerHTML=(run.configuration.m5_only?badge('M5 ONLY','neutral'):'')+(run.preliminary?badge(run.configuration.m5_only?'Preliminary · n=1 snapshot':'Candidate / preliminary','amber'):'')+badge(statusLabel(run),run.stale?'amber':'neutral')+badge(run.runner_status==='absent'?'No B5 status':`B5: ${run.runner_status}`,'neutral')+`<span><strong>${escapeHtml(run.meta.target||'No target')}</strong> / ${escapeHtml(run.meta.fuzzer||'No fuzzer')}</span><span class="context-sep"></span><span>Run <strong>${escapeHtml(run.label)}</strong></span><span class="context-sep"></span><span>${escapeHtml(run.meta.start_ts||'Start time unavailable')}</span>`+(fixture?badge('SYNTHETIC FIXTURE','amber'):'')+(run.log_state==='partial'?badge('PARTIAL LOG','amber'):'');
  charts=[];
  $('#content').innerHTML=currentPage==='overview'?overview(run):currentPage==='analytics'?analytics(run):comparison();
  drawCharts();
  const warnings=currentPage==='comparison'?runs.filter(r=>r.meta.target===run.meta.target).flatMap(r=>r.warnings.map(w=>`${r.label}: ${w}`)):run.warnings;
  $('#diagnostics').hidden=!warnings.length;
  $('#diagnostics summary').textContent=`${warnings.length} data quality warning${warnings.length===1?'':'s'} · Valid records remain available`;
  $('#diagnostics ul').innerHTML=warnings.map(w=>`<li>${escapeHtml(w)}</li>`).join('');
}
// Retain only a matching display snapshot. B6 always rereads the source files.
function retainOnReadError(next, previous) {
  if(!previous) return next;
  const delayed='Refresh delayed. Last available data shown for unavailable files.';
  if(!next.meta.run_id && previous.meta.run_id && next.warnings.some(w=>w.startsWith('run_meta.json:'))) {
    return {...previous, stale:true, warnings:[delayed,...next.warnings]};
  }
  if(!next.meta.run_id || next.meta.run_id!==previous.meta.run_id ||
     next.meta.start_ts!==previous.meta.start_ts) return next;
  if(!next.plot.length && previous.plot.length) {
    next.plot=previous.plot;
    next.stale=true;
  }
  if(!Object.keys(next.stats).length && Object.keys(previous.stats).length) {
    next.stats=previous.stats;
    if(next.bitmap_percent==null) next.bitmap_percent=previous.bitmap_percent;
    next.stale=true;
  }
  if(['missing','unavailable'].includes(next.log_state) && previous.metrics) {
    next.metrics=previous.metrics;
    next.method_analysis=previous.method_analysis;
    next.stale=true;
  }
  if(next.stale) next.warnings.unshift(delayed);
  return next;
}
async function refresh() {
  if(inFlight)return;
  inFlight=true;$('#refresh').disabled=true;
  try {
    const response=await fetch('/api/runs',{cache:'no-store',signal:AbortSignal.timeout(10000)});
    if(!response.ok)throw new Error(`HTTP ${response.status}`);
    const data=await response.json();
    const previous=new Map(runs.map(r=>[r.key,r]));
    runs=data.runs.map(r=>retainOnReadError(r,previous.get(r.key)));
    revision++;
    study=null;
    updatePicker();
    if(currentPage==='comparison') refreshStudy();
    $('#connection-error').hidden=true;
    $('#refresh-status').textContent=`Updated ${new Date().toLocaleTimeString('en-GB')} · 5s refresh`;
    render();
  } catch(error) {
    $('#connection-error').textContent=`Unable to refresh data (${error.message}). Displaying the last available snapshot. Retrying automatically.`;
    $('#connection-error').hidden=false;$('#refresh-status').textContent='Connection interrupted';
  } finally {inFlight=false;$('#refresh').disabled=false;}
}
function updatePicker() {
  const filter=$('#m5-only');
  const target=$('#target-select'), chosen=target.value;
  const names=[...new Set(runs.map(r=>r.meta.target).filter(Boolean))].sort();
  target.innerHTML='<option value="">All targets</option>'+names.map(n=>`<option value="${escapeHtml(n)}">${escapeHtml(n)}</option>`).join('');
  target.value=names.includes(chosen)?chosen:'';
  const matches=runs.filter(r=>!target.value || r.meta.target===target.value);
  filter.disabled=!matches.some(r=>r.configuration.m5_only);
  if(filter.disabled) filter.checked=false;
  const visible=matches.filter(r=>!filter.checked || r.configuration.m5_only);
  activeKey=visible.some(r=>r.key===activeKey)?activeKey:visible[0]?.key;
  $('#run-select').innerHTML=visible.map(r=>`<option value="${escapeHtml(r.key)}">${escapeHtml(r.label)}</option>`).join('');
  $('#run-select').value=activeKey;
}
$('#target-select').addEventListener('change',()=>{updatePicker();render();});
$('#m5-only').addEventListener('change',()=>{updatePicker();render();});
function navigate(){currentPage=location.hash.slice(1) in pages?location.hash.slice(1):'overview';render();if(currentPage==='comparison') refreshStudy();}
$('#refresh').addEventListener('click',refresh);
$('#run-select').addEventListener('change',event=>{activeKey=event.target.value;render();});
window.addEventListener('hashchange',navigate);
window.addEventListener('resize',drawCharts);
currentPage=location.hash.slice(1) in pages?location.hash.slice(1):'overview';
refresh();setInterval(()=>{if(!document.hidden)refresh();},5000);
