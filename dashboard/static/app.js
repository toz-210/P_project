'use strict';
const $ = (selector) => document.querySelector(selector);
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = (value, digits = 0) => value == null ? t('No data') : Number(value).toLocaleString('en-US', {maximumFractionDigits: digits});
const money = (value) => value == null ? t('No data') : '$' + Number(value).toFixed(6);
const missing = () => `<span class="missing">${t('No data')}</span>`;
const show = value => value == null ? missing() : escapeHtml(value);
const time = (seconds) => seconds == null ? t('No data') : `${Math.floor(seconds / 3600).toString().padStart(2,'0')}:${Math.floor(seconds % 3600 / 60).toString().padStart(2,'0')}:${Math.floor(seconds % 60).toString().padStart(2,'0')}`;
const pages = {overview:['Overview','Experiment overview','A clear view of coverage, model activity and the cost of discovery.'],analytics:['LLM Analytics','Inside the model activity','Follow every call, token and roadblock across the experiment.'],comparison:['Experiment Comparison','Compare the experiments','Inspect conditions and outcomes across AFL, HyLLfuzz and Smart Fuzzer.']};
let runs = [], activeKey = '0', currentPage = 'overview', inFlight = false, charts = [];
const empty = (message = 'No data', detail = 'This artifact is not available for the selected experiment.') => `<div class="empty">${escapeHtml(t(message))}<span>${escapeHtml(t(detail))}</span></div>`;
const panel = (title, subtitle, body, extra = '', cls = '') => `<section class="panel ${cls}"><div class="panel-head"><div><h2>${escapeHtml(t(title))}</h2><p>${escapeHtml(t(subtitle))}</p></div>${extra}</div><div class="panel-body">${body}</div></section>`;
const row = (label, value) => `<div class="stat-row"><span>${escapeHtml(t(label))}</span><strong>${show(value)}</strong></div>`;
const badge = (text, cls = '') => `<span class="badge ${cls}">${escapeHtml(t(text))}</span>`;
function kpi(label, value, note, icon, accent = false) { return `<article class="kpi"><div class="kpi-heading">${escapeHtml(t(label))}<span class="kpi-icon" aria-hidden="true">${icon}</span></div><div class="kpi-value ${accent?'mint':''} ${String(value).length>9?'small':''}">${value===t('No data')?missing():escapeHtml(value)}</div><div class="kpi-foot">${escapeHtml(t(note))}</div></article>`; }
function chart(points, key, label, {color='var(--mint)', percent=false, compact=false, duration=null, step=false, fixed=null, markers=[]} = {}) {
  if (!points?.length) return empty('No data', ko() ? t(label)+' 기록이 없습니다.' : `No ${label.toLowerCase()} samples have been recorded.`);
  const index = charts.length;
  charts.push({points,key,label,color,percent,duration,step,fixed,markers});
  return `<svg class="chart ${compact?'compact':''}" data-chart="${index}" role="img" aria-label="${escapeHtml(t(label))}"><title>${escapeHtml(t(label))}</title></svg>`;
}
function drawCharts() {
  document.querySelectorAll('[data-chart]').forEach(svg => {
    const spec = charts[Number(svg.dataset.chart)];
    if (!spec) return;
    const {key,label,color,percent,duration,step,fixed,markers} = spec;
    const points=fixed?spec.points.filter(p=>p.elapsed_sec<=fixed):spec.points;
    const digits=key==='usd'?6:percent?2:0;
    const width = Math.max(260, svg.clientWidth), height = svg.clientHeight || 240;
    const left=48, right=16, top=17, bottom=32, w=width-left-right, h=height-top-bottom;
    const xmax=fixed||Math.max(1,duration||0,...points.map(p=>p.elapsed_sec),...markers.map(m=>m.elapsed_sec||0));
    const maxValue=Math.max(0,...points.map(p=>p[key]));
    const ymax=maxValue===0?1:maxValue*1.15;
    const x = n => left+n/xmax*w, y = n => top+h-n/ymax*h;
    let grid='';
    for(let i=0;i<=4;i++) {
      const v=ymax*i/4, py=y(v), tx=xmax*i/4;
      const value=key==='usd'?fmt(v, v<0.01?5:3):percent?fmt(v,2)+'%':(v>=1000?fmt(v/1000,1)+'k':fmt(v,1));
      grid+=`<line class="grid" x1="${left}" y1="${py}" x2="${width-right}" y2="${py}"/><text x="${left-10}" y="${py+3}" text-anchor="end">${value}</text><text x="${x(tx)}" y="${height-8}" text-anchor="${i===0?'start':i===4?'end':'middle'}">${fmt(tx/60,xmax<240?2:0)}${ko()?'분':'m'}</text>`;
    }
    if(!points.length) {
      svg.setAttribute('viewBox',`0 0 ${width} ${height}`);
      svg.innerHTML=grid+`<text x="${width/2}" y="${height/2}" text-anchor="middle">${t('No data')}</text>`;
      return;
    }
    let path=step?`M ${x(0)} ${y(0)}`:'';
    points.forEach((p,i) => {path += step?` H ${x(p.elapsed_sec)} V ${y(p[key])}`:` ${i?'L':'M'} ${x(p.elapsed_sec)} ${y(p[key])}`;});
    if(step) path+=` H ${x(Math.min(xmax,Math.max(points.at(-1).elapsed_sec,duration||0)))}`;
    const fill=step?'':`<path d="${path} L ${x(points.at(-1).elapsed_sec)} ${y(0)} L ${x(points[0].elapsed_sec)} ${y(0)} Z" fill="${color}" opacity=".065"/>`;
    const dots=points.map(p=>`<circle cx="${x(p.elapsed_sec)}" cy="${y(p[key])}" r="3" fill="var(--panel)" stroke="${color}" stroke-width="1.7"><title>${escapeHtml(t(label))} · ${fmt(p.elapsed_sec,1)}${ko()?'초':'s'} · ${fmt(p[key],digits)}${percent?'%':ko()&&key==='seconds'?'초':''}</title></circle>`).join('');
    svg.setAttribute('viewBox',`0 0 ${width} ${height}`);
    const flags=markers.filter(m=>m.elapsed_sec!=null&&m.elapsed_sec<=xmax).map(m=>{
      const p=points.findLast(point=>point.elapsed_sec<=m.elapsed_sec);
      return `<circle class="crash-marker" cx="${x(m.elapsed_sec)}" cy="${p?y(p[key]):top}" r="5" fill="var(--amber)" stroke="var(--panel)"><title>${escapeHtml(m.name)} · ${time(m.elapsed_sec)}</title></circle>`;
    }).join('');
    const last=fmt(points.at(-1)[key],digits)+(percent?'%':'');
    const description=ko()?`표본 ${points.length}개 · 최종값 ${last}`:`${points.length} samples · final value ${last}`;
    svg.innerHTML=`<title>${escapeHtml(t(label))} · ${description}</title>${grid}${fill}<path d="${path}" fill="none" stroke="${color}" stroke-width="2.3" stroke-linejoin="round"/>${dots}${flags}`;
  });
}
function outcomes(m) {
  if(!m) return empty();
  return `<div class="summary-strip">${['solved','unsolved','error'].map(k=>`<div class="summary-stat"><span>${t(k[0].toUpperCase()+k.slice(1))}</span><strong class="outcome-${k}">${fmt(m.results[k])}</strong></div>`).join('')}</div>` +
    `<svg width="100%" height="7" class="horizontal-bar" role="img" aria-label="${t('Call outcomes')}"><rect width="100%" height="7" fill="var(--border)"/>${(() => {let offset=0;return ['solved','unsolved','error'].map((k,i)=>{const width=m.calls?m.results[k]/m.calls*100:0;const out=`<rect x="${offset}%" width="${width}%" height="7" fill="${['var(--mint)','var(--amber)','var(--red)'][i]}"/>`;offset+=width;return out;}).join('');})()}</svg>`+
    row('Skipped decisions',fmt(m.skip))+row('Deferred decisions',fmt(m.defer))+row('Dictionary attempts / solved',`${fmt(m.dictionary.attempts)} / ${fmt(m.dictionary.solved)}`)+row('Unique roadblocks solved',fmt(m.solved_roadblocks));
}
function metadata(run) {
  const m=run.meta, methods=m.methods && typeof m.methods==='object'?Object.entries(m.methods).filter(([,v])=>v===true).map(([k])=>k.toUpperCase()).join(' · '):null;
  return row('Target / fuzzer',m.target && m.fuzzer?`${targetName(m.target)} / ${fuzzerName(m.fuzzer)}`:null)+row('Base fuzzer',m.base_fuzzer)+row('Model',m.model)+row('Enabled methods',methods||null)+row('Queue timestamps',run.queue.length?`${run.queue.length}${ko()?'건':' entries'}`:null)+row('Commit',typeof m.commit==='string'?m.commit.slice(0,12):null);
}
function finalMetrics(run) {
  const inv=run.imports, config=run.configuration, metrics=run.metrics;
  const interval=config.interval_override!=null ? config.interval_override+(ko()?'초 (기록된 설정값)':' s (recorded override)') :
    config.inferred_default_sec!=null ? config.inferred_default_sec+(ko()?'초 (기본 설정에서 추론)':' s (inferred default)') : null;
  return panel('Call and import accounting','Direct queue entries and recorded calls are separate units',
    row('Project C1 / normalized C1',money(metrics?.cost_usd)+' / '+money(metrics?.normalized_cost_usd))+
    (metrics?.recorded_subtotal ? row('Recorded tokens only · unresolved alias (excluded)',money(metrics.recorded_subtotal.usd)) : '')+
    row('P1 gcovr branches covered',fmt(run.p1?.covered))+
    row('P3 solved roadblocks / C6 USD',fmt(metrics?.solved_roadblocks)+' / '+money(metrics?.cost_per_solved_usd))+
    row('Calls / direct sync:agent imports',fmt(metrics?.calls)+' / '+fmt(inv.agent_imports))+
    (config.m5_enabled ? row('Agent queue IDs / calls with imports',fmt(inv.linked?.queued_ids)+' / '+fmt(inv.linked?.import_calls))+
      row('+cov inputs / calls with +cov',fmt(inv.linked?.cov_inputs)+' / '+fmt(inv.linked?.cov_calls))+
      `<p class="subtle-note">${t('M5 can produce many inputs per call. One timely import qualifies. Final queue counts do not revise logged results.')}</p>` : '')+
    row('Imports per call',fmt(inv.imports_per_call,3))+row('Project cost per import',money(inv.usd_per_import))+
    row('Exact / incidental successes',t('N/A · no linked verdicts'))+
    row('Minimum interval during stalls',interval)+
    `<p class="subtle-note">${t('Normalized C1 removes the cache-write premium. Imports per call can exceed one. The interval is a configuration hint, not a timing measurement.')}</p>`,'','full');
}
let axisMode='auto', customMinutes=60, selectedCrash=null;
const ui=(kr,en)=>ko()?kr:en;
function monitorTools(run) {
  const options=['auto','30','60','120','240','custom'];
  const labels=ko()?['자동','30분','1시간','2시간','4시간','사용자 지정']:['Auto','30 min','1 hour','2 hours','4 hours','Custom'];
  return `<div class="monitor-tools"><span>${t('ELAPSED TIME')} <strong>${time(run.duration_sec)}</strong></span>
    <label>${ui('가로축','Time range')} <select id="axis">${options.map((v,i)=>`<option value="${v}" ${v===axisMode?'selected':''}>${labels[i]}</option>`).join('')}</select></label>
    ${axisMode==='custom'?`<label><input id="minutes" type="number" min="1" max="10080" value="${customMinutes}"> ${ui('분','min')}</label>`:''}</div>`;
}
function overview(run) {
  const source=run.live, fallback=source.source==='jsonl';
  const m=fallback?run.metrics:source, tokens=m?.tokens, usd=m?.cost_usd;
  const crashes=run.crashes, entries=crashes?.items||[];
  const duration=run.duration_sec, fixed=axisMode==='auto'?null:60*(axisMode==='custom'?customMinutes:Number(axisMode));
  const edges=run.plot.map(p=>({...p,edges:Math.round(p.bitmap_percent*65536/100)}));
  const latest=edges.at(-1)?.edges;
  const provenance=source.mismatch?ui('종료 로그와 불일치','Final log mismatch'):fallback?ui('판정 로그 · 기록 지연 가능','JSONL · delayed records possible'):
    ui('호출 메타데이터 · 잠정값','Call metadata · provisional');
  const cards=kpi(ui('누적 API 환산 비용','Cumulative API cost'),money(usd),'C1 · USD','$',true)+
    kpi('LLM CALLS',fmt(m?.calls),'C3 · '+provenance,'⌁')+
    kpi(ui('발견한 Edge 추정치','Estimated edges'),fmt(latest),ui('AFL Bitmap 기준 · P1과 별도','AFL bitmap · separate from P1'),'◈')+
    kpi(ui('저장된 크래시','Saved crashes'),fmt(crashes?.count),ui('AFL 저장 입력 기준','AFL input files'),'△');
  const edgeTitle=ui('발견한 Edge 추이','Estimated edges over time');
  const costTitle=ui('누적 비용 추이','Cumulative cost over time');
  const paths=/^[0-9]+$/.test(run.stats?.paths_total)?fmt(run.stats.paths_total):t('No data');
  const edge=panel(edgeTitle,ui('AFL Bitmap 비율 × 65,536','AFL bitmap fraction × 65,536')+
    ' · '+ui('발견 경로 수','Paths found')+' '+paths,
    chart(edges,'edges',edgeTitle,{duration,fixed,markers:entries}),badge(ui('● 크래시','● Crash'),'amber'));
  const cost=panel(costTitle,ui('호출 종료 시각 기준 · USD','By call completion · USD'),
    chart(m?.curve||m?.cumulative?.filter(p=>p.usd!=null),'usd',costTitle,{color:'var(--blue)',duration,fixed,step:true}));
  const details=panel(ui('토큰 및 비용','Tokens and cost'),ui('입력 합계에 캐시 포함','Input includes cache'),
    row('C2 · '+t('Total tokens'),fmt(tokens?.total))+row(ui('전체 입력','Total input'),fmt(tokens?.input))+
    row('Uncached input',fmt(tokens?.uncached))+row('Cache write',fmt(tokens?.cache_write))+
    row('Cache read',fmt(tokens?.cache_read))+row('Output',fmt(tokens?.output))+
    row(ui('C4 · 호출당 평균 토큰','C4 · Tokens per call'),fmt(m?.average_tokens_per_call,1))+
    row(ui('C5 · 시간당 비용','C5 · Cost per hour'),money(m?.cost_per_hour_usd)));
  const imported=fallback?(run.imports.linked||source):source;
  const imports=panel(ui('신규 커버리지 반입','Coverage imports'),ui('AFL 큐의 +cov 표시 기준','Direct +cov queue entries'),
    row(ui('+cov 반입 호출 수','Calls with +cov'),fmt(imported?.cov_calls))+
    row(ui('+cov 반입 입력 수','Inputs with +cov'),fmt(imported?.cov_inputs))+
    row(ui('+cov 입력 1개당 비용','Cost per +cov input'),money(imported?.cov_inputs && usd!=null?usd/imported.cov_inputs:null))+
    `<p class="subtle-note">${ui('한 호출에서 입력이 여러 개 반입되어도 호출은 한 번만 셉니다.','Multiple imports from one call count as one call.')}</p>`);
  const list=entries.map((v,i)=>`<details class="crash" data-index="${i}" ${selectedCrash===run.key+v.name?'open':''}>
    <summary>${escapeHtml(new Date(v.epoch*1000).toLocaleString(ko()?'ko-KR':'en-US'))} · ${escapeHtml(v.name)} · ${fmt(v.size)} B</summary>
    <small>${v.encoding}${v.truncated?ui(' · 앞 512바이트',' · first 512 bytes'):''}</small><pre>${escapeHtml(v.preview)}</pre></details>`).join('');
  const crashPanel=panel(ui('크래시 입력','Crash inputs'),ui('파일 수정 시각 · 고유 취약점 수와 다릅니다. 최대 100건 표시','File modification time · not unique vulnerabilities. Up to 100 files'),
    list||`<p class="subtle-note">${crashes?ui('저장된 크래시가 없습니다.','No saved crashes.'):t('No data')}</p>`,'','full');
  const notices=[];
  if(source.partial) notices.push(ui('호출 기록이 불완전하거나 모델이 확인되지 않아 비용 합계를 보류합니다.','Incomplete metadata or unverified pricing. Cost withheld.'));
  if(source.mismatch) notices.push(ui('종료 로그와 호출 메타데이터가 다릅니다. 공식 결과는 B2에서 확인하세요.','Final log and metadata disagree. Verify with B2.'));
  if(fixed && Math.max(duration||0,latest==null?0:edges.at(-1).elapsed_sec)>fixed)
    notices.push(ui('그래프에는 선택한 초기 구간만 표시합니다. 상단 지표는 전체 실행 기준입니다.','Charts show the selected initial window. Cards cover the entire run.'));
  return monitorTools(run)+`<div class="kpi-grid monitor-grid">${cards}</div>`+
    notices.map(n=>`<div class="notice">${n}</div>`).join('')+
    `<div class="two-col equal">${edge}${cost}</div><div class="two-col equal">${details}${imports}</div>`+crashPanel;
}

function archivedOverview(run) {
  const m=run.metrics;
  const partial=run.log_state==='partial';
  const cards=kpi('ELAPSED TIME',time(run.duration_sec),run.state==='completed'?'Completed timestamps · Check B5 status':ko()?`실행 상태 · ${t(run.state)}`:`Execution: ${run.state}`,'◷')+
    kpi('LLM CALLS',fmt(m?.calls),m?ko()?`기록 ${fmt(m.records)}건${partial?' · 불완전한 로그':''}`:`${m.records} recorded events${partial?' · Partial log':''}`:'Awaiting call records','⌁')+
    kpi('TOTAL TOKENS',fmt(m?.tokens.total),'Input (including cache) + output','≋')+
    kpi('API EQUIVALENT COST',money(m?.cost_usd),m?.cost_usd!=null?'USD · Evaluation rate, Dec 02 2026':'Unavailable for this dataset','$')+
    kpi('AFL BITMAP COVERAGE',run.bitmap_percent==null?t('No data'):fmt(run.bitmap_percent,2)+'%','Bitmap occupancy · Not P1','◈',true);
  const coverage=panel('Coverage over time','AFL bitmap coverage · Percentage of the instrumentation bitmap',chart(run.plot,'bitmap_percent','AFL bitmap coverage',{percent:true,duration:run.duration_sec}),`<div class="chart-meta"><span><i class="chart-key"></i>${t('AFL bitmap')}</span>`+badge('AFL 2.57b','neutral')+'</div>','full');
  const calls=panel('Cumulative LLM calls','All recorded calls, including errors and retries',chart(m?.cumulative,'calls','Cumulative LLM calls',{compact:true,duration:run.duration_sec,step:true}),`<span class="event-count">${m?fmt(m.calls)+(ko()?'회':' calls'):t('No data')}</span>`);
  const tokens=panel('Cumulative token usage','Cache tokens are already included in the input total',chart(m?.cumulative,'tokens','Cumulative tokens',{color:'var(--blue)',compact:true,duration:run.duration_sec,step:true}),`<div class="chart-meta"><span><i class="chart-key blue"></i>${t('Total tokens')}</span></div>`);
  return `<div class="kpi-grid">${cards}</div>${coverage}<div class="notice">${t('AFL bitmap coverage is a live fuzzer indicator, not gcovr branch coverage (P1). Recorded calls can appear late while their outcomes are being resolved.')}</div><div class="two-col equal">${calls}${tokens}</div><div class="two-col">${panel('Call outcomes','What happened after the model was called',outcomes(m))}${panel('Experiment configuration','Conditions recorded by the experiment runner',metadata(run))}</div>${finalMetrics(run)}`;
}
const pct=v=>v==null?t('No data'):(100*v).toFixed(1)+'%';
function usagePanel(run) {
  const report=run.method_analysis?.usage;
  const u=report?.runs.length===1?report.runs[0]:null;
  if(!u) return panel('Usage reliability','Run-scoped usage',empty('No comparable run','Missing data or mixed run IDs; no roadblocks are pooled.'),'','full');
  const top=u.concentration;
  const summary=row('Top 5 / 10 roadblocks token share',`${pct(top.top_5.token_share)} / ${pct(top.top_10.token_share)}`)+
    row('Top 10% / 20% roadblocks token share',`${pct(top.top_10_percent.token_share)} / ${pct(top.top_20_percent.token_share)}`)+
    row('No recorded solution: tokens / API cost',`${fmt(u.roadblock_outcomes.no_recorded_solution.tokens.total)} / ${money(u.roadblock_outcomes.no_recorded_solution.cost_usd)}`)+
    row('Error-call subset API cost (overlaps outcomes)',money(u.error_calls.cost_usd))+
    row('Unpriced readable calls / tokens',`${fmt(u.unpriced_calls)} / ${fmt(u.unpriced_tokens)}`);
  const levels=`<div class="table-wrap"><table><thead><tr><th>${t('Context')}</th><th>${t('Calls')}</th><th>${t('Input')}</th><th>${t('Output')}</th><th>${t('API cost')}</th></tr></thead><tbody>${Object.entries(u.levels).map(([k,v])=>`<tr><td>${escapeHtml(k==='null'?t('Unknown / disabled'):k)}</td><td>${fmt(v.calls)}</td><td>${fmt(v.tokens.input)}</td><td>${fmt(v.tokens.output)}</td><td>${money(v.cost_usd)}</td></tr>`).join('')}</tbody></table></div>`;
  return panel('Token concentration and recorded outcomes',t('Supplementary analysis')+' · '+t(report.state),summary+levels+
    `<p class="subtle-note">${t('Readable records only. Top fractions round up. Recorded solved means AFL acceptance, not proven target-branch success. Error costs overlap outcome costs; do not add them. Call-end order is not invocation order.')}</p>`,'','full');
}

function analytics(run) {
  const m=run.metrics;
  const cards=kpi('SOLVED',fmt(m?.results.solved),'Calls accepted by AFL','✓',true)+kpi('UNSOLVED',fmt(m?.results.unsolved),'No acceptance within the result window','−')+kpi('ERROR',fmt(m?.results.error),'Included in calls and token totals','!')+kpi('SKIP',fmt(m?.skip),'Retry-limit decisions','↷')+kpi('DEFER',fmt(m?.defer),'Deferred, not excluded','»');
  let tokenBody=empty(), levelBody=empty(), table=empty();
  if(m) {
    const parts=[['uncached','Uncached input','var(--mint)'],['cache_write','Cache write','var(--blue)'],['cache_read','Cache read','var(--purple)'],['output','Output','var(--amber)']];
    tokenBody=`<div class="token-rows">${parts.map(([k,title,color])=>`<div><div class="token-row-title"><span>${t(title)}</span><strong>${fmt(m.tokens[k])}</strong></div><svg class="token-track" width="100%" height="5" aria-label="${t(title)}: ${m.tokens[k]}"><rect width="100%" height="5" fill="var(--border)"/><rect width="${m.tokens.total?m.tokens[k]/m.tokens.total*100:0}%" height="5" fill="${color}"/></svg></div>`).join('')}</div><p class="subtle-note">${ko()?`캐시 포함 입력 ${fmt(m.tokens.input)}개 · 전체 토큰 ${fmt(m.tokens.total)}개`:`${fmt(m.tokens.input)} input tokens, including cache. ${fmt(m.tokens.total)} total tokens.`}</p>`;
    levelBody=`<div class="level-grid">${['0','1','2','disabled'].map(k=>`<div class="level"><span>${k==='disabled'?t('Disabled'):(ko()?'레벨 ':'Level ')+k}</span><strong>${fmt(m.context_levels[k]||0)}</strong></div>`).join('')}</div><p class="subtle-note">${t('Counts include failed calls. Environment failures do not necessarily count toward the five-attempt limit.')}</p>`;
    table=`<div class="table-wrap"><table><thead><tr><th>${t('Roadblock')}</th><th>${t('Calls')}</th><th>${t('Solved calls')}</th><th>${t('Errors')}</th><th>${t('Total tokens')}</th></tr></thead><tbody>${Object.entries(m.roadblocks).sort((a,b)=>b[1].calls-a[1].calls).map(([name,r])=>`<tr><td class="mono">${escapeHtml(name)}</td><td>${fmt(r.calls)}</td><td class="outcome-solved">${fmt(r.solved)}</td><td class="outcome-error">${fmt(r.errors)}</td><td>${fmt(r.tokens)}</td></tr>`).join('')}</tbody></table></div>`;
  }
  const ma=run.method_analysis;
  const methodPanel=ma?.usage?.runs.length===1?panel('Method Analytics','Recorded outcomes; not independent causal effects',row('Dictionary attempts',fmt(ma.dictionary.attempts))+row('Dictionary solved without recorded call',fmt(ma.dictionary.solved_without_recorded_call))+row('Deferred roadblocks',fmt(ma.deferred_roadblocks))+row('Later called',fmt(ma.deferred_called))+row('Later recorded solved',fmt(ma.deferred_recorded_solved))+row('No later call in available log',fmt(ma.not_called_in_available_log))+row('Mean / median input tokens',`${fmt(ma.input_mean)} / ${fmt(ma.input_median)}`)+row('Mean / median output tokens',`${fmt(ma.output_mean)} / ${fmt(ma.output_median)}`)+Object.entries(ma.context_levels).map(([level,v])=>row(ko()?(level==='None'?'레벨 미확인':'레벨 '+level)+' · 호출 수 / 토큰 수 / 로그상 해결 비율':'Level '+level+' calls / tokens / recorded solved rate',`${fmt(v.calls)} / ${fmt(v.tokens)} / ${pct(v.recorded_solved_rate)}`)).join('')+`<p class="subtle-note">${escapeHtml(t(ma.limitations))}</p>`,'','full'):'';
  const latency=panel('Call latency','Response or failure latency per call · Seconds',chart(m?.latency,'seconds','Call latency',{color:'var(--purple)',duration:run.duration_sec}),badge(m?.wait_sec==null?t('No data'):ko()?`총 대기 ${fmt(m.wait_sec)}초`:`${fmt(m.wait_sec)}s total wait`,'neutral'),'full');
  return `<div class="kpi-grid">${cards}</div><div class="two-col equal">${panel('Token composition','Disjoint token categories used in the cost formula',tokenBody)}${panel('Context levels','Model calls by context expansion level',levelBody)}</div>${methodPanel}${usagePanel(run)}${latency}${panel('Roadblock activity','All calls counted, including failures and retries',table,'','full')}<div class="notice">${t('The log records error outcomes without an error-type field. Timeout, rate-limit and format-error breakdowns cannot be inferred reliably.')}</div>`;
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
  const ratio=(metric,field)=>metric?.[field]==null?(ko()?'산정 불가'+(metric?.reason?' · '+t(metric.reason):''):'N/A'):
    fmt(metric[field],2)+'% · n='+metric.n_first+'/'+metric.n_baseline+
      (Math.min(metric.n_first,metric.n_baseline)<5?(ko()?' · 표본 부족':' · incomplete'):'');
  const groupName=name=>name.replace(/^smart\[/,'Smart Fuzzer [').replace(/^hyllfuzz/,'HyLLfuzz').replace(/\(missing\)$/,ko()?'(데이터 없음)':'(missing)');
  const body=pairs.map(p=>'<h3>'+escapeHtml(groupName(p.first))+' vs '+escapeHtml(groupName(p.second))+'</h3>'+
    row('Project C1 reduction',ratio(p.relative.C1_usd,'reduction_percent'))+
    row('Normalized C1 reduction',ratio(p.relative.normalized_C1_usd,'reduction_percent'))+
    row('P1 retention',ratio(p.relative.P1_branches,'retention_percent'))).join('');
  return panel('Matched comparisons','B6 independent runs · strict duration and provenance · Smart Fuzzer / HyLLfuzz',
    (study?.reviewed?badge(ui('B6 본 실험 필터 · 승인된 커밋 비교','B6 final study · reviewed commits'),'amber'):'')+
    (body||empty('No matching comparison','Check group availability, actual duration, commit and model.'))+
    issues.map(msg=>row('Selected run · B6',diagnostic(msg))).join(''),'','full');
}
function comparison() {
  const selected=runs.find(r=>r.key===activeKey)||runs[0];
  const target=selected?.meta.target;
  const conditionKey=r=>JSON.stringify(['target','duration_sec','seed_dir','commit','machine','cores','base_fuzzer'].map(k=>r.meta[k]??null).concat([r.synthetic,r.preliminary ? r.meta.run_id : null,r.duration_sec,r.reproducibility?.source_sha256??null,r.reproducibility?.explicit_parameters??null]));
  const cohort=r=>study?.cohorts[study.keys.indexOf(r.key)];
  const match=r=>cohort(selected)?cohort(r)===cohort(selected):conditionKey(r)===conditionKey(selected);
  const relevant=runs.filter(r=>r.meta.target===target && match(r) &&
    (!$('#m5-only').checked || r.meta.fuzzer!=='smart' || r.configuration.m5_only));
  const smartMethods=[...new Set(relevant.filter(r=>r.meta.fuzzer==='smart').map(methodKey))].sort();
  const cards=[['afl',null],['hyllfuzz',null],...(smartMethods.length?smartMethods:['unknown']).map(m=>['smart',m])].map(([fuzzer,methods])=> {
    const group=relevant.filter(r=>r.meta.fuzzer===fuzzer && (fuzzer!=='smart'||methodKey(r)===methods));
    const names={afl:'AFL',hyllfuzz:'HyLLfuzz',smart:'Smart Fuzzer'};
    let body=empty('No data',ko()?`선택한 조건에 맞는 ${names[fuzzer]} 실행이 없습니다.`:`No ${names[fuzzer]} run matches these conditions.`);
    if(group.length) {
      const matched=(!study || group.every(r=>cohort(r) && study.priced[study.keys.indexOf(r.key)])) && new Set(group.map(r=>r.meta.model)).size===1 && new Set(group.map(r=>r.meta.run_id)).size===group.length;
      const allCosts=matched && group.every(r=>!r.stale && r.state==='completed' && r.metrics?.cost_usd!=null);
      const allCalls=matched && group.every(r=>!r.stale && r.metrics!=null && r.state==='completed' && r.log_state==='ok');
      body=`<div class="metric-large">${allCosts?money(group.reduce((n,r)=>n+r.metrics.cost_usd,0)):missing()}</div><p class="subtle-note">${ko()?`API 환산 비용 합계 · 실행 ${group.length}회`:`Total API equivalent cost · ${group.length} loaded run${group.length===1?'':'s'}`}</p>`+row('Total recorded calls',allCalls?fmt(group.reduce((n,r)=>n+r.metrics.calls,0)):null)+row('Runs with P1 measurement',`${group.filter(r=>r.p1).length} / ${group.length}`);
    }
    return `<section class="panel compare-card ${fuzzer}"><span class="compare-label">${t(fuzzer==='afl'?'Fuzzer baseline':fuzzer==='hyllfuzz'?'LLM baseline':'Optimized strategy')}</span><h2>${names[fuzzer]}</h2>${methods?`<p class="subtle-note">${t('Methods')} · ${escapeHtml(t(methods))}</p>`:''}${body}</section>`;
  }).join('');
  const table=`<div class="table-wrap"><table><thead><tr><th>${t('Run')}</th><th>${t('Fuzzer')}</th><th>${t('Duration')}</th><th>${t('Calls')}</th><th>${t('Tokens')}</th><th>${t('API cost')}</th><th>${t('P1 branches covered')}</th><th>${t('Execution / data quality')}</th></tr></thead><tbody>${relevant.map(r=>`<tr><td class="mono">${escapeHtml(r.label)}</td><td>${show(fuzzerName(r.meta.fuzzer))}</td><td>${time(r.duration_sec)}</td><td>${fmt(r.metrics?.calls)}</td><td>${fmt(r.metrics?.tokens.total)}</td><td>${money(r.metrics?.cost_usd)}</td><td>${r.p1?`${fmt(r.p1.covered)} / ${fmt(r.p1.total)} (${fmt(r.p1.percent,2)}%)`:missing()}</td><td>${badge(statusLabel(r),'neutral')} ${badge(r.runner_status==='absent'?'No B5 status':`B5: ${t(r.runner_status)}`,'neutral')} ${badge(r.warnings.length?'Review warnings':'Available',r.warnings.length?'amber':'')}</td></tr>`).join('')}</tbody></table></div>`;
  const condition=`<div class="table-wrap"><table><thead><tr><th>${t('Run')}</th><th>${t('Model / base')}</th><th>${t('Methods')}</th><th>${t('Cores')}</th><th>${t('Seed source')}</th><th>${t('Machine')}</th><th>${t('Commit')}</th><th>${t('P1 source')}</th></tr></thead><tbody>${relevant.map(r=>`<tr><td class="mono">${escapeHtml(r.label)}</td><td>${show(r.meta.model)}<br><span class="muted">${show(r.meta.base_fuzzer)}</span></td><td>${r.meta.methods&&typeof r.meta.methods==='object'?escapeHtml(Object.entries(r.meta.methods).map(([k,v])=>`${k}: ${ko()?(v===true?'켬':'끔'):(v===true?'on':'off')}`).join(', ')):missing()}</td><td>${show(r.meta.cores)}</td><td>${show(r.meta.seed_dir)}</td><td>${show(r.meta.machine)}</td><td class="mono">${show(r.meta.commit)}</td><td>${show(r.p1?.source)}</td></tr>`).join('')}</tbody></table></div>`;
  return `<div class="notice">${ko()?'대상':'Target'} <strong>${escapeHtml(targetName(target)||t('No data'))}</strong> · ${ko()?'실행 시간, 시드 경로, 커밋, 장비 등 조건이 일치하는 실행만 표시합니다. Smart Fuzzer는 방법별로 구분합니다. 미완료 실행이 있으면 비용 합계를 표시하지 않습니다. LLM 로그가 없는 AFL 등은 데이터 없음으로 표시합니다. 단순 합계로 통계적 유의성을 판단할 수 없습니다.':'Only runs with matching conditions are shown. Raw totals do not establish statistical significance. Smart Fuzzer configurations are separate. Incomplete runs suppress group cost totals. Check model, seeds, hardware, cores and duration. Missing LLM logs display as “No data”, including AFL-only runs.'}</div><div class="compare-grid">${cards}</div>${studyPanel(selected)}${panel('Run comparison','P1 requires complete and consistent B4 artifacts; failed runs are excluded',table,'','full')}${panel('Experimental conditions','Inspect the recorded conditions before drawing conclusions',condition,'','full')}`;
}
function render() {
  const editing=document.activeElement?.id==='minutes' && currentPage==='overview';
  const draft=editing?$('#minutes').value:null;
  const run=runs.find(r=>r.key===activeKey)||runs[0];
  const page=pages[currentPage].map(t);
  $('#page-title').textContent=page[1];$('#page-subtitle').textContent=page[2];$('#breadcrumb').textContent=page[0];
  document.title=`${page[0]} · Smart Fuzzer`;
  document.querySelectorAll('nav a').forEach(a=>{a.classList.toggle('active',a.dataset.page===currentPage);if(a.dataset.page===currentPage)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
  if(!run) {
    charts=[];$('#run-context').textContent='';$('#diagnostics').hidden=true;
    $('#content').innerHTML=loading?`<div class="loading">${t('Reading experiment artifacts…')}</div>`:empty('No experiments loaded','Waiting for experiment files.');
    return;
  }
  const fixture=run.synthetic;
  $('#run-context').innerHTML=(run.configuration.m5_only?badge('M5 ONLY','neutral'):'')+(run.preliminary?badge('Candidate / preliminary','amber'):run.meta.inferred_path?badge(ui('폴더 기준','From folder'),'amber'):'')+badge(statusLabel(run),run.stale?'amber':'neutral')+badge(run.runner_status==='absent'?'No B5 status':`B5: ${t(run.runner_status)}`,'neutral')+`<span><strong>${escapeHtml(targetName(run.meta.target)||t('No target'))}</strong> / ${escapeHtml(fuzzerName(run.meta.fuzzer)||t('No fuzzer'))}</span><span class="context-sep"></span><span>${t('Run')} <strong>${escapeHtml(run.meta.inferred_path&&/^\d+$/.test(run.label)?ui(Number(run.label)+'회차','Run '+Number(run.label)):run.label)}</strong></span><span class="context-sep"></span><span>${escapeHtml(run.meta.start_ts||t('Start time unavailable'))}</span>`+(fixture?badge('SYNTHETIC FIXTURE','amber'):'')+(run.log_state==='partial'?badge('PARTIAL LOG','amber'):'');

  const expanded=$('#advanced')?.open;
  charts=[];
  $('#content').innerHTML=currentPage==='overview'?overview(run):currentPage==='analytics'?
    analytics(run)+`<details id="advanced" ${expanded?'open':''}><summary>${ui('고급 분석 · 판정 로그 및 실행 상세','Advanced · verdict log and run details')}</summary>${archivedOverview(run)}</details>`:comparison();
  if($('#advanced')) $('#advanced').ontoggle=drawCharts;
  if($('#axis')) $('#axis').onchange=e=>{axisMode=e.target.value;render();};
  if(editing && $('#minutes')) {$('#minutes').value=draft;$('#minutes').focus({preventScroll:true});}
  if($('#minutes')) $('#minutes').onchange=e=>{
    if(e.target.value && e.target.checkValidity())customMinutes=Number(e.target.value);
    e.target.blur();render();
  };
  document.querySelectorAll('.crash').forEach(el=>el.ontoggle=()=>{
    const id=run.key+run.crashes.items[Number(el.dataset.index)].name;
    if(el.open) selectedCrash=id;
    else if(selectedCrash===id)selectedCrash=null;
  });
  drawCharts();
  const warnings=currentPage==='comparison'?runs.filter(r=>r.meta.target===run.meta.target).flatMap(r=>r.warnings.map(w=>`${r.label}: ${diagnostic(w)}`)):run.warnings.map(diagnostic);
  $('#diagnostics').hidden=!warnings.length;
  $('#diagnostics summary').textContent=ko()?`데이터 품질 경고 ${warnings.length}건 · 유효한 기록은 계속 표시합니다`:`${warnings.length} data quality warning${warnings.length===1?'':'s'} · Valid records remain available`;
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
    lastUpdate=new Date().toLocaleTimeString('en-GB');
    refreshError=null;
    loading=false;
    renderStatus();
    render();
  } catch(error) {
    refreshError=error;
    loading=false;
    renderStatus();
    if(!runs.length) render();
  } finally {inFlight=false;$('#refresh').disabled=false;}
}
function updatePicker() {
  const filter=$('#m5-only');
  const target=$('#target-select'), chosen=target.value;
  const names=[...new Set(runs.map(r=>r.meta.target).filter(Boolean))].sort();
  target.innerHTML=`<option value="">${t('All targets')}</option>`+names.map(n=>`<option value="${escapeHtml(n)}">${escapeHtml(targetName(n))}</option>`).join('');
  target.value=names.includes(chosen)?chosen:'';
  const matches=runs.filter(r=>!target.value || r.meta.target===target.value);
  filter.disabled=!matches.some(r=>r.configuration.m5_only);
  if(filter.disabled) filter.checked=false;
  const visible=matches.filter(r=>!filter.checked || r.configuration.m5_only);
  activeKey=visible.some(r=>r.key===activeKey)?activeKey:visible[0]?.key;
  $('#run-select').innerHTML=visible.map(r=>`<option value="${escapeHtml(r.key)}">${escapeHtml(r.label)}</option>`).join('');
  $('#run-select').value=activeKey;
}
let loading=true, lastUpdate=null, refreshError=null;
function renderStatus() {
  const alert=$('#connection-error');
  alert.hidden=!refreshError;
  if(refreshError) {
    const reason=refreshError.name==='TimeoutError'?'응답 시간 초과':/^HTTP [0-9]+$/.test(refreshError.message)?refreshError.message:'서버 응답 오류';
    alert.textContent=ko()?`갱신 실패(${reason}). ${runs.length?'마지막 데이터를 유지합니다. ':''}자동으로 다시 시도합니다.`:
      `Unable to refresh data (${refreshError.message}). Retrying automatically.`;
  }
  $('#refresh-status').textContent=refreshError?t('Connection interrupted'):!lastUpdate?t('Connecting'):
    ko()?`${lastUpdate} 갱신 · 5초 주기`:`Updated ${lastUpdate} · 5s refresh`;
}
const staticLabels=Array.from(document.querySelectorAll('[data-ui]'),el=>[el,el.textContent]);
const labelled=Array.from(document.querySelectorAll('nav, #refresh, #target-select, #run-select'),el=>[el,el.getAttribute('aria-label')]);
function applyLanguage() {
  document.documentElement.lang=language;
  for(const [el,key] of staticLabels) el.textContent=key==='M5 runs only'&&!ko()?'M5 ONLY':t(key);
  for(const [el,key] of labelled) el.setAttribute('aria-label',t(key));
  $('#refresh').title=t('Refresh experiment data');
  $('#language').textContent=ko()?'English':'한국어';
  $('#language').setAttribute('aria-label',t('Language')+' · '+$('#language').textContent);
  if(loading) {
    $('#target-select option').textContent=t('All targets');
    $('#run-select option').textContent=t('Loading experiments…');
  } else updatePicker();
  renderStatus();
  render();
}
$('#language').addEventListener('click',()=>{
  language=ko()?'en':'ko';
  try {localStorage.setItem('hyll.language',language);} catch { /* In-page selection still works. */ }
  applyLanguage();
});
$('#target-select').addEventListener('change',()=>{updatePicker();render();});
$('#m5-only').addEventListener('change',()=>{updatePicker();render();});
function navigate(){currentPage=location.hash.slice(1) in pages?location.hash.slice(1):'overview';render();if(currentPage==='comparison') refreshStudy();}
$('#refresh').addEventListener('click',refresh);
$('#run-select').addEventListener('change',event=>{activeKey=event.target.value;render();});
window.addEventListener('hashchange',navigate);
window.addEventListener('resize',drawCharts);
currentPage=location.hash.slice(1) in pages?location.hash.slice(1):'overview';
applyLanguage();
refresh();setInterval(()=>{if(!document.hidden)refresh();},5000);
