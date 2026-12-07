/* UniView investigation surface. Every scope-changing action is persisted
 * through /uniview/action; plots are projections of returned operator outputs. */
(() => {
  'use strict';
  const el = id => document.getElementById(id);
  const names = {spatial:'River-network evidence',time:'Time trends',metric:'Evidence assessment',relation:'Source records',resources:'Resource map'};
  const palette = ['#197c91','#df8b45','#8370be','#3d957a','#c46a7a','#697a94'];
  const metricNames = {observedNH3N:'Ammonia nitrogen (NH3-N)',observedTN:'Total nitrogen (TN)',observedDO:'Dissolved oxygen (DO)',observedChlorophyllA:'Chlorophyll-a',observedWaterTemperature:'Water temperature',followupNH3N:'NH3-N follow-up',followupDO:'DO follow-up',conductivity:'Conductivity',chloride:'Chloride',NH3N_TN_Ratio:'NH3-N / TN',dischargeNH3N:'Outlet NH3-N',dischargeTN:'Outlet TN',sampleNH3N:'Sample NH3-N'};
  let mode = 'resources', busy = false, inspect = null, summaryPending = false, answerPending = false, chartMetric = 'observedNH3N', graphScale = 1, graphOffset = {x:0,y:0}, graphPositions = null, layoutRun = 0;
  let lastGraph = null, lastSummary = null, sourceSelection = new Set();
  let spatialPositions=new Map(),spatialSession=null,spatialLayoutSignature='';
  let resourceRevealed=new Set(),graphClickTimer=null,suppressGraphClick=false;
  let viewWarmupGeneration=0,activeGraphDatabase=null,graphLoadGeneration=0;
  const warmingViews=new Map();
  const old = el('view-uniview');
  const legacy = document.createElement('div');
  legacy.className = 'uv-legacy';
  while(old.firstChild) legacy.append(old.firstChild);
  old.append(legacy);
  const root = document.createElement('div'); root.id = 'uv-workbench'; old.prepend(root);
  const modal = document.createElement('dialog'); modal.id = 'uv-dialog'; document.body.append(modal);
  modal.addEventListener('click',e=>{if(e.target===modal)modal.close()});
  const h = esc;
  function labels(){return new Map((fullGraph?.nodes||[]).map(n=>[n.id,n.label]));}
  function catalog(){return univiewState?.ontology_catalog || result?.ontology_catalog || {};}
  function entityClasses(n){const declared=(n.properties||[]).map(p=>p.class).filter(Boolean);return declared.length?declared:n.class_uris||[];}
  function ontologyKind(n){
    if(n.aggregate)return 'aggregate';
    const types=entityClasses(n).map(x=>String(x).split(/[\/#]/).pop().replace(/^demo10_/,'')).join(' ');
    if(/MonitoringStation/.test(types))return 'station';
    if(/RiverReach/.test(types))return 'river';
    if(/DischargeOutlet|PumpStation|AgriculturalDrain|RainwaterOutlet|SourceEntity/.test(types))return 'source';
    if(/Enterprise|OperatingOrganization/.test(types))return 'organization';
    if(/Facility|FlowMeter|Valve|AutomaticSampler/.test(types))return 'facility';
    if(/EnvironmentalIndicator|Threshold|Vocabulary|DefinedClass/.test(types))return 'knowledge';
    if(/Observation|WaterSample|OperationRecord|ResponseAction|RecordStatement|SourceDocument/.test(types))return 'record';
    return 'other';
  }
  const ontologyVisuals={
    source:{symbol:'↗',label:'Outlets & sources',color:'#d98057'},
    river:{symbol:'≈',label:'River reaches',color:'#5b9ac0'},
    station:{symbol:'⌖',label:'Monitoring stations',color:'#198d86'},
    organization:{symbol:'◉',label:'Organizations',color:'#6276bd'},
    facility:{symbol:'◆',label:'Facilities & equipment',color:'#8d70b8'},
    knowledge:{symbol:'●',label:'Indicators & rules',color:'#bf8b31'},
    record:{symbol:'◌',label:'Records & samples',color:'#6f9da0'},
    other:{symbol:'◇',label:'Other entities',color:'#7c96a2'},
  };
  const propertyUnits={
    'Discharge flow':'m³/h','River kilometer':'km','Outlet NH3-N':'mg/L','Outlet TN':'mg/L',
    'Sample NH3-N':'mg/L','Sample TN':'mg/L','Observed NH3-N':'mg/L','Observed TN':'mg/L',
    'Observed DO':'mg/L','Conductivity':'mS/cm','Chloride':'mg/L','Observed chlorophyll-a':'μg/L'
  };
  function nodeProperties(n){
    const unique=new Map();
    for(const item of n.properties||[]){
      if(!item?.predicate||item.value===undefined||item.value===null)continue;
      const key=`${item.predicate}|${item.value}|${item.source_title||''}`;
      if(!unique.has(key))unique.set(key,item);
    }
    return [...unique.values()].slice(0,16);
  }
  function propertyValue(item){
    const value=String(item.value);
    if(item.predicate==='Travel time to control point'&&value.includes('|'))return value.replace('|',' · ');
    const unit=propertyUnits[item.predicate]||'';
    return `${value}${unit&&/^[-+]?\d+(\.\d+)?$/.test(value)?` ${unit}`:''}`;
  }
  function isExplorable(n){
    if(typeof n.is_explorable==='boolean')return n.is_explorable;
    if(n.kind==='Value')return false;
    const parents=new Map((catalog().atomic_classes||[]).map(c=>[c.id,c.parent]));
    return !entityClasses(n).some(type=>{const seen=new Set();while(type&&!seen.has(type)){if(type==='ValueEntity')return true;seen.add(type);type=parents.get(type);}return false;});
  }
  function isDetailRecord(n){return entityClasses(n).some(type=>['Observation','ResponseAction','WaterSample','CalibrationSample','OperationRecord','FieldInspection'].includes(type));}
  function relationLabel(id){return [...(catalog().relations||[]),...(catalog().attributes||[])].find(r=>r.id===id)?.label || id;}
  function availableMetrics(){return [...new Set((joined().observations||[]).map(r=>normalizedMetric(r.metric)))];}
  function stations(){return (fullGraph?.nodes||[]).filter(n=>/^S-[A-Z0-9]+$/.test(n.label)).map(n=>n.label).sort();}
  function sourceWhy(id){const row=(univiewState?.source_selection||[]).find(item=>item.document_id===id);if(!row)return 'Manual or inherited source scope';const reasons=row.reasons||[];if(reasons.some(reason=>reason==='ontology_required_scope'))return 'Ontology-required evidence';return reasons.map(reason=>reason.startsWith('dense_hybrid')?'Embedding Top-10 + ontology contract':reason.startsWith('lexical_fallback')?'Lexical Top-10 fallback + ontology contract':reason==='spatial_station_monitoring'?'Monitoring record for a station visible in the river-network graph':reason).join(' · ');}
  function joined(){return univiewState?.shared_results?.join || {};}
  function pathText(path){return path.nodes.join(joined().spatial_query?.direction==='upstream'?' ← ':' → ');}
  function questionPaths(){
    const paths=joined().paths||[],plan=univiewState?.query_plan;
    if(!plan?.requires_source_attribution)return paths;
    const candidateTargets=(univiewState.diagnosis?.assessment?.candidates||[]).map(c=>c.target);
    const targets=new Set(candidateTargets.length?candidateTargets:plan.target_entities.filter(t=>/^S-/.test(t)));
    return targets.size?paths.filter(p=>targets.has(p.nodes[p.nodes.length-1])):paths;
  }
  function scopeBlocked(){return univiewState?.query_plan?.scope_status&&univiewState.query_plan.scope_status!=='ready';}
  function questionChanged(){return univiewState&&el('question').value.trim()!==univiewState.question;}
  function isDirectLookup(){return univiewState?.query_plan?.workflow==='direct_lookup';}
  function stateStatus(){if(!univiewState)return 'Ready to prepare from the question';if(questionChanged())return 'Question changed · start investigation to refresh';if(scopeBlocked())return 'No evidence scope is available yet';if(!univiewState.active_view)return 'Investigation is ready';if(summaryPending)return 'Preparing investigation conclusion';if(answerPending)return 'Answering the original question';if(univiewState.query_plan.analysis_kind==='spatial')return 'Spatial query completed · answer is ready';return univiewState.diagnosis?.gaps?.length?'Evidence gaps remain':univiewState.diagnosis?.assessment?.conflicts?.length?'Comparison completed · data conflicts remain':'Comparison completed · conclusion is ready';}
  function message(text,error=false){el('uv-feedback').textContent=text;el('uv-feedback').classList.toggle('error',error);}
  async function api(path,body){const r=await fetch('/api/demo/uniview/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(d.detail||'Operation failed');return d;}
  async function readApi(path){const r=await fetch('/api/demo/uniview/'+path);const d=await r.json();if(!r.ok)throw Error(d.detail||'Read failed');return d;}
  const currentBusinessDatabase='uniview_current';
  function selectedBusinessDatabase(){return el('business-database-select')?.value||currentBusinessDatabase;}
  async function loadBusinessGraph(databaseId){
    const id=databaseId||currentBusinessDatabase,request=++graphLoadGeneration;
    try{
      const response=await fetch(`/api/demo/business/databases/${encodeURIComponent(id)}/graph`,{cache:'no-store'});
      const graph=await response.json();if(!response.ok)throw Error(graph.detail||'Unable to load the selected database graph.');
      if(request!==graphLoadGeneration||selectedBusinessDatabase()!==id)return;
      const changed=activeGraphDatabase!==id;
      fullGraph=graph;activeGraphDatabase=id;resourceRevealed=new Set();graphPositions=null;spatialPositions=new Map();inspect=null;graphScale=1;graphOffset={x:0,y:0};
      if(changed){univiewState=null;lastSummary=null;answerPending=false;}
      mode='resources';
      render();
    }catch(error){if(selectedBusinessDatabase()===id)message(error.message,true);}
  }
  async function loadBusinessDatabases(){
    const select=el('business-database-select'),state=el('business-database-state');if(!select)return;
    const remembered=localStorage.getItem('uniview-business-database')||currentBusinessDatabase;
    try{
      const response=await fetch('/api/demo/business/databases');const payload=await response.json();if(!response.ok)throw Error(payload.detail||'Unable to load business databases');
      const databases=payload.databases||[];
      select.innerHTML=databases.map(database=>`<option value="${h(database.id)}">${h(database.name)} · ${h(database.database_name)}</option>`).join('');
      select.value=databases.some(database=>database.id===remembered)?remembered:(payload.default_database_id||currentBusinessDatabase);
      const describe=()=>{state.textContent='';};
      describe();
      select.onchange=()=>{localStorage.setItem('uniview-business-database',select.value);describe();window.dispatchEvent(new CustomEvent('businessdatabasechange',{detail:{databaseId:select.value,source:'query'}}));};
      // A remembered isolated database must drive the graph immediately;
      // merely selecting its option while the legacy overview is loading
      // leaves the operational graph on screen under the wrong label.
      if(select.value!==currentBusinessDatabase)await loadBusinessGraph(select.value);
    }catch(error){state.textContent=error.message;select.innerHTML='<option value="uniview_current">Current UniView business database</option>';}
  }
  window.addEventListener('businessdatabaseschanged',()=>loadBusinessDatabases());
  window.addEventListener('businessdatabasechange',event=>loadBusinessGraph(event.detail?.databaseId||selectedBusinessDatabase()));
  function invalidateViewWarmup(){viewWarmupGeneration+=1;warmingViews.clear();}
  function showCachedView(view){
    mode=view;inspect=null;
    lastSummary={...univiewState.views[view],computed_nodes:[],reused_nodes:['scan','semantic-map','valid-filter','join',view],elapsed_ms:0};
    render();
    message(`${names[view]} shown immediately from the shared evidence state`);
  }
  async function prewarmViews(){
    const sessionId=univiewState?.session_id,generation=viewWarmupGeneration;
    if(!sessionId||isDirectLookup())return;
    for(const view of ['time','metric','relation']){
      if(generation!==viewWarmupGeneration||univiewState?.session_id!==sessionId)return;
      if(univiewState?.views?.[view])continue;
      const pending=api('execute',{session_id:sessionId,view,operation:'background_projection_warmup'});
      warmingViews.set(view,{pending,sessionId,generation});
      try{
        const d=await pending;
        if(generation===viewWarmupGeneration&&univiewState?.session_id===sessionId)univiewState=d.state;
      }catch(error){
        // Background preparation is optional. A later explicit view request
        // still uses the normal execution path and reports any real error.
      }finally{
        const active=warmingViews.get(view);
        if(active?.pending===pending)warmingViews.delete(view);
      }
    }
  }
  async function task(fn){if(busy)return;busy=true;render();message('Running · updating the investigation state and evidence…');try{await fn();}catch(e){message(e.message,true);}finally{busy=false;renderControls();}}
  async function start(){const question=el('question').value.trim();if(question.length<4)return;const databaseId=selectedBusinessDatabase();await task(async()=>{
    // The first visible state must match the first investigation operation.
    // Time and the other projections are warmed in the background only; they
    // must never replace the river-network view while a new investigation is
    // being created.
    invalidateViewWarmup();univiewState=null;inspect=null;lastSummary=null;answerPending=false;mode='spatial';++layoutRun;render();
    univiewState=await api('session',{question,database_id:databaseId});inspect=null;const direct=isDirectLookup();mode=direct?(univiewState.query_plan.analysis_kind==='spatial'?'spatial':'relation'):univiewState.query_plan.analysis_kind==='spatial'||univiewState.query_plan.requires_source_attribution?'spatial':'time';lastSummary=null;
    graphScale=1;graphOffset={x:0,y:0};
    chartMetric=univiewState.query_plan.attributes.find(m=>m.startsWith('observed'))||'observedNH3N';
    render();message(direct?'Preparing the direct answer and its source records…':'Preparing the shared evidence scope and the initial candidate comparison…');
    await execute(direct?mode:'spatial','automatic_investigation',true);
    if(!direct)void prewarmViews();
    requestAnswer();
  });}
  function requestAnswer(){
    const conclusion=univiewState?.diagnosis?.conclusion;
    if(!conclusion||conclusion.llm_answer||answerPending)return;
    const sessionId=univiewState.session_id;
    answerPending=!scopeBlocked();
    render();
    message(scopeBlocked()?univiewState.query_plan.scope_reason:univiewState.query_plan.analysis_kind==='spatial'?'River-network query completed · DeepSeek is preparing the answer from the registered locations; all views remain available.':univiewState.query_plan.requires_source_attribution?'Evidence chain completed · DeepSeek is preparing the written answer; all views remain available.':'Monitoring query completed · DeepSeek is preparing the written answer; all views remain available.');
    readApi(`session/${sessionId}/answer`).then(answer=>{
      if(!univiewState||univiewState.session_id!==sessionId)return;
      univiewState.diagnosis.conclusion.llm_answer=answer;
      answerPending=false;
      render();
      const modeText=answer.mode==='llm'?'DeepSeek answered the original question from investigation evidence':'The current evidence scope has been explained';
      message(`${modeText} · ${answer.citations?.length||0} traceable source documents`);
    }).catch(error=>{
      if(!univiewState||univiewState.session_id!==sessionId)return;
      answerPending=false;render();message(`The evidence conclusion is retained, but the question answer is unavailable: ${error.message}`,true);
    });
  }
  async function execute(view,operation='switch_view',deferAnswer=false){
    // Switching among projections must not re-run the shared evidence graph.
    // The server clears ``views`` whenever scope, sources, ontology choices,
    // or time bounds change, so this is safe only for an unchanged session.
    if(univiewState?.views?.[view]){showCachedView(view);return;}
    const warmup=warmingViews.get(view);
    if(warmup&&warmup.sessionId===univiewState?.session_id&&warmup.generation===viewWarmupGeneration){
      const d=await warmup.pending;
      if(warmup.generation===viewWarmupGeneration&&univiewState?.session_id===warmup.sessionId){univiewState=d.state;showCachedView(view);return;}
    }
    if(view==='time'&&availableMetrics().length&&!availableMetrics().includes(chartMetric))chartMetric=availableMetrics()[0];
    const previous = {paths:joined().paths?.length||0,rows:joined().observations?.length||0};
    const d=await api('execute',{session_id:univiewState.session_id,view,operation});
    univiewState=d.state;mode=view;
    lastSummary={...d.result,deltaPaths:(joined().paths?.length||0)-previous.paths,deltaRows:(joined().observations?.length||0)-previous.rows};
    render();
    message(`${names[view]} updated · ${d.result.computed_nodes.length} operators computed and ${d.result.reused_nodes.length} reused · ${d.result.elapsed_ms} ms`);
    if(!deferAnswer)requestAnswer();
  }
  async function action(action,payload,view=mode==='resources'?'spatial':mode){
    invalidateViewWarmup();await task(async()=>{univiewState=await api('action',{session_id:univiewState.session_id,action,payload});answerPending=false;inspect=null;await execute(view,action);void prewarmViews();});
  }
  async function explore(payload){
    if(!univiewState||busy)return;
    invalidateViewWarmup();busy=true;renderControls();
    try{univiewState=await api('action',{session_id:univiewState.session_id,action:'explore',payload});mode='spatial';render();message('Spatial exploration updated; the observation scope, evidence query, and answer are retained.');}catch(error){message(error.message,true);}finally{busy=false;renderControls();}
  }
  function renderControls(){root.querySelectorAll('button[data-write],input[data-write]').forEach(b=>b.disabled=busy);el('query-run').disabled=busy;el('run').disabled=busy;const select=el('business-database-select');if(select)select.disabled=busy;}
  function coverageMetricText(c){
    const metrics=c?.metric_sample_times||{},items=Object.entries(metrics).filter(([,count])=>count).map(([metric,count])=>`${metricNames[metric]||metric}: ${count} timestamps`);
    const primary=items.join(' · ')||`${c?.sample_times||0} timestamps`;
    const extra=Math.max(0,(c?.sample_times||0)-(c?.primary_metric_times||0));
    return `${primary}${extra?`; ${extra} timestamps for other indicators`:''}`;
  }
  function stationRoleItem(c,f,actionLabel,showReason=true){
    const active=(f.stations||[]).includes(c.station);
    return `<p class="uv-scope-station"><strong>${h(c.station)}</strong><small>NH3-N${active?' · included':''}</small>${showReason?`<em>${h(c.reason||'')}</em>`:''}${!active&&actionLabel?`<button class="uv-link" data-add-station="${h(c.station)}">${h(actionLabel)} →</button>`:''}</p>`;
  }
  function selectedComparisonStations(s,f,coverage){
    const targets=new Set((s?.query_plan?.target_entities||[]).filter(x=>/^S-/.test(x)));
    return (f.stations||[]).filter(station=>!targets.has(station)).map(station=>{
      const item=coverage.find(row=>row.station===station);
      const role=item?.role==='upstream_control'?'Upstream control':item?.role==='downstream_validation'?'Downstream validation':'Comparison station';
      return `<p class="uv-scope-station uv-active-comparison"><strong>${h(station)}</strong><small>${role} · added by you</small><button class="uv-link" data-remove-station="${h(station)}">Remove</button></p>`;
    }).join('');
  }
  function candidatePanel(s,f){
    const candidates=s?.diagnosis?.assessment?.candidates||[];
    if(!candidates.length)return '';
    const status={supported:'Strong support',downgraded:'Not supported as the main source',excluded:'Excluded',unresolved:'Not yet determined'};
    const selected=new Set(f.candidate_sources||[]);
    const allSelected=selected.size===0;
    return `<section class="uv-candidates"><label class="uv-field-label">Operational candidate explanations</label>${candidates.map(c=>`<label class="uv-candidate-row"><input type="checkbox" data-candidate="${h(c.source)}" ${(allSelected||selected.has(c.source))?'checked':''}><span><b>${h(c.source)}</b><small class="${h(c.status)}">${h(status[c.status]||c.verdict)}</small></span></label>`).join('')}</section>`;
  }
  function scopePanel(s){
    if(s?.query_plan.analysis_kind==='knowledge'&&!questionChanged())return `<aside class="uv-left"><div class="uv-section-label">01 / AUTOMATIC PREPARATION</div><h2>Document question</h2><p>Definitions, indicators, and factual background are retrieved directly from the question.</p><div class="uv-auto-scope"><b>Retrieval topic</b><p>${h(s.question)}</p><b>Triple-retrieval source scope</b><p>${s.query_plan.document_passages.length} relevant passages · ${s.selected_documents.length} documents</p></div><details class="uv-advanced-scope"><summary>Adjust investigation scope</summary><details class="uv-scope-advanced-options"><summary>Advanced options</summary><button class="uv-link" data-uv="ontology">Adjust ontology view</button><button class="uv-link" data-uv="sources">Review selected sources</button></details></details></aside>`;
    if(questionChanged())return '<aside class="uv-left"><div class="uv-section-label">01 / AUTOMATIC PREPARATION</div><h2>Question changed</h2><p class="uv-muted">Start investigation to select documents, monitoring records, and comparisons for the revised question.</p></aside>';
    if(s?.query_plan.analysis_kind==='spatial')return `<aside class="uv-left"><div class="uv-section-label">01 / AUTOMATIC PREPARATION</div><h2>Spatial query</h2><div class="uv-auto-scope"><b>Requested objects</b><p>${h(s.query_plan.target_entities.join(', '))}</p><b>Triple-retrieval source scope</b><p>${s.selected_documents.length} selected documents</p></div><details class="uv-advanced-scope"><summary>Adjust investigation scope</summary><details class="uv-scope-advanced-options"><summary>Advanced options</summary><button class="uv-link" data-uv="ontology">Adjust ontology view</button><button class="uv-link" data-uv="sources">Adjust source documents</button><button class="uv-link" data-uv="entities">Adjust visible graph entities</button></details></details></aside>`;
    const f=s?.filters||{},coverage=(s?.retrieved_scope||s?.recommended_scope||{}).station_coverage||[],namedStations=(s?.query_plan?.target_entities||[]).filter(x=>/^S-/.test(x)),sourceOnly=!!(s?.query_plan?.requires_source_attribution&&!namedStations.length&&s?.query_plan?.target_entities?.length),stationList=[...new Set([...(f.stations||[]),...namedStations])];
    const stationSummary=stationList.length?`<div class="uv-station-summary">${stationList.map(station=>`<span>${h(station)}</span>`).join('')}</div>`:'<p class="uv-muted">No monitoring station selected.</p>';
    return `<aside class="uv-left"><div class="uv-section-label">01 / AUTOMATIC PREPARATION</div><h2>Investigation scope</h2><div class="uv-auto-scope"><b>${sourceOnly?'Exploration object':'Investigation target'}</b><p>${h((s?.query_plan?.target_entities||[]).join(', ')||(s?.query_plan?.scope_status==='ready'?'Monitoring scope named in the question':s?'No investigation object matched':'Awaiting question'))}</p>${sourceOnly?'<p>Choose a monitoring station in Adjust investigation scope.</p>':stationSummary}<b>Triple-retrieval source scope</b><button class="uv-sources-count" data-uv="sources">${s?s.selected_documents.length:'—'} documents</button></div>
    <details class="uv-advanced-scope"><summary>Adjust investigation scope</summary><label class="uv-field-label">Monitoring stations</label><div class="uv-stations">${stations().map(x=>{const c=coverage.find(c=>c.station===x);return `<label><input type="checkbox" data-station="${h(x)}" ${(f.stations||[]).includes(x)?'checked':''} ${!s?'disabled':''}><span>${h(x)}</span></label>`;}).join('')}</div><label class="uv-field-label" for="uv-start">Observation start</label><input id="uv-start" type="datetime-local" value="${h(f.time_start||'')}" ${!s?'disabled':''}><label class="uv-field-label" for="uv-end">Observation end</label><input id="uv-end" type="datetime-local" value="${h(f.time_end||'')}" ${!s?'disabled':''}>${candidatePanel(s,f)}<button class="uv-primary uv-full" data-uv="apply" data-write ${!s?'disabled':''}>Apply scope and re-run</button><details class="uv-scope-advanced-options"><summary>Advanced options</summary><button class="uv-link" data-uv="ontology">Adjust ontology view</button><button class="uv-link" data-uv="sources">Adjust source documents</button><button class="uv-link" data-uv="entities" ${!s?'disabled':''}>Adjust visible graph entities</button></details></details></aside>`;
  }
  function render(){
    if(fullGraph&&result?.documents){
      const documentCount=fullGraph.summary.document_count??result.documents.length;
      el('corpus-meta').textContent=`${documentCount} documents · ${fullGraph.nodes.length} entities · ${fullGraph.summary.source_triples} facts`;
      el('corpus-counts').textContent=`${documentCount} DOCUMENTS · ${fullGraph.summary.source_triples} CLAIMS`;
      el('side-status').textContent='Corpus ready · sources traceable';
    }
    const s=univiewState,f=s?.filters||{},j=joined(),d=questionChanged()?undefined:s?.diagnosis,direct=isDirectLookup(),answerReady=!!d?.conclusion?.llm_answer&&d.conclusion.llm_answer.mode!=='answer_unavailable';
    root.classList.toggle('uv-show-resources',mode==='resources');
    root.innerHTML=`
    <div class="uv-layout">
      ${scopePanel(s)}
      <section class="uv-center"><div class="uv-viewbar">${direct?`<div><span class="uv-section-label">DIRECT EVIDENCE LOOKUP</span></div><div><button data-uv="sources">Sources ${s?`<b>${s.selected_documents.length}</b>`:''}</button></div>`:`<div>${['spatial','time','relation','metric'].map(v=>`<button class="${mode===v?'active':''}" data-view-mode="${v}" data-write>${names[v]}</button>`).join('')}</div><div><button class="${mode==='resources'?'active':''}" data-view-mode="resources">Resource map</button><button data-uv="undo" data-write ${!s?.checkpoints?.length?'disabled':''}>Undo</button><button data-uv="sources">Sources ${s?`<b>${s.selected_documents.length}</b>`:''}</button></div>`}</div>
      <div class="uv-canvas-heading"><div><span class="uv-section-label">02 / ${mode==='resources'?'EXPLORE RESOURCES':direct?'DIRECT ANSWER':'OBSERVE EVIDENCE'}</span><h2>${direct?'Direct answer':names[mode]}</h2><p>${subtitle()}</p></div><div class="uv-chart-tools">${!direct&&mode==='time'?`<select id="uv-metric" aria-label="Current indicator">${(availableMetrics().length?availableMetrics():[chartMetric]).map(k=>`<option value="${k}" ${chartMetric===k?'selected':''}>${metricNames[k]||k}</option>`).join('')}</select>`:''}</div></div>
      <div id="uv-visual" class="uv-visual"></div>
      <div class="uv-visual-footer"><span>${direct?'Open a document ID to inspect the original record.':mode==='resources'?'Drag to pan · scroll to zoom · click to focus · double-click to reveal two hops':mode==='time'?'Click an observation to inspect the source · dashed windows come from segment calculations':mode==='spatial'?'Click to focus a relationship · double-click to reveal two hops · drag to pan':'Click a value or document ID to inspect its source'}</span></div>
      <div id="uv-feedback" class="uv-feedback" role="status" aria-live="polite">${busy?'Running…':lastSummary?`${names[mode]||'Investigation'} · ${lastSummary.computed_nodes.length} computed / ${lastSummary.reused_nodes.length} reused · ${lastSummary.elapsed_ms} ms`:'Ready to start investigation'}</div>
      </section>
      <aside class="uv-right"><div class="uv-section-label">03 / ANSWER & EVIDENCE</div><h2>${inspect?'Current evidence':direct?'Answer':'Investigation conclusion'}</h2><div id="uv-inspection"></div>${direct?'':`<details class="uv-next" open><summary>When further investigation is needed</summary>${suggestions()}</details>`}</aside>
    </div>`;
    renderVisual();renderInspection();renderControls();
    root.onclick = onClick;
    el('uv-metric')?.addEventListener('change',e=>{chartMetric=e.target.value;renderVisual()});
  }
  function subtitle(){if(isDirectLookup())return 'A focused lookup uses the matched entity, attribute, timestamp, and source passages; multi-view investigation starts only for trends, comparisons, or attribution questions.';if(mode==='resources')return 'Connected operational, river-network, facility, and monitoring relationships are shown first; raw values and detailed records remain grouped with their owner until you search or expand them.';if(!univiewState?.active_view)return 'Ask a question and the system will retrieve, compare, and explain the supporting evidence.';return {spatial:'Shows the complete evidence path, river direction, station locations, and candidate explanations for this question.',time:'Shows indicator changes by sampling time and distinguishes window hits from nearby samples.',metric:'Shows support, limitations, and remaining evidence gaps for the conclusion.',relation:'Checks the factual records, their document sources, and the original entries.'}[mode];}
  function suggestions(){
    const s=univiewState,d=s?.diagnosis,c=d?.conclusion,a=(s?.advisor||[]).filter(item=>item.operation!=='switch_view'),f=s?.filters||{},coverage=(s?.retrieved_scope||s?.recommended_scope||{}).station_coverage||[];
    if(questionChanged())return '<p>Start investigation to show the conclusion, evidence gaps, and next steps for the revised question.</p>';
    if(scopeBlocked())return `<p>${h(s.query_plan.scope_reason)}</p><p class="uv-muted">Add relevant material or specify the investigation object, then select Start investigation.</p>`;
    if(!s)return '<p class="uv-muted">Create an investigation state first. The system will then propose executable next steps from registered relationships and evidence.</p>';
    if(c?.status==='spatial')return `<p>${h(c.statement)}</p><p>${h(c.limits)}</p>${a.map((x,i)=>`<button class="uv-advice" data-advice="${i}"><div><b>${h(x.label)}</b><p>${h(x.reason)}</p></div></button>`).join('')}`;
    const state=c?.status==='documented'?'Relevant source record found':c?.status==='compared'?'Candidate-source comparison completed':c?.status==='observed'?'Target monitoring observations summarized':c?.status==='supported'?'Reviewable spatiotemporal evidence chain established':c?.status==='qualified'?'Partial evidence is available, but a source is not yet confirmed':'Evidence is insufficient for a conclusion';
    const known=c?.llm_summary?.text||c?.statement||'After execution, confirmed evidence is summarized here.';
    const missingItems=[...(d?.gaps||[])];
    const missing=missingItems.map(g=>`<li><b>${h(g.label)}</b><span>${h(g.reason)}</span></li>`).join('')||(d?`<li><b>Structural evidence is complete for the current material</b><span>${d?.assessment?.conflicts?.length?'Identified data conflicts still affect further quantitative attribution.':'Supporting evidence, contrary evidence, and applicability boundaries are shown for each source; continue investigation only as needed.'}</span></li>`:'<li><b>Awaiting investigation</b><span>Execution will check whether the path, travel timing, and target observation are complete.</span></li>');
    const actions=a.map((x,i)=>`<button class="uv-advice" data-advice="${i}" data-write><span>↗</span><div><b>${h(x.label)}</b><p>${h(x.reason)}</p><small>Click to: ${h(x.operation==='inspect_document'?'open the source entry and locate the item to verify':x.operation==='add_sources'?'add records and re-run':x.operation==='add_stations'?'add comparison stations and re-run trend, timing, and conclusion':x.operation==='switch_view'?'open the relevant analytical view':'apply the recommendation and re-run')}</small></div></button>`).join('');
    const candidateMaterials=(d?.assessment?.candidates||[]).length?`<button class="uv-advice" data-uv="candidate-materials"><span>↗</span><div><b>Review other candidate entity materials</b><p>Open source records mentioning the current alternatives and add operational-status evidence such as shutdowns, pump state, valve position, or maintenance records.</p><small>Click to review and add documents</small></div></button>`:'';
    return `<div class="uv-next-conclusion ${c?.status||'insufficient'}"><span>${h(state)}</span><b>${h(c?.title||'Awaiting conclusion')}</b><p>${h(known)}</p></div><div class="uv-next-missing"><b>Evidence completeness and remaining questions</b><ul>${missing}</ul></div><div class="uv-next-actions"><b>Purposeful next steps</b>${actions||'<p class="uv-muted">The comparison for the current scope is complete. Review the answer or adjust the question to start a new investigation.</p>'}${candidateMaterials}</div>`;
  }
  async function onClick(e){
    const b=e.target.closest('button');if(!b||b.disabled)return;
    if(b.dataset.viewMode){const v=b.dataset.viewMode;inspect=null;if(v==='resources'){if(mode!=='resources'){graphScale=1;graphOffset={x:0,y:0};}mode=v;render();return;}if(!univiewState){message('Start investigation to create the investigation state.');return;}if(univiewState.views?.[v]){showCachedView(v);return;}await task(()=>execute(v));return;}
    if(b.dataset.advice!==undefined){const a=univiewState.advisor[Number(b.dataset.advice)];if(a.operation==='inspect_document')openDocument(a.document);else if(a.operation==='switch_view')await task(()=>execute(a.view));else await action(a.operation,a,a.view);return;}
    if(b.dataset.addStation){await action('add_stations',{stations:[b.dataset.addStation]},'time');return;}
    if(b.dataset.removeStation){
      const retained=(univiewState.filters?.stations||[]).filter(station=>station!==b.dataset.removeStation);
      await action('configure',{stations:retained},'time');
      return;
    }
    if(b.dataset.target){if(!univiewState){el('question').value=`How did ammonia nitrogen change at ${b.dataset.target}? Check its relationship to upstream discharge outlets.`;await start();}else await action('configure',{stations:[b.dataset.target]},'spatial');return;}
    if(b.dataset.document){openDocument(b.dataset.document);return;}
    if(b.dataset.expandEntity){await explore({expand:b.dataset.expandEntity});return;}
    if(b.dataset.collapseEntity){await explore({collapse:b.dataset.collapseEntity});return;}
    if(b.dataset.focusEntity){inspect=null;await explore({seeds:[b.dataset.focusEntity]});return;}
    if(b.dataset.uv==='entities'){openEntities();return;}
    if(b.dataset.uv==='reset-neighbors'){inspect=null;await explore({seeds:univiewState.exploration.seeds});return;}
    if(b.dataset.uv==='apply'){
      const payload={
        stations:[...root.querySelectorAll('[data-station]:checked')].map(x=>x.dataset.station),
        candidate_sources:[...root.querySelectorAll('[data-candidate]:checked')].map(x=>x.dataset.candidate),
        time_start:el('uv-start').value,
        time_end:el('uv-end').value
      };
      await action('configure',payload,mode==='resources'?'spatial':mode);
    }
    if(b.dataset.uv==='undo')await action('undo',{},mode==='resources'?'spatial':mode);
    if(b.dataset.uv==='sources')openSources();
    if(b.dataset.uv==='candidate-materials')openCandidateMaterials();
    if(b.dataset.uv==='ontology')openOntology();
    if(b.dataset.uv==='history')openHistory();
    if(b.dataset.uv==='clear-inspector'){inspect=null;renderInspection();}
    if(b.dataset.uv==='zoom-in'){graphScale=Math.min(2.4,graphScale*1.3);applyGraphTransform();}
    if(b.dataset.uv==='zoom-out'){graphScale=Math.max(.75,graphScale/1.3);applyGraphTransform();}
  }
  function renderVisual(){const host=el('uv-visual');host.classList.toggle('uv-evidence-scroll',mode==='metric');host.classList.toggle('uv-time-scroll',mode==='time');if(mode==='resources'){renderGraph(host,true);return;}
    if(questionChanged()){host.innerHTML='<div class="uv-ready"><h3>Question changed</h3><p>Click “Start investigation” to update the evidence scope and answer.</p></div>';return;}
    if(isDirectLookup()){if(univiewState?.query_plan?.analysis_kind==='spatial')renderGraph(host,false);else renderEvidence(host);return;}
    const sourceContext=scopeBlocked()&&mode==='spatial'&&(univiewState?.spatial_exploration?.nodes||[]).length;
    if(scopeBlocked()&&!sourceContext){host.innerHTML=`<div class="uv-ready"><h3>${h(univiewState.diagnosis?.conclusion?.title||'No relevant evidence scope is available yet')}</h3><p>${h(univiewState.query_plan.scope_reason)}</p></div>`;return;}
    if(!univiewState?.active_view){host.innerHTML=`<div class="uv-ready"><div class="uv-ready-icon">⌁</div><h3>${univiewState?'Investigation plan is ready':'Start a reviewable investigation'}</h3><p>${univiewState?'The target station and time range have been recognized in the left panel. Execution shows the connected evidence paths and identifies any evidence gap.':'Enter an environmental investigation question to compare river-network links, timing, indicators, and document evidence.'}</p><div class="uv-ready-steps"><span>Identify anomaly</span>→<span>Connect sources</span>→<span>Check timing</span>→<span>Compare indicators</span></div></div>`;return;}
    if(mode==='spatial')renderGraph(host,false);
    if(mode==='time')renderTime(host,chartMetric);
    if(mode==='metric')renderMetrics(host);
    if(mode==='relation')renderEvidence(host);
  }
  function graphData(all){
    const nodes=fullGraph?.nodes||[], links=fullGraph?.links||[];
    if(all){
      if(!resourceRevealed.size&&nodes.length){
        for(const node of nodes){
          const kind=ontologyKind(node);
          if(['source','river','station','organization','facility','knowledge'].includes(kind))resourceRevealed.add(node.id);
        }
      }
      return UniViewResources.projection({nodes,links},resourceRevealed);
    }
    const graph=univiewState.spatial_exploration||{nodes:[],links:[]},groups=new Map();
    for(const edge of graph.links){const key=`${edge.source}|${edge.target}|${!!edge.context_only}`;if(!groups.has(key))groups.set(key,{...edge,displayFacts:[]});groups.get(key).displayFacts.push(edge);}
    // The river-network graph is a complete fixed two-hop topology. Do not
    // fold chains through an intermediate station or derive shortcut links:
    // each registered relation remains directly inspectable.
    return {...graph,nodes:[...graph.nodes],links:[...groups.values()]};
  }
  function evidencePathLayout(g){
    const nodes=g.nodes||[];
    const columns=new Map();
    const textRows=node=>Math.max(1,Math.ceil(Array.from(node.label||'').length/8));
    const footprint=node=>76+textRows(node)*21+(node.investigation?21:0);
    for(const node of nodes){
      const hop=Math.max(0,Number(node.spatial_hops)||0);
      if(!columns.has(hop))columns.set(hop,[]);
      columns.get(hop).push(node);
    }
    for(const column of columns.values())column.sort((a,b)=>Number(!!b.is_seed)-Number(!!a.is_seed)||a.label.localeCompare(b.label));
    const maxHop=Math.max(0,...columns.keys());
    const gap=34;
    const columnHeight=column=>column.reduce((total,node)=>total+footprint(node),0)+Math.max(0,column.length-1)*gap;
    const height=Math.max(560,...[...columns.values()].map(column=>columnHeight(column)+120));
    const width=Math.max(860,190+Math.max(1,maxHop)*300);
    const result=new Map();
    for(const [hop,column] of columns){
      const total=columnHeight(column);
      let cursor=(height-total)/2;
      const x=maxHop===0?width/2:90+hop*(width-180)/maxHop;
      for(const node of column){
        const size=footprint(node);
        result.set(node.id,{x,y:cursor+size/2});
        cursor+=size+gap;
      }
    }
    g.layoutWidth=width;g.layoutHeight=height;g.layoutTargets=result;
    return result;
  }
  function classicEvidenceRoute(g,edge,positions,nmap){
    if(!g.classicEvidenceLayout)return null;
    const source=nmap.get(edge.source)?.label,target=nmap.get(edge.target)?.label;
    const a=positions.get(edge.source),b=positions.get(edge.target);
    if(!a||!b)return null;
    const specification={
      'A-03|R-BEC':{control:[310,82]},
      'E-17|R-BEC':{control:[260,229],label:[265,215]},
      'O-09|R-HHXG':{control:[420,430],label:[455,368]},
      'P-02|R-BEC':{control:[260,390]},
      'R-BEC|S-BEC':{control:[432,242],label:[433,229]},
      'S-BEC|R-BEC':{control:[432,287],label:[433,291]},
      'S-BEC|R-HHXG':{control:[608,242],label:[608,229]},
      'R-HHXG|S-BEC':{control:[608,287],label:[608,291]},
    }[`${source}|${target}`];
    if(!specification)return null;
    return {
      path:`M${a.x},${a.y} Q${specification.control[0]},${specification.control[1]} ${b.x},${b.y}`,
      label:edge.hideLabel||!specification.label?null:{x:specification.label[0],y:specification.label[1]},
    };
  }
  function positionsFor(g,all){
    const positions=new Map();
    if(all){
      const targets=UniViewResources.layout(g,graphPositions||new Map());
      for(const n of g.nodes){const target=targets.get(n.id),previous=graphPositions?.get(n.id),owner=graphPositions?.get(n.owner);positions.set(n.id,previous?{...previous}:owner?{...owner}:{x:430+(target.x-430)*.7,y:250+(target.y-250)*.7});}
      g.layoutTargets=targets;g.layoutHeight=600;graphPositions=positions;
    }else{
      const topologySignature=[...g.nodes].map(n=>n.id).sort().join('|')+'::'+[...g.links].map(e=>`${e.source}>${e.property}>${e.target}>${!!e.context_only}`).sort().join('|');
      if(spatialSession!==univiewState.session_id||spatialLayoutSignature!==topologySignature){
        spatialSession=univiewState.session_id;
        spatialLayoutSignature=topologySignature;
        spatialPositions=new Map();
      }
      if(univiewState?.query_plan?.requires_source_attribution){
        const targets=evidencePathLayout(g);
        for(const node of g.nodes){
          const target=targets.get(node.id);
          // Investigation layouts are semantic slots, not force simulations.
          // Re-rendering the same scope therefore never shifts node positions.
          positions.set(node.id,{...target});
          spatialPositions.set(node.id,{...target});
        }
        return positions;
      }
      const flow=g.links.filter(e=>!e.context_only&&(e.displayFacts||[e]).some(f=>['upstreamOf','dischargesTo','connectedTo'].includes(f.property)));
      const rank=new Map(g.nodes.map(n=>[n.id,0]));
      for(let i=0;i<g.nodes.length;i++){let changed=false;for(const e of flow)if(rank.get(e.target)<=rank.get(e.source)&&rank.get(e.source)<g.nodes.length-1){rank.set(e.target,rank.get(e.source)+1);changed=true;}if(!changed)break;}
      const maxRank=Math.max(1,...rank.values()),columns=new Map();
      for(const node of g.nodes){const related=g.links.find(e=>e.source===node.id||e.target===node.id);if(!flow.some(e=>e.source===node.id||e.target===node.id)&&related){const peer=related.source===node.id?related.target:related.source;rank.set(node.id,Math.min(maxRank,rank.get(peer)+1));}const r=rank.get(node.id);if(!columns.has(r))columns.set(r,[]);columns.get(r).push(node);}
      for(const column of columns.values())column.sort((a,b)=>a.label.localeCompare(b.label));
      for(let sweep=0;sweep<4;sweep++)for(const column of columns.values())column.sort((a,b)=>{const bary=node=>{const peers=g.links.filter(e=>e.source===node.id||e.target===node.id).map(e=>e.source===node.id?e.target:e.source);const values=peers.map(id=>[...columns.values()].find(c=>c.some(n=>n.id===id))).filter(Boolean).map(c=>c.findIndex(n=>peers.includes(n.id))/Math.max(1,c.length-1));return values.reduce((sum,v)=>sum+v,0)/(values.length||1);};return bary(a)-bary(b);});
      const height=Math.max(620,210+175*(Math.max(...[...columns.values()].map(c=>c.length))-1));
      g.layoutHeight=height;
      const targets=new Map();for(const [r,column] of columns)column.forEach((node,i)=>targets.set(node.id,{x:85+r*690/maxRank,y:column.length===1?height/2-40:80+i*(height-210)/(column.length-1)}));
      g.layoutTargets=targets;
      for(const n of g.nodes){const target=targets.get(n.id);positions.set(n.id,{...target});spatialPositions.set(n.id,{...target});}
    }
    return positions;
  }
  function renderGraph(host,all){
    const g=graphData(all);if(!g.nodes.length){host.innerHTML=`<div class="uv-ready"><h3>${all?'Resource map is loading':'Graph is loading'}</h3><p>${all?'The corpus is still loading. Select “Resource map” again in a moment.':'The published graph appears when the data service is available.'}</p></div>`;return;}
    let positions=positionsFor(g,all);
    if(all){
      const layoutHeight=g.layoutHeight||600,viewHeight=Math.max(260,(host.clientHeight||600)-42),viewWidth=Math.max(860,Math.ceil(layoutHeight*(host.clientWidth||860)/viewHeight));
      const ordinary=g.nodes.filter(n=>!n.aggregate).map(n=>positions.get(n.id)).filter(Boolean),left=Math.min(...ordinary.map(p=>p.x)),right=Math.max(...ordinary.map(p=>p.x)),top=Math.min(...ordinary.map(p=>p.y)),bottom=Math.max(...ordinary.map(p=>p.y));
      const scaleX=(viewWidth-100)/Math.max(1,right-left),scaleY=Math.min(1.15,(layoutHeight-100)/Math.max(1,bottom-top)),midX=(left+right)/2,midY=(top+bottom)/2;
      const mapPoint=p=>({x:viewWidth/2+(p.x-midX)*scaleX,y:layoutHeight/2+(p.y-midY)*scaleY});
      const targets=g.layoutTargets;positions=new Map([...positions].map(([id,p])=>[id,mapPoint(p)]));
      g.layoutTargets=new Map([...targets].map(([id,p])=>[id,mapPoint(p)]));
      for(const n of g.nodes.filter(n=>n.aggregate)){const owner=positions.get(n.owner);if(owner)positions.set(n.id,{x:owner.x+27,y:owner.y-25});const target=g.layoutTargets.get(n.owner);if(target)g.layoutTargets.set(n.id,{x:target.x+27,y:target.y-25});}
      g.layoutWidth=viewWidth;
    }
    const nmap=new Map(g.nodes.map(n=>[n.id,n])),paths=joined().paths||[];
    const pathKeys=new Set(questionPaths().flatMap(p=>p.edges.map(e=>`${e.source_id}|${e.predicate}|${e.target_id}|${e.document_id}`)));
    const edgeKey=e=>`${e.source}|${e.property}|${e.target}|${(e.source_title||'').split('_')[0]}`;
    const targets=new Set(univiewState?.exploration?.seeds||[]);
    const edges=g.links.map((e,i)=>{const a=positions.get(e.source),b=positions.get(e.target);if(!a||!b)return '';const active=(e.displayFacts||[e]).some(f=>pathKeys.has(edgeKey(f))),mx=(a.x+b.x)/2,my=(a.y+b.y)/2;
      e.displayLabel=e.derived?`via ${e.via}`:e.context_only?'confluence interval':(e.displayFacts||[e]).map(f=>relationLabel(f.property)).filter((v,i,a)=>a.indexOf(v)===i).join(' / ');
      if(!all){
        const from=nmap.get(e.source),to=nmap.get(e.target),fromKind=ontologyKind(from),toKind=ontologyKind(to);
        if(fromKind==='source')e.curveOffset=a.y<b.y?-78:78;
        else if(/^S-UP\d+$/.test(from?.label||'')&&!/^S-UP\d+$/.test(to?.label||''))e.curveOffset=a.y<b.y?-54:54;
        else if((fromKind==='river'||fromKind==='station')&&(toKind==='river'||toKind==='station'))e.curveOffset=-8;
        else e.curveOffset=0;
      }
      // Only hydrological direction gets an arrow.  A station's ``locatedOn``
      // link identifies where it sits; it does not assert water travels from
      // the station into the river reach.
      const directed=!e.context_only&&['upstreamOf','dischargesTo'].includes(e.property);
      const locationLink=e.context_only||['locatedOn','connectedTo'].includes(e.property);
      return `<g class="uv-edge ${active?'is-path':''} ${e.context_only?'is-context':''} ${locationLink?'is-location':''}" data-edge-index="${i}" tabindex="0" role="button" aria-label="${h(nmap.get(e.source)?.label)} ${h(e.displayLabel)} ${h(nmap.get(e.target)?.label)}"><title>${h(e.displayLabel)} · ${h((e.displayFacts||[e]).map(f=>(f.source_title||'').split('_')[0]).join('、'))}</title><path class="uv-edge-underlay"/><path class="uv-edge-line" ${directed?`marker-end="url(#uv-arrow${active?'-active':''})"`:''}/><path class="uv-edge-hit"/>${!all&&!e.hideLabel?`<text x="${mx}" y="${my-9}">${h(e.displayLabel)}</text>`:''}</g>`;
    }).join('');
      const nodes=g.nodes.map(n=>{const p=positions.get(n.id),kind=ontologyKind(n),business=!n.aggregate&&!['record'].includes(kind),riverNodeRadius=23,radius=all?(n.aggregate?13:business?23:18):riverNodeRadius,visual=ontologyVisuals[kind]||ontologyVisuals.other;
      const displayName=({DO_WARNING:'Dissolved-oxygen warning',SEVERE_LOW_DO:'Severe low dissolved oxygen',ALGAL_BLOOM_RISK:'Algal-bloom risk',RECOVERY:'Monitoring recovery'})[n.label]||n.label;
      const labelLines=!all?(displayName.match(/.{1,8}/gu)||[]):[displayName],positionLabel=(n.river_positions||[]).map(r=>r.river+' '+r.position).join(' · ');
      const aggregateLabel=n.aggregate?`+${n.memberIds?.length||0}`:visual.symbol;
      return `<g class="uv-node ${kind} ${targets.has(n.label)?'is-target':''} ${n.investigation?'candidate-'+h(n.investigation.status):''}" transform="translate(${p.x},${p.y})" data-node-id="${h(n.id)}" tabindex="0" role="button" aria-label="Entity ${h(n.label)}${n.aggregate?` · ${n.memberIds?.length||0} additional related records`:''}${n.investigation?' · '+h(n.investigation.verdict):''}${positionLabel?' · '+h(positionLabel):''}"><circle r="${radius+5}" class="uv-node-halo"/><circle r="${radius}"/>${(!all||n.aggregate)?`<text class="uv-node-symbol" y="5">${aggregateLabel}</text>`:''}<text y="${radius+21}" class="uv-node-name">${labelLines.map((line,i)=>`<tspan x="0" dy="${i?21:0}">${h(all&&line.length>22?line.slice(0,20)+'…':line)}</tspan>`).join('')}${!all&&n.investigation?`<tspan x="0" dy="21">${n.investigation.status==='excluded'?'Excluded':n.investigation.status==='supported'?'Strong support':n.investigation.status==='downgraded'?'Weak support':'Undetermined'}</tspan>`:''}</text><title>${h(n.label)} · ${h(n.aggregate?`${n.memberIds?.length||0} additional related records`:positionLabel||n.investigation?.verdict||(n.class_uris||[]).join(', '))}</title></g>`;
    }).join('');
    const layoutWidth=g.layoutWidth||860;
    const sourceContext=!all&&scopeBlocked();
    const resourceCount=all ? '' : sourceContext ? 'Solid arrows = registered water-network relation · dotted = geographic placement' : 'Bold arrows = registered route to the target · dotted = station location or interval';
    const noPathTarget=(univiewState?.query_plan?.target_entities||[]).filter(label=>/^S-/.test(label)).join(', ')||'the selected target';
    const legendKinds=all?['source','river','station','organization','facility','knowledge']:['source','river','station'];
    const legend=legendKinds.map(kind=>`<span><i style="background:${ontologyVisuals[kind].color}"></i>${ontologyVisuals[kind].label}</span>`).join('');
    host.innerHTML=`${all?'<div class="uv-graph-search"><input id="uv-search" placeholder="Search an entity, for example S-BEC" aria-label="Search resource entities"><span id="uv-search-count"></span></div><div id="uv-layout-status" class="uv-layout-status" role="status" aria-live="polite"></div>':''}<svg class="uv-graph-svg ${all?'resources':''}" viewBox="0 0 ${layoutWidth} 500" aria-label="${all?'Resource map':'River-network evidence for this investigation'}"><defs><marker id="uv-arrow" markerWidth="10" markerHeight="7" refX="21" refY="3.5" orient="auto"><path d="M0 0 L8 3.5 L0 7" fill="#8ba3ad"/></marker><marker id="uv-arrow-active" markerWidth="10" markerHeight="7" refX="21" refY="3.5" orient="auto"><path d="M0 0 L8 3.5 L0 7" fill="#168b83"/></marker><pattern id="uv-grid" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="#dbe4e8"/></pattern></defs><rect width="${layoutWidth}" height="500" fill="url(#uv-grid)"/><g id="uv-graph-transform">${edges}${nodes}</g></svg><div class="uv-graph-legend">${legend}${resourceCount?`<span>${resourceCount}</span>`:''}</div>${!all&&!paths.length&&!sourceContext?`<div class="uv-gap-callout"><b>No registered upstream source path to ${h(noPathTarget)}</b><span>The graph still shows every registered spatial relation within two hops of the investigation target.</span></div>`:''}`;
    lastGraph=g;
    const svg=host.querySelector('svg');
    svg.setAttribute('viewBox',`0 0 ${layoutWidth} ${g.layoutHeight}`);svg.style.aspectRatio=`${layoutWidth} / ${g.layoutHeight}`;svg.querySelector('rect').setAttribute('width',layoutWidth);svg.querySelector('rect').setAttribute('height',g.layoutHeight);
    svg.querySelectorAll('marker').forEach(marker=>marker.setAttribute('refX',8));
    if(!all){host.insertAdjacentHTML('afterbegin',`<div class="uv-exploration-toolbar"><span>Complete registered river-network scope · two spatial hops from every Investigation target</span><div id="uv-layout-status" role="status" aria-live="polite"></div></div>`);}
    const focus=node=>{inspect={kind:'node',node};renderInspection();svg.querySelectorAll('[data-node-id]').forEach(e=>e.classList.toggle('focus-dim',e.dataset.nodeId!==node.id&&!g.links.some(l=>(l.source===node.id&&l.target===e.dataset.nodeId)||(l.target===node.id&&l.source===e.dataset.nodeId))));svg.querySelectorAll('[data-edge-index]').forEach(e=>{const edge=g.links[+e.dataset.edgeIndex];e.classList.toggle('focus-dim',edge.source!==node.id&&edge.target!==node.id);});fitGraphToNode(node,g,positions);};
    const expand=async node=>{if(busy)return;if(all){if(node.aggregate){node.memberIds.slice(0,24).forEach(id=>resourceRevealed.add(id));}else resourceRevealed=UniViewResources.expandTwoHops(fullGraph,node.id,resourceRevealed).revealed;renderGraph(host,true);inspect={kind:'node',node};renderInspection();message('Two-hop relationships are expanded; dense records remain grouped behind the plus marker.');}else{focus(node);message('The investigation river network already shows the complete fixed two-hop spatial scope.');}};
    svg.querySelectorAll('[data-node-id]').forEach(n=>{const node=nmap.get(n.dataset.nodeId);n.onclick=e=>{e.stopPropagation();if(suppressGraphClick)return;clearTimeout(graphClickTimer);graphClickTimer=setTimeout(()=>focus(node),240);};n.ondblclick=e=>{e.preventDefault();e.stopPropagation();clearTimeout(graphClickTimer);if(!suppressGraphClick)expand(node);};n.onkeydown=e=>{if(e.key==='Enter')focus(node);if(e.key===' '){e.preventDefault();expand(node);}};});
    svg.querySelectorAll('[data-edge-index]').forEach(n=>{const fn=()=>{if(suppressGraphClick)return;const e=g.links[+n.dataset.edgeIndex];if(e.aggregate){focus(nmap.get(e.target));return;}inspect={kind:'edge',edge:e,source:nmap.get(e.source)?.label,target:nmap.get(e.target)?.label};renderInspection();};n.onclick=fn;n.onkeydown=e=>{if(e.key==='Enter')fn()};});
    let drag=null;
    svg.addEventListener('pointerdown',e=>{if(e.button!==0)return;suppressGraphClick=false;drag={x:e.clientX,y:e.clientY,offsetX:graphOffset.x,offsetY:graphOffset.y};});
    svg.addEventListener('pointermove',e=>{if(!drag)return;if(Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<5&&!suppressGraphClick)return;suppressGraphClick=true;clearTimeout(graphClickTimer);svg.setPointerCapture(e.pointerId);const rect=svg.getBoundingClientRect(),ratioX=layoutWidth/rect.width,ratioY=(g.layoutHeight||500)/rect.height;graphOffset={x:drag.offsetX+(e.clientX-drag.x)*ratioX,y:drag.offsetY+(e.clientY-drag.y)*ratioY};applyGraphTransform();});
    const endDrag=()=>{drag=null;setTimeout(()=>suppressGraphClick=false,50);};svg.addEventListener('pointerup',endDrag);svg.addEventListener('pointercancel',endDrag);
    svg.addEventListener('wheel',e=>{e.preventDefault();const rect=svg.getBoundingClientRect(),cx=layoutWidth/2,cy=(g.layoutHeight||500)/2,x=(e.clientX-rect.left)*layoutWidth/rect.width-cx,y=(e.clientY-rect.top)*(g.layoutHeight||500)/rect.height-cy,next=Math.max(.25,Math.min(4,graphScale*(e.deltaY<0?1.12:.89))),ratio=next/graphScale;graphOffset={x:x-(x-graphOffset.x)*ratio,y:y-(y-graphOffset.y)*ratio};graphScale=next;applyGraphTransform();},{passive:false});
    el('uv-search')?.addEventListener('input',e=>{const term=e.target.value.toLowerCase().trim(),hits=(fullGraph.nodes||[]).filter(n=>n.label.toLowerCase().includes(term));el('uv-search-count').innerHTML=term?`${hits.length} matches ${hits.slice(0,6).map(n=>`<button data-search-node="${h(n.id)}">${h(n.label.slice(0,32))}</button>`).join('')}`:'';el('uv-search-count').querySelectorAll('button').forEach(button=>button.onclick=()=>{const id=button.dataset.searchNode;resourceRevealed.add(id);resourceRevealed=UniViewResources.expandTwoHops(fullGraph,id,resourceRevealed,12).revealed;inspect={kind:'node',node:fullGraph.nodes.find(n=>n.id===id)};renderGraph(host,true);renderInspection();});svg.querySelectorAll('[data-node-id]').forEach(n=>n.classList.toggle('search-dim',!!term&&!hits.some(h=>h.id===n.dataset.nodeId)));});
    applyGraphTransform();
    const selectedNode=inspect?.kind==='node'?g.nodes.find(node=>node.id===inspect.node.id):null;
    if(selectedNode)fitGraphToNode(selectedNode,g,positions);
    else if(all&&graphScale===1&&graphOffset.x===0&&graphOffset.y===0)fitGraph(g.layoutTargets);
    const anchor=!all&&inspect?.kind==='node'?inspect.node.id:null;runForceSettle(g,svg,anchor,anchor?32:54,positions);
  }
  function runForceSettle(g,svg,anchorId,ticks,positions=graphPositions){
    const run=++layoutRun,status=el('uv-layout-status');
    let step=0;
    const nodeElements=new Map([...svg.querySelectorAll('[data-node-id]')].map(node=>[node.dataset.nodeId,node]));
    const edgeElements=[...svg.querySelectorAll('[data-edge-index]')];
    const paintEdges=()=>{
      const routes=svg.classList.contains('resources')?null:UniViewGraphLayout.routeEdges(g.nodes,g.links,positions,{height:g.layoutHeight});
      edgeElements.forEach((element,i)=>{const edge=g.links[+element.dataset.edgeIndex],a=positions.get(edge.source),b=positions.get(edge.target),route=classicEvidenceRoute(g,edge,positions,new Map(g.nodes.map(node=>[node.id,node])))||routes?.[i],path=route?.path||`M${a.x},${a.y} L${b.x},${b.y}`;element.querySelectorAll('path').forEach(p=>p.setAttribute('d',path));const label=element.querySelector('text');if(label){label.style.display=route?.label?'':'none';if(route?.label){label.setAttribute('x',route.label.x);label.setAttribute('y',route.label.y);}}});
    };
    // River-network evidence uses fixed semantic coordinates.  A force pass
    // made the same evidence drift after focus, refresh, and scope changes.
    // Resource Map remains an exploratory layout and may still settle.
    if(!svg.classList.contains('resources')){
      if(status)status.textContent='';
      paintEdges();
      return;
    }
    if(status)status.textContent=anchorId?'Settling the focused neighbourhood · 0%':'Settling graph layout · 0%';
    const advance=()=>{
      if(run!==layoutRun)return;
      if(g.layoutTargets){
        if(svg.classList.contains('resources')){const attraction=Math.max(.12,1/(ticks-step));for(const node of g.nodes){const p=positions.get(node.id),target=g.layoutTargets.get(node.id);p.x+=(target.x-p.x)*attraction;p.y+=(target.y-p.y)*attraction;}}else UniViewGraphLayout.advanceLayout(g.nodes,positions,g.layoutTargets,step,ticks);
        nodeElements.forEach((element,id)=>{const p=positions.get(id);element.setAttribute('transform',`translate(${p.x},${p.y})`);});
        if(step%8===0||step===ticks-1)paintEdges();
        step++;if(status)status.textContent=step<ticks?'Organizing relationships…':'';
        if(step<ticks)requestAnimationFrame(advance);
        return;
      }
      const alpha=1-step/ticks,forces=new Map(g.nodes.map(node=>[node.id,{x:0,y:0}]));
      for(let i=0;i<g.nodes.length;i++)for(let k=i+1;k<g.nodes.length;k++){
        const left=g.nodes[i],right=g.nodes[k],a=positions.get(left.id),b=positions.get(right.id),dx=a.x-b.x||.5,dy=a.y-b.y||.5,d=Math.hypot(dx,dy),f=Math.max(0,120-d)/Math.max(1,d)*.12*alpha;
        forces.get(left.id).x+=dx*f;forces.get(left.id).y+=dy*f;forces.get(right.id).x-=dx*f;forces.get(right.id).y-=dy*f;
      }
      if(svg.classList.contains('resources'))for(const edge of g.links){const a=positions.get(edge.source),b=positions.get(edge.target);if(!a||!b)continue;const dx=b.x-a.x,dy=b.y-a.y,d=Math.hypot(dx,dy)||1,f=(d-88)*.0025*alpha;forces.get(edge.source).x+=dx/d*f;forces.get(edge.source).y+=dy/d*f;forces.get(edge.target).x-=dx/d*f;forces.get(edge.target).y-=dy/d*f;}
      for(const node of g.nodes){
        const p=positions.get(node.id),force=forces.get(node.id),target=g.layoutTargets?.get(node.id)||{x:430,y:250};force.x+=(target.x-p.x)*(g.layoutTargets?.has(node.id)?0.18:0.0015)*alpha;force.y+=(target.y-p.y)*(g.layoutTargets?.has(node.id)?0.18:0.0015)*alpha;
        const width=g.layoutWidth||860,height=g.layoutHeight||500;p.x=Math.max(node.investigation?70:42,Math.min(node.investigation?width-70:width-42,p.x+Math.max(-4,Math.min(4,force.x))));p.y=Math.max(svg.classList.contains('resources')?38:65,Math.min(svg.classList.contains('resources')?height-38:height-100,p.y+Math.max(-4,Math.min(4,force.y))));
        const element=nodeElements.get(node.id);if(element)element.setAttribute('transform',`translate(${p.x},${p.y})`);
      }
      if(step%8===0||step===ticks-1)paintEdges();
      step+=1;if(status)status.textContent='Organizing relationships…';
      if(step<ticks){requestAnimationFrame(advance);}else if(status){status.textContent='';}
    };
    requestAnimationFrame(advance);
  }
  function applyGraphTransform(){const cx=(lastGraph?.layoutWidth||860)/2,cy=(lastGraph?.layoutHeight||500)/2;graphScale=Math.max(.25,Math.min(4,graphScale));el('uv-graph-transform')?.setAttribute('transform',`translate(${cx+graphOffset.x} ${cy+graphOffset.y}) scale(${graphScale}) translate(${-cx} ${-cy})`);}
  function fitGraph(positions){
    if(mode==='resources'){
      const graph=lastGraph,svg=el('uv-visual')?.querySelector('svg.resources');
      if(!graph||!svg||!positions?.size){graphScale=1;graphOffset={x:0,y:0};applyGraphTransform();return;}
      const elements=new Map([...svg.querySelectorAll('[data-node-id]')].map(node=>[node.dataset.nodeId,node]));
      const boxes=graph.nodes.map(node=>{
        const point=positions.get(node.id),element=elements.get(node.id);
        if(!point||!element)return null;
        const box=element.getBBox();
        return {left:point.x+box.x,right:point.x+box.x+box.width,top:point.y+box.y,bottom:point.y+box.y+box.height};
      }).filter(Boolean);
      if(!boxes.length){graphScale=1;graphOffset={x:0,y:0};applyGraphTransform();return;}
      const width=graph.layoutWidth||860,height=graph.layoutHeight||500,padding=24;
      const left=Math.min(...boxes.map(box=>box.left)),right=Math.max(...boxes.map(box=>box.right));
      const top=Math.min(...boxes.map(box=>box.top)),bottom=Math.max(...boxes.map(box=>box.bottom));
      const scale=Math.min(1,(width-padding*2)/Math.max(1,right-left),(height-padding*2)/Math.max(1,bottom-top));
      graphScale=scale;graphOffset={x:(width/2-(left+right)/2)*scale,y:(height/2-(top+bottom)/2)*scale};
      applyGraphTransform();return;
    }
    positions=positions||spatialPositions;if(!positions?.size)return;const points=[...positions.values()],left=Math.min(...points.map(p=>p.x))-70,right=Math.max(...points.map(p=>p.x))+70,top=Math.min(...points.map(p=>p.y))-55,bottom=Math.max(...points.map(p=>p.y))+80,height=lastGraph?.layoutHeight||500;graphScale=Math.min(1.25,800/(right-left),(height-30)/(bottom-top));graphOffset={x:(430-(left+right)/2)*graphScale,y:(height/2-(top+bottom)/2)*graphScale};applyGraphTransform();
  }
  function fitGraphToNode(node,graph=lastGraph,positions=graphPositions){
    if(!node||!graph||!positions?.size)return;
    const related=new Set([node.id]);
    (graph.links||[]).forEach(link=>{if(link.source===node.id)related.add(link.target);if(link.target===node.id)related.add(link.source);});
    const points=(graph.nodes||[]).filter(item=>related.has(item.id)).map(item=>positions.get(item.id)).filter(Boolean);
    if(!points.length)return;
    const width=graph.layoutWidth||860,height=graph.layoutHeight||500;
    const padX=110,padY=95,left=Math.min(...points.map(point=>point.x))-padX,right=Math.max(...points.map(point=>point.x))+padX,top=Math.min(...points.map(point=>point.y))-padY,bottom=Math.max(...points.map(point=>point.y))+padY;
    graphScale=Math.max(.7,Math.min(graph===lastGraph&&mode==='resources'?1.9:1.55,(width-44)/Math.max(1,right-left),(height-44)/Math.max(1,bottom-top)));
    graphOffset={x:(width/2-(left+right)/2)*graphScale,y:(height/2-(top+bottom)/2)*graphScale};
    applyGraphTransform();
  }
  function normalizedMetric(m){return ({followupNH3N:'observedNH3N',followupDO:'observedDO'})[m]||m;}
  function windowEvidenceText(w){
    if(w.status==='matched'){
      const times=(w.matched_sampling_times||[...new Set((w.matched_observations||[]).map(x=>x.time))]).join('、');
      if(w.match_basis==='discharge_process'){
        const edge=w.leading_nearest_observation;
        const edgeNote=edge?`; ${edge.gap_minutes} minutes ${edge.position==='before'?'before':'after'} the leading-edge window` : '';
        return `${times} falls within the discharge-process arrival period${edgeNote}`;
      }
      return `${times||w.matched_observations.length+' observations'} falls within the leading-edge window`;
    }
    const nearest=w.nearest_observation;
    if(nearest){const direction=nearest.position==='before'?'before':'after';return `No observation falls inside the window; nearest is ${nearest.time} (${nearest.gap_minutes} minutes ${direction}, not counted as a hit)`;}
    return 'No observation falls inside the window';
  }
  function operationTimeline(events){
    if(!events.length)return '';
    // Each entity-operation pair has its own lane.  A shared outlet may have
    // a start, end, flow, valve, and maintenance fact at the same minute; a
    // single entity row would draw those labels on top of one another.
    const rowKey=event=>`${event.entity} · ${event.label}`;
    const rows=[...new Set(events.map(rowKey))],times=events.map(event=>new Date(event.time).getTime()),lo=Math.min(...times),hi=Math.max(...times),x=time=>250+(new Date(time).getTime()-lo)/(hi-lo||3600000)*540;
    const marks=events.map(event=>{const row=rows.indexOf(rowKey(event)),y=38+row*50,value=`${event.value}${event.unit?` ${event.unit}`:''}`;return `<g class="uv-operation-mark" data-time-event="${h(event.triple_id)}"><circle cx="${x(event.time)}" cy="${y}" r="8"><title>${h(`${event.entity} · ${event.label} · ${value} · ${event.time}`)}</title></circle></g>`;}).join('');
    const guides=rows.map((label,index)=>{const y=38+index*50;return `<line x1="250" y1="${y}" x2="790" y2="${y}" class="uv-chart-grid"/><text x="238" y="${y+5}" text-anchor="end">${h(label)}</text>`;}).join('');
    const ticks=[0,.25,.5,.75,1].map(r=>{const d=new Date(lo+(hi-lo)*r);return `<text x="${250+540*r}" y="${rows.length*50+54}" text-anchor="middle">${d.toTimeString().slice(0,5)}</text>`;}).join('');
    return `<section class="uv-operation-timeline"><header><h3>Time · operations and states</h3><p>Timestamped facts from the river-network scope and explicitly selected source records.</p></header><svg class="uv-operation-svg" viewBox="0 0 900 ${Math.max(135,rows.length*50+74)}" aria-label="Operation and status timeline">${guides}${marks}${ticks}</svg><details><summary>View timestamped facts <span>${events.length}</span></summary>${events.map(event=>`<button class="uv-operation-row" data-time-event="${h(event.triple_id)}"><span>${h(event.time.replace('T',' '))}</span><b>${h(event.entity)}</b><i>${h(event.label)}</i><strong>${h(event.value)}${event.unit?` ${h(event.unit)}`:''}</strong><small>${h(event.document_id)}</small></button>`).join('')}</details></section>`;
  }
  function renderTime(host,metric){
    const rows=(joined().observations||[]).filter(r=>normalizedMetric(r.metric)===metric);
    const events=joined().time_events||[];
    const unit=rows[0]?.unit||'';
    if(!rows.length&&!events.length){host.innerHTML='<div class="uv-ready"><h3>No timestamped observations or operations can be plotted in this scope</h3></div>';return;}
    if(!rows.length){host.innerHTML=operationTimeline(events);host.querySelectorAll('[data-time-event]').forEach(button=>button.onclick=()=>{inspect={kind:'claim',claim:univiewState.claims.find(claim=>claim.triple_id===button.dataset.timeEvent)};renderInspection();});return;}
    const series=[...new Set(rows.map(r=>r.station))],times=rows.map(r=>new Date(r.time).getTime()),lo=Math.min(...times),hi=Math.max(...times),max=Math.max(...rows.map(r=>r.value))*1.18||1;
    const x=t=>75+(new Date(t).getTime()-lo)/(hi-lo||3600000)*680,y=v=>375-v/max*285;
    let out='';for(let i=0;i<=4;i++){const yy=y(max*i/4);out+=`<line x1="75" y1="${yy}" x2="775" y2="${yy}" class="uv-chart-grid"/><text x="60" y="${yy+4}" text-anchor="end">${(max*i/4).toFixed(1)}</text>`;}
    for(let i=0;i<=6;i++){const t=new Date(lo+(hi-lo)*i/6),xx=75+680*i/6;out+=`<text x="${xx}" y="405" text-anchor="middle">${t.toTimeString().slice(0,5)}</text>`;}
    const windows=joined().temporal_links||[];
    for(const w of windows){const a=Math.max(75,Math.min(755,x(w.window_iso[0]))),b=Math.max(75,Math.min(755,x(w.window_iso[1]))),processEnd=w.process_window_iso?.[1]?Math.max(75,Math.min(755,x(w.process_window_iso[1]))):b;if(processEnd>a)out+=`<rect x="${a}" y="65" width="${Math.max(4,processEnd-a)}" height="310" class="uv-arrival-window uv-process-envelope"/>`;if(b>a)out+=`<rect x="${a}" y="65" width="${Math.max(4,b-a)}" height="310" class="uv-arrival-window"/><text x="${a+3}" y="${48+windows.indexOf(w)*14}" class="uv-window-label">${h(w.target)} leading edge ${w.expected_window.join('–')}</text>`;}
    series.forEach((station,i)=>{const points=rows.filter(r=>r.station===station).sort((a,b)=>a.time.localeCompare(b.time));out+=`<polyline points="${points.map(r=>`${x(r.time)},${y(r.value)}`).join(' ')}" fill="none" stroke="${palette[i%palette.length]}" stroke-width="3"/>`;points.forEach(r=>out+=`<circle class="uv-observation-point" tabindex="0" role="button" aria-label="${h(station)} ${h(r.time)} ${r.value} ${h(unit)}" data-point="${rows.indexOf(r)}" cx="${x(r.time)}" cy="${y(r.value)}" r="6" fill="${palette[i%palette.length]}" stroke="white" stroke-width="2"><title>${h(station)} ${h(r.time)} · ${r.value} ${h(unit)} · ${h(r.document_id)}</title></circle>`);});
    const grouped=series.map(station=>{const items=rows.filter(r=>r.station===station).sort((a,b)=>a.time.localeCompare(b.time));return `<details class="uv-observation-group"><summary><b>${h(station)}</b><span>${items.length} observations</span></summary><div>${items.map(r=>`<button class="uv-observation-row" data-detail-point="${h(r.triple_id)}"><span>${h(r.time.slice(11,16))}</span><b>${h(r.value)}</b><small>${h(r.document_id)}</small></button>`).join('')}</div></details>`}).join('');
    host.innerHTML=`<div class="uv-chart-legend"><b>${h(metricNames[metric]||metric)} <small>${h(unit)}</small></b>${series.map((s,i)=>`<span><i style="background:${palette[i%palette.length]}"></i>${h(s)}</span>`).join('')}</div><svg class="uv-time-svg" viewBox="0 0 860 440" aria-label="Indicator trend by time"><text x="40" y="36">${h(unit)}</text>${out}<rect id="uv-brush" y="65" height="310" fill="#218c9b22" stroke="#218c9b" visibility="hidden"/></svg><div class="uv-window-cards">${windows.map((w,i)=>`<button class="${w.status==='matched'?'matched':'unmatched'}" data-window="${i}"><span>Leading edge · ${h(w.target)}</span><b>${w.expected_window.join(' – ')}</b>${w.process_window?`<p>Discharge-process arrival: ${h(w.process_window.join(' – '))}</p>`:''}<small>${h(windowEvidenceText(w))}</small></button>`).join('')||''}</div><details class="uv-observations"><summary>View detailed observations <span>${rows.length}</span></summary>${grouped}</details>${operationTimeline(events)}`;
    host.querySelectorAll('[data-point]').forEach(p=>{const fn=()=>{inspect={kind:'claim',claim:rows[+p.dataset.point]};renderInspection();};p.onclick=fn;p.onkeydown=e=>{if(e.key==='Enter')fn()};});
    host.querySelectorAll('[data-window]').forEach(b=>b.onclick=()=>{inspect={kind:'window',window:windows[+b.dataset.window]};renderInspection();});
    host.querySelectorAll('[data-detail-point]').forEach(b=>b.onclick=()=>{inspect={kind:'claim',claim:rows.find(r=>r.triple_id===b.dataset.detailPoint)};renderInspection();});
    host.querySelectorAll('[data-time-event]').forEach(button=>button.onclick=()=>{inspect={kind:'claim',claim:univiewState.claims.find(claim=>claim.triple_id===button.dataset.timeEvent)};renderInspection();});
    const svg=host.querySelector('svg');let startX=null;
    const sx=e=>{const pt=svg.createSVGPoint();pt.x=e.clientX;pt.y=e.clientY;return pt.matrixTransform(svg.getScreenCTM().inverse()).x;};
    svg.onpointerdown=e=>{if(e.target.closest('[data-point]'))return;startX=Math.max(75,Math.min(755,sx(e)));svg.setPointerCapture(e.pointerId);};
    svg.onpointermove=e=>{if(startX===null)return;const end=Math.max(75,Math.min(755,sx(e))),r=el('uv-brush');r.setAttribute('x',Math.min(startX,end));r.setAttribute('width',Math.abs(end-startX));r.setAttribute('visibility','visible');};
    svg.onpointerup=async e=>{if(startX===null)return;const end=Math.max(75,Math.min(755,sx(e))),begin=startX;startX=null;if(Math.abs(begin-end)<12)return;const iso=t=>{const d=new Date(t);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}T${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`;};await action('configure',{time_start:iso(lo+(Math.min(begin,end)-75)/680*(hi-lo)),time_end:iso(lo+(Math.max(begin,end)-75)/680*(hi-lo))},'time');};
  }
  function renderMetrics(host){
    if(scopeBlocked()||questionChanged()){renderVisual();return;}
    const d=univiewState.diagnosis,c=d?.conclusion,spatial=joined().spatial_query;
    const refs=ids=>(ids||[]).map(id=>`<button data-document="${h(id)}">${h(id)} · source</button>`).join(' ');
    let content='';
    if(univiewState.query_plan.analysis_kind==='knowledge')content=(univiewState.query_plan.document_passages||[]).filter(p=>univiewState.selected_documents.includes(p.document_id)).map(p=>`<article class="uv-chain-item"><h3>${h(p.document_id)} · ${h(result.documents.find(d=>d.id===p.document_id)?.title||'Source passage')}</h3><p>${h(p.text)}</p>${refs([p.document_id])}</article>`).join('');
    else if(univiewState.query_plan.requires_source_attribution)content=comparisonCards();
    else if(spatial)content=spatial.matches.map(item=>`<article class="uv-chain-item"><h3>${h(item.entity)}</h3><p>${h(item.description)}</p>${refs(item.documents)}</article>`).join('')||'<p>No relationship with the requested direction is registered in the current material.</p>';
    else {const observations=joined().observations||[];content=[...new Set(observations.map(r=>r.station))].map(station=>{const rows=observations.filter(r=>r.station===station);return `<article class="uv-chain-item"><h3>${h(station)}</h3><p>${new Set(rows.map(r=>r.time)).size} sampling times · ${[...new Set(rows.map(r=>metricNames[normalizedMetric(r.metric)]||r.metric))].map(h).join(', ')}</p>${refs([...new Set(rows.map(r=>r.document_id))])}</article>`;}).join('');}
    host.innerHTML=`<section class="uv-evidence-chain"><header><h3>Evidence for this answer</h3><p>${h(c?.statement||'Run the investigation to show evidence for the question.')}</p></header>${content}${d?.gaps?.length?`<section><h3>Evidence still needed</h3>${d.gaps.map(g=>`<p><b>${h(g.label)}</b> ${h(g.reason)}</p>`).join('')}</section>`:''}</section>`;
  }
  function renderEvidence(host){
    const rows=univiewState.views.relation?.rows||[],byDoc=new Map();rows.forEach(r=>{if(!byDoc.has(r.document_id))byDoc.set(r.document_id,[]);byDoc.get(r.document_id).push(r);});
    host.innerHTML=`<div class="uv-evidence-cards">${[...byDoc].map(([id,claims])=>`<article><header><button data-document="${h(id)}">▤ ${h(id)} ${h(result?.documents?.find(d=>d.id===id)?.title||'')}</button><span>${claims.length} facts</span></header>${claims.slice(0,5).map(c=>`<button class="uv-evidence-claim" data-claim-id="${h(c.triple_id)}"><span>${h(c.subject)}</span><i>${h(relationLabel(c.predicate))}</i><b>${h(c.object)}</b></button>`).join('')}${claims.length>5?`<button class="uv-link" data-all-claims="${h(id)}">View ${claims.length-5} more facts</button>`:''}</article>`).join('')}</div>`;
    host.querySelectorAll('[data-claim-id]').forEach(b=>b.onclick=()=>{inspect={kind:'claim',claim:rows.find(c=>c.triple_id===b.dataset.claimId)};renderInspection();});
    host.querySelectorAll('[data-all-claims]').forEach(b=>b.onclick=()=>openDocument(b.dataset.allClaims));
  }
  function conclusionCard(conclusion){
    if(scopeBlocked())return `<article class="uv-conclusion insufficient"><span class="uv-type">Scope not matched</span><h3>${h(conclusion.title)}</h3><p>${h(conclusion.statement)}</p><p class="uv-caution">${h(conclusion.limits)}</p></article>`;
    const state=['supported','qualified','observed','spatial','documented','compared'].includes(conclusion.status)?conclusion.status:'insufficient';
    const badge=scopeBlocked()?'Scope not matched':state==='compared'?'Candidate comparison completed':state==='documented'?'Source records found':state==='spatial'?'Spatial query completed':state==='observed'?'Monitoring observations summarized':state==='supported'?'Spatiotemporal evidence aligned':state==='qualified'?'Partial evidence':'Evidence insufficient';
    const ai=conclusion.llm_summary;
    const summary=(conclusion.ranking_statement?`<p class="uv-ranking-statement">${h(conclusion.ranking_statement)}</p>`:'')+(ai?`<div class="uv-ai-summary"><small>${ai.mode==='llm'?'Model summary':'Evidence summary'}</small><p>${h(ai.text)}${ai.provider?` <span>· ${h(ai.provider)}</span>`:''}</p></div>`:summaryPending?'<div class="uv-ai-summary pending"><small>Preparing summary</small><p>The graph query is complete; the conclusion and remaining evidence needs are being prepared.</p></div>':'');
    const answer=conclusion.llm_answer,usableAnswer=answer&&answer.mode!=='answer_unavailable',isSource=univiewState.query_plan.requires_source_attribution,isSpatial=state==='spatial',isKnowledge=state==='documented';
    const pendingText=isKnowledge?'Preparing an answer from the source definition, measurements, and applicability conditions.':isSpatial?'Preparing an answer from the requested direction, river-network path, and registered locations.':isSource?'Preparing an answer from the selected candidate sources, travel timing, monitoring, and contrary evidence.':'Preparing an answer from observed target-indicator changes and sample coverage.';
    const answerPanel=usableAnswer?`<section class="uv-ai-answer"><header><b>Answer to original question</b></header><p>${h(answer.text)}</p>${answer.citations?.length?`<div class="uv-conclusion-evidence"><span>Sources</span>${answer.citations.map(id=>`<button data-document="${h(id)}">${h(id)}</button>`).join('')}</div>`:''}<small class="uv-answer-provider">deepseek</small></section>`:answerPending?`<section class="uv-ai-answer pending"><p>${pendingText}</p></section>`:'';
    const evidenceLinks=!usableAnswer&&conclusion.evidence?.length?`<div class="uv-conclusion-evidence"><span>Evidence</span>${conclusion.evidence.map(id=>`<button data-document="${h(id)}">${h(id)}</button>`).join('')}</div>`:'';
    const fullBasis=`<details class="uv-answer-basis" open><summary>Evidence basis</summary>${summary}${conclusion.statement?`<div class="uv-conclusion-basis">${h(conclusion.statement)}</div>`:''}${evidenceLinks}</details>`;
    if(usableAnswer)return `<article class="uv-conclusion ${isDirectLookup()?'direct-answer':'answer-ready'}">${fullBasis}${answerPanel}</article>`;
    if(isDirectLookup())return `<article class="uv-conclusion direct-answer">${answerPanel||evidenceLinks}</article>`;
    return `<article class="uv-conclusion ${state}"><div class="uv-conclusion-state"><span>${badge}</span></div><h3>${h(conclusion.title)}</h3>${usableAnswer?'':summary}<div class="uv-conclusion-basis">${h(conclusion.statement)}</div>${evidenceLinks}${answerPanel}</article>`;
  }
  function comparisonCards(){
    const a=univiewState?.diagnosis?.assessment;if(!a||!univiewState.query_plan.requires_source_attribution)return '';
    const refs=ids=>(ids||[]).map(id=>`<button data-document="${h(id)}">${h(id)}</button>`).join('');
    const reasonLabels={supporting:'Supporting evidence',opposing:'Contrary evidence',comparison:'Evidence requiring validation'};
    const marker={supporting:'✓',opposing:'✕',comparison:'•'};
    const verdictLabels={supported:'Supported by current material',not_supported:'Not supported by current material',mixed:'Mixed evidence in current material',inconclusive:'Evidence remains inconclusive'};
    const cards=(a.candidates||[]).map(c=>{const assessment=c.llm_assessment; if(!assessment||assessment.verdict==='not_assessable')return '';return `<article class="uv-hypothesis ${h(assessment.verdict)}"><header><b>${h(c.source)} → ${h(c.target)}</b><span>${h(verdictLabels[assessment.verdict]||'Evidence assessment')}</span></header>${['supporting','opposing','comparison'].map(side=>assessment[side]?.length?`<details open><summary class="evidence-${side}">${marker[side]} ${reasonLabels[side]} (${assessment[side].length})</summary>${assessment[side].map(r=>`<div class="uv-assessment-reason"><p>${h(r.text)} <span class="uv-inline-sources">${refs(r.documents)}</span></p></div>`).join('')}</details>`:'').join('')}</article>`;}).join('');
    const conflicts=(a.conflicts||[]).map(c=>`<article class="uv-data-conflict"><b>${c.kind==='ratio'?'Concentration and ratio conflict':'Discharge-load and observed-increase mismatch'}</b><p>${h(c.text)}</p>${c.assumptions?`<p>${h(c.assumptions)}</p>`:''}<div class="uv-conclusion-evidence">${refs(c.documents)}</div><p><strong>Suggested next step:</strong> ${h(c.next_step)}</p></article>`).join('');
    return `<section class="uv-hypotheses"><h3>Candidate explanations and evidence</h3>${cards}</section>${conflicts?`<section class="uv-data-conflicts"><h3>Data conflicts affecting attribution</h3>${conflicts}</section>`:''}`;
  }
  function renderInspection(){
    const host=el('uv-inspection');if(!host)return;
    if(questionChanged()){host.innerHTML='<p class="uv-muted">Question changed. Start investigation to generate the corresponding answer.</p>';return;}
    const j=joined(),d=univiewState?.diagnosis,mainPaths=questionPaths(),answerReady=!!d?.conclusion?.llm_answer&&d.conclusion.llm_answer.mode!=='answer_unavailable';
    if(!inspect){
      const gapCards=d?.gaps?.map(g=>`<article class="uv-finding warning"><span>Evidence needed</span><b>${h(g.label)}</b><p>${h(g.reason)}</p></article>`).join('')||'';
      const pathCard=mainPaths.length?`<article class="uv-finding"><span>${univiewState.query_plan.requires_source_attribution?'Directed paths to the target':'Query-matched paths'}</span><b>${mainPaths.length} directed paths</b><p>${[...new Set(mainPaths.map(pathText))].slice(0,3).map(h).join('<br>')}</p></article>`:'';
      const timingCard=j.temporal_links?.length?`<article class="uv-finding"><span>Timing check</span>${j.temporal_links.map(w=>{const detail=w.process_window?`<p>Discharge-process arrival: ${h(w.process_window.join('–'))}; ${h(windowEvidenceText(w))}.</p>`:`<p>${h(windowEvidenceText(w))}.</p>`;return `<b>${h(w.target)} · leading edge ${w.expected_window.join('–')}</b>${detail}`;}).join('')}</article>`:'';
      const supplemental=answerReady?'':`${gapCards}${pathCard}${timingCard}`;
      host.innerHTML=`${d?.conclusion?conclusionCard(d.conclusion):''}${supplemental}${!d?'<div class="uv-empty-inspector"><span>⌖</span><b>Select an entity to inspect evidence</b><p>Execution distinguishes confirmed evidence from conditions that still need evidence.</p></div>':''}`;
      if(d&&!answerReady)host.insertAdjacentHTML('beforeend',policyTrace());
      return;
    }
    let body='';
    if(inspect.kind==='node'){
      const n={...(fullGraph.nodes||[]).find(x=>x.id===inspect.node.id),...inspect.node};const related=(fullGraph.links||[]).filter(e=>e.source===n.id||e.target===n.id),docs=[...new Set(related.map(e=>(e.source_title||'').split('_')[0]))];
      if(n.aggregate){host.innerHTML=`<button class="uv-link" data-uv="clear-inspector">← Back to investigation</button><h3>Related records for ${h(labels().get(n.owner)||'entity')}</h3><p>${n.memberIds.length} records are grouped here. Double-click to reveal this group.</p><p>${(n.breakdown||[]).map(item=>`${h(item.kind)} (${item.count})`).join(' · ')}</p><p>${n.memberIds.slice(0,10).map(id=>h(labels().get(id))).join('<br>')}</p>`;return;}
      const properties=nodeProperties(n);
      body=`<span class="uv-type">${h(entityClasses(n).join(' · '))}</span><h3>${h(n.label)}</h3><p>${related.length} registered facts · ${docs.length} source documents</p>${properties.length?`<h4>Time, measurements & status</h4>${properties.map(item=>{const doc=(item.source_title||'').split('_')[0];return `<div class="uv-mini-fact"><b>${h(item.predicate)}</b><p>${h(propertyValue(item))}</p>${doc?`<button class="uv-link" data-document="${h(doc)}">${h(doc)} · Open source record</button>`:''}</div>`;}).join('')}`:''}<h4>Source documents</h4>${docs.map(id=>`<button class="uv-doc-link" data-document="${h(id)}">▤ ${h(id)} · ${h(result?.documents?.find(d=>d.id===id)?.title||'Source')}</button>`).join('')}<h4>Related facts</h4>${related.slice(0,7).map(e=>`<p class="uv-mini-fact">${h(labels().get(e.source))}<br><b>${h(relationLabel(e.property))}</b> → ${h(labels().get(e.target))}</p>`).join('')}`;
      if(n.investigation){const c=n.investigation,sections={supporting:'Supporting evidence',opposing:'Contrary evidence and limits',comparison:'Comparison records'};body=`<section class="uv-finding"><span>Candidate comparison · evidence calculation and policy decision</span><h3>${h(c.source)} → ${h(c.target)}</h3><b>${h(c.verdict)}</b>${Object.entries(sections).map(([key,title])=>c[key]?.length?`<section class="uv-candidate-reasons"><h4>${title}</h4>${c[key].map(r=>`<p>${h(r.text)}</p>${r.documents.map(id=>`<button class="uv-doc-link" data-document="${h(id)}">${h(id)} · View source</button>`).join('')}`).join('')}</section>`:'').join('')}<p>${h(c.boundary)}</p></section>`+body;}
    }else if(inspect.kind==='claim'){
      const c=inspect.claim;body=`<span class="uv-type">${h(c.triple_id)} · ${h(c.document_id)}</span><h3>${h(c.station||c.subject)}</h3><p>${h(c.time||'')} ${h(metricNames[c.metric||c.predicate]||c.predicate)}</p><div class="uv-inspect-value">${h(c.value??c.object)} <small>${h(c.unit||'')}</small></div><blockquote>${h(c.evidence)}</blockquote><button class="uv-doc-link" data-document="${h(c.document_id)}">Open source document →</button>`;
    }else if(inspect.kind==='edge'){
      const e=inspect.edge;
      const facts=(e.displayFacts||[e]).map(f=>{const doc=(f.source_title||'').split('_')[0],c=univiewState?.claims?.find(c=>c.triple_id===f.triple_id);return `<section class="uv-edge-fact"><b>${h(relationLabel(f.property))}</b><blockquote>${h(c?.evidence||f.evidence_text||'Open the source document for the original record.')}</blockquote><button class="uv-doc-link" data-document="${h(doc)}">▤ ${h(doc)} · Open source</button></section>`;}).join('');
      body=`<span class="uv-type">Registered relationship · ${(e.displayFacts||[e]).length} source facts</span><h3>${h(inspect.source)} → ${h(inspect.target)}</h3>${facts}`;
      if(e.context_only)body=`<p class="uv-caution">Registered location boundary; not a directed flow to the station.</p>`+body;
    }else if(inspect.kind==='window'){
      const w=inspect.window,process=w.process_window?`<p>Discharge-process arrival: ${h(w.process_window.join('–'))}${w.discharge_ended_at?` · discharge ended ${h(w.discharge_ended_at)}`:''}</p>`:'';body=`<span class="uv-type">Segment travel-time calculation</span><h3>${h(w.source)} → ${h(w.target)}</h3><div class="uv-inspect-value">Leading edge: ${w.expected_window.join('–')}</div><p>Discharge start ${h(w.from)} · cumulative ${w.duration_minutes.join('–')} min</p>${process}${w.segments.map(c=>`<div class="uv-mini-fact"><b>${h(c.from)} → ${h(c.to)}</b><p>${h(c.value.split('|')[1])}</p><button data-document="${h(c.document_id)}" class="uv-link">${h(c.document_id)} · View travel-time source</button></div>`).join('')}<p>${h(windowEvidenceText(w))}. The leading edge indicates earliest arrival; the process interval extends to discharge end time.${w.status!=='matched'?' A nearby sample is not treated as a window hit.':''}</p>`;
    }
    if(inspect.kind==='node'&&univiewState&&isExplorable((fullGraph.nodes||[]).find(x=>x.id===inspect.node.id)||inspect.node)){
      const n=inspect.node,visible=univiewState.spatial_exploration?.nodes?.find(x=>x.id===n.id),expanded=univiewState.exploration?.expanded?.includes(n.label),seed=univiewState.exploration?.seeds?.includes(n.label);
      const paths=[...new Set((visible?.visibility_reasons||[]).filter(r=>r.kind==='evidence_path').map(r=>r.text))];
      const adjacency=(univiewState.spatial_exploration?.links||[]).filter(e=>e.source===n.id||e.target===n.id);
      const facts=[...new Map(adjacency.map(e=>{const text=`${labels().get(e.source)} ${e.context_only?'inflow interval (not a flow direction)':relationLabel(e.property)} ${labels().get(e.target)}`;return [text,{text,doc:(e.source_title||'').split('_')[0]}];})).values()];
      body=`<div class="uv-node-explore"><b>River-network position of ${h(n.label)}</b>${visible?.river_positions?.map(p=>`<p>${h(p.river)} ${h(p.position)} <button data-document="${h(p.document_id)}">${h(p.document_id)}</button></p>`).join('')||''}${facts.map(r=>`<p>${h(r.text)} <button data-document="${h(r.doc)}">${h(r.doc)}</button></p>`).join('')||'<p>No registered relationship is currently visible for this entity.</p>'}${paths.length?`<details><summary>Related paths · ${paths.length}</summary>${paths.map(p=>`<p>${h(p)}</p>`).join('')}</details>`:''}</div>`+body;
    }
    if(inspect.kind==='claim'){
      const context=inspect.claim.scope_context||univiewState?.claims?.find(c=>c.triple_id===inspect.claim.triple_id)?.scope_context;
      if(context)body+=`<section class="uv-record-scope"><h4>Why this record is in scope</h4><p>${h(context.basis)}</p><p>Object: ${h(context.entity)}${context.time_start?` · ${h(context.time_start)} to ${h(context.time_end)}`:' · no validity period registered'}</p></section>`;
    }
    host.innerHTML=`<button class="uv-link" data-uv="clear-inspector">← Back to investigation</button><div class="uv-inspector-detail">${body}</div>`;
  }
  function stageOutput(id,s){
    if(scopeBlocked()&&id==='valid-filter')return {count:0,detail:'No evidence scope matched; no stations or observations included'};
    const shared=s?.shared_results||{}, rows=shared[id];
    if(id==='scan'){
      const docs=[...new Set((rows||[]).map(x=>(x.source_document||'').split('_')[0]).filter(Boolean))];
      return {count:(rows||[]).length,detail:`${docs.length} documents · ${docs.join(', ')||'no sources'}`};
    }
    if(id==='semantic-map'){
      const validated=(rows||[]).filter(x=>x.ontology_match).length, sample=(rows||[]).slice(0,2).map(x=>`${x.subject} · ${relationLabel(x.predicate)} · ${x.object}`).join('；');
      return {count:(rows||[]).length,detail:`${validated} ontology-validated facts${sample?` · ${sample}`:''}`};
    }
    if(id==='valid-filter'){
      const f=s?.filters||{}, scope=[f.stations?.length?`stations ${f.stations.join(', ')}`:'all stations',f.time_start&&f.time_end?`${f.time_start.slice(11,16)}–${f.time_end.slice(11,16)}`:'full day'];
      const sample=rows?.[0]?`${rows[0].subject} · ${relationLabel(rows[0].predicate)} · ${rows[0].object}`:'';
      return {count:(rows||[]).length,detail:`${scope.join(' · ')} · retained joinable facts${sample?` · ${sample}`:''}`};
    }
    if(id==='join'){
      const paths=rows?.paths||[],obs=rows?.observations||[],events=rows?.time_events||[],windows=rows?.temporal_links||[],path=paths[0]?.nodes?.join(' → '),window=windows[0],observation=obs[0];
      return {count:paths.length,detail:`${paths.length} paths · ${obs.length} observations · ${events.length} time states · ${windows.length} windows${path?` · ${path}`:''}${window?` · ${window.expected_window.join('–')}`:''}${observation?` · ${observation.station} ${observation.metric} ${observation.value} ${observation.unit} (${observation.time.slice(11,16)})`:''}`};
    }
    const view=s?.views?.[id], count=view?(view.rows||view.paths||[]).length:0;
    return {count,detail:view?.summary||'Run this view to show results'};
  }
  function renderDAG(){
    if(questionChanged()){el('uv-dag').innerHTML='<p class="uv-muted">Question changed. Start investigation to show the new execution stages and outputs.</p>';return;}
    const s=univiewState;const nodes=s?.shared_dag||[{id:'scan',label:'Source scan'},{id:'semantic-map',label:'Semantic mapping'},{id:'valid-filter',label:'Scope filtering'},{id:'join',label:'Evidence joins'}];const labels={scan:'Source scan','semantic-map':'Semantic mapping','valid-filter':'Scope filtering',join:'Evidence joins',time:'Time operator',spatial:'River-network operator',metric:'Indicator operator',relation:'Evidence operator'};
    const sharedNodes=nodes.filter(n=>!['time','spatial','metric','relation'].includes(n.id));
    const isReady=id=>['spatial','time','metric','relation'].includes(id)?!!s?.views?.[id]:Object.prototype.hasOwnProperty.call(s?.shared_results||{},id);
    const operator=(n,button=false)=>{const out=stageOutput(n.id,s),ready=isReady(n.id),status=n.status||'pending',stateLabel=status==='reused'?'Reused':status==='done'?'Computed now':'Pending';return `${button?'<button class="uv-operator '+status+'" data-view-mode="'+n.id+'" data-write>':'<div class="uv-operator '+status+'"'}><small>${stateLabel}</small><b>${labels[n.id]}</b><span>${ready?(n.output_summary||`${out.count} items`):'Run to show stage output'}</span>${ready?`<em>${h(out.detail)}</em>`:''}${button?'</button>':'</div>'}`;};
    const trace=sharedNodes.map(n=>{const out=stageOutput(n.id,s),ready=isReady(n.id);return `<article class="uv-stage-result ${n.status||'pending'}"><div><small>${n.status==='reused'?'Reused':n.status==='done'?'Completed':'Pending'}</small><b>${labels[n.id]}</b></div><strong>${ready?`${out.count} items`:'—'}</strong><p>${h(ready?out.detail:'Run investigation to show stage output')}</p></article>`;}).join('');
    const active=s?.active_view,n=active&&nodes.find(x=>x.id===active),viewResult=active&&s?.views?.[active],viewOut=active?stageOutput(active,s):null;
    const viewTrace=active?`<article class="uv-stage-result uv-stage-view ${n?.status||'pending'}"><div><small>${n?.status==='reused'?'Reused':n?.status==='done'?'Completed':'Pending'}</small><b>${labels[active]}</b></div><strong>${viewOut?.count||0} items</strong><p>${h(viewResult?.summary||viewOut?.detail||'Run this view to show results')}</p></article>`:'';
    el('uv-dag').innerHTML=`<div class="uv-dag-flow"><div class="uv-dag-shared">${sharedNodes.map(n=>operator(n)).join('<i>→</i>')}</div><div class="uv-dag-branches">${['spatial','time','metric','relation'].map(v=>{const node=nodes.find(x=>x.id===v)||{id:v};return operator(node,true);}).join('')}</div></div><div class="uv-stage-heading"><b>Stage output</b><span>${active?'Current path: '+labels[active]:'No view executed'}</span></div><div class="uv-stage-results">${trace}${viewTrace}</div>`;
  }
  function openModal(title,subtitle,body,footer=''){modal.innerHTML=`<header><div><span class="uv-section-label">UNIVIEW / INVESTIGATION</span><h2>${title}</h2><p>${subtitle}</p></div><button id="uv-modal-close" aria-label="Close dialog">×</button></header><div class="uv-modal-body">${body}</div>${footer?`<footer>${footer}</footer>`:''}`;el('uv-modal-close').onclick=()=>modal.close();if(!modal.open)modal.showModal();}
  function openSources(){
    sourceSelection=new Set(univiewState?.selected_documents||[]);
    openModal('Select investigation materials','Selected documents participate in execution. Review the source text before deciding whether to include it.',`<div class="uv-source-layout"><div>${(result?.documents||[]).map(d=>`<div class="uv-source-choice"><label><input type="checkbox" data-source="${h(d.id)}" ${sourceSelection.has(d.id)?'checked':''}><span><b>${h(d.id)} ${h(d.title)}</b><small>${h(d.type)} · ${d.chunks.length} chunks · ${h(sourceWhy(d.id))}</small></span></label><button data-preview="${h(d.id)}">Read</button></div>`).join('')}</div><article id="uv-source-preview"><h3>Review material first</h3><p>Sources are either required by ontology-constrained scope, selected from the embedding Top-10 pool through the validated query contract, or added because a river-network station has matching monitoring records. Unselected sources remain in the full resource graph but do not participate in evidence joins for this investigation.</p></article></div>`,`${univiewState?'<span>Preserve the investigation target and revalidate sources and dependent results.</span><button class="uv-primary" id="uv-apply-sources">Apply sources and re-run</button>':'<span>Parse a question first, then select investigation materials.</span>'}`);
    modal.querySelectorAll('[data-source]').forEach(x=>x.onchange=()=>{if(x.checked)sourceSelection.add(x.dataset.source);else sourceSelection.delete(x.dataset.source)});
    modal.querySelectorAll('[data-preview]').forEach(b=>b.onclick=()=>{const d=result.documents.find(d=>d.id===b.dataset.preview);el('uv-source-preview').innerHTML=`<h3>${h(d.title)}</h3>${d.chunks.map(c=>`<small>${h(c.id)}</small><p>${h(c.text)}</p>`).join('')}`;});
    el('uv-apply-sources')?.addEventListener('click',()=>{if(!sourceSelection.size)return;modal.close();action('configure',{selected_documents:[...sourceSelection]});});
  }
  function openCandidateMaterials(){
    const candidates=univiewState?.diagnosis?.assessment?.candidates||[];
    const labels=[...new Set(candidates.map(item=>item.source).filter(Boolean))];
    const evidenceByDocument=new Map();
    candidates.forEach(candidate=>['supporting','opposing','comparison'].forEach(side=>(candidate[side]||[]).forEach(record=>(record.documents||[]).forEach(id=>{
      const prior=evidenceByDocument.get(id)||[];prior.push(`${candidate.source}: ${side}`);evidenceByDocument.set(id,prior);
    }))));
    const docs=(result?.documents||[]).map(doc=>{
      const text=(doc.chunks||[]).map(chunk=>chunk.text||'').join('\n');
      const mentions=labels.filter(label=>text.includes(label));
      return {...doc,mentions,linked:evidenceByDocument.get(doc.id)||[]};
    }).filter(doc=>doc.mentions.length||doc.linked.length);
    const selected=new Set(univiewState?.selected_documents||[]);
    openModal('Candidate entity materials','Review source records mentioning the current alternatives. Add a document only when it contains evidence relevant to a candidate, such as shutdown, pump state, valve position, operation window, or sampling record.',`${docs.length?'<div class="uv-modal-action-row"><button class="uv-primary" id="uv-apply-candidate-sources">Add selected materials and re-run</button></div>':''}<div class="uv-source-layout"><div>${docs.map(doc=>`<div class="uv-source-choice"><label><input type="checkbox" data-candidate-source="${h(doc.id)}" ${selected.has(doc.id)?'checked':''}><span><b>${h(doc.id)} ${h(doc.title)}</b><small>${h(doc.linked.length?`Already linked: ${doc.linked.join(' · ')}`:`Mentions: ${doc.mentions.join(', ')}`)}</small></span></label><button data-candidate-preview="${h(doc.id)}">Read</button></div>`).join('')||'<p class="uv-muted">No additional published document currently mentions these candidate entities.</p>'}</div><article id="uv-candidate-preview"><h3>Candidate evidence review</h3><p>Use this to look for contrary evidence before treating a river-network path as support. Examples include a recorded shutdown, no-flow state, closed valve, inactive pump, or an incompatible discharge time.</p></article></div>`);
    modal.querySelectorAll('[data-candidate-preview]').forEach(button=>button.onclick=()=>{const doc=docs.find(item=>item.id===button.dataset.candidatePreview);el('uv-candidate-preview').innerHTML=`<h3>${h(doc.title)}</h3>${doc.chunks.map(chunk=>`<small>${h(chunk.id)}</small><p>${h(chunk.text)}</p>`).join('')}`;});
    el('uv-apply-candidate-sources')?.addEventListener('click',()=>{const reviewed=[...modal.querySelectorAll('[data-candidate-source]:checked')].map(input=>input.dataset.candidateSource);const next=[...new Set([...(univiewState?.selected_documents||[]),...reviewed])];if(!next.length)return;modal.close();action('configure',{selected_documents:next});});
  }
  function openDocument(id){const doc=result?.documents?.find(d=>d.id===id);if(!doc)return;openModal(`${h(id)} · ${h(doc.title)}`,'Source material · every fact can be traced to a text segment below',`<article class="uv-document">${doc.chunks.map(c=>`<small>${h(c.id)}</small><p>${h(c.text)}</p>`).join('')}</article>`);}
  function openEntities(){
    if(!univiewState)return;
    const scope=univiewState.exploration||{},selected=new Set(scope.seeds||[]),options=(fullGraph?.nodes||[]).filter(isExplorable).sort((a,b)=>Number(selected.has(b.label))-Number(selected.has(a.label))||Number(isDetailRecord(a))-Number(isDetailRecord(b))||a.label.localeCompare(b.label));
    openModal('Spatial exploration: choose extracted entities','Start with one-hop neighbors. Continue expanding node by node. This exploration does not change the question, monitoring statistics, or conclusion.',`<label class="uv-field-label">Relationship direction<select id="uv-explore-direction"><option value="both">Both directions (registered arrows retained)</option><option value="outgoing">Outgoing only</option><option value="incoming">Incoming only</option></select></label><input id="uv-entity-search" placeholder="Search an outlet, reach, station, or extracted entity" aria-label="Search extracted entities"><label class="uv-record-toggle"><input type="checkbox" id="uv-show-detail-records"> Show observation and response records</label><p id="uv-entity-count" class="uv-muted" role="status"></p><div class="uv-entity-choices">${options.map(n=>`<label data-entity-choice="${h(n.label.toLowerCase())}" data-detail-record="${isDetailRecord(n)}"><input type="checkbox" data-explore-seed="${h(n.label)}" ${selected.has(n.label)?'checked':''}><span><b>${h(n.label)}</b><small>${h(entityClasses(n).join(' / ')||n.kind)}</small></span></label>`).join('')}</div><p id="uv-entity-message" role="status">Selected materials and enabled relationships limit the neighbor set. A seed with no current relationship remains isolated. Values, timestamps, and states remain attributes. Observation and response records can be shown or searched.</p>`,`<button class="uv-primary" id="uv-apply-entities">Apply seeds and show one-hop relationships</button>`);
    el('uv-explore-direction').value=scope.direction||'both';
    const filterChoices=()=>{const term=el('uv-entity-search').value.trim().toLowerCase(),showDetails=el('uv-show-detail-records').checked,rows=[...modal.querySelectorAll('[data-entity-choice]')];rows.forEach(row=>{const chosen=row.querySelector('input').checked;row.hidden=!chosen&&(!row.dataset.entityChoice.includes(term)||(row.dataset.detailRecord==='true'&&!showDetails&&!term));});el('uv-entity-count').textContent=`Showing ${rows.filter(row=>!row.hidden).length} / ${rows.length} entities · ${rows.filter(row=>row.querySelector('input').checked).length} selected`;};
    el('uv-entity-search').oninput=filterChoices;el('uv-show-detail-records').onchange=filterChoices;
    modal.querySelectorAll('[data-explore-seed]').forEach(input=>input.onchange=filterChoices);filterChoices();
    el('uv-apply-entities').onclick=()=>{const seeds=[...modal.querySelectorAll('[data-explore-seed]:checked')].map(x=>x.dataset.exploreSeed);if(!seeds.length||seeds.length>30){el('uv-entity-message').textContent='Select 1–30 entities.';return;}const direction=el('uv-explore-direction').value;modal.close();inspect=null;explore({seeds,direction});};
  }
  function policyTrace(){
    return '';
  }
  function mountPolicyEditor(){
    const p=univiewState?.decision_policy;if(!p)return;
    const labels={ratio_tolerance:'Concentration-ratio absolute tolerance',fingerprint_relative_tolerance:'Mixing-prediction relative tolerance',load_gap_factor:'Load-order gap factor'};
    modal.querySelector('.uv-modal-body').insertAdjacentHTML('afterbegin',`<section class="uv-policy-editor"><h3>Screening policy · editable and reproducible</h3><p>These are screening assumptions, not regulations. The first satisfied rule applies; missing facts remain unknown. Changing a value regenerates the conclusion while reusing valid query results.</p><div class="uv-policy-inputs">${Object.entries(p.parameters).map(([k,v])=>`<label>${labels[k]}<input type="number" step="any" data-policy-param="${k}" value="${v}"></label>`).join('')}</div><button id="uv-propose-policy">Ask DeepSeek to propose a policy draft from current materials</button><p id="uv-policy-message" role="status">${h(p.provenance)}</p><details><summary>View or edit all rule branches (advanced)</summary><textarea id="uv-policy-json" aria-label="Decision policy JSON" spellcheck="false">${h(JSON.stringify(p,null,2))}</textarea></details></section>`);
    modal.querySelectorAll('[data-policy-param]').forEach(input=>input.oninput=()=>{try{const draft=JSON.parse(el('uv-policy-json').value);draft.parameters[input.dataset.policyParam]=Number(input.value);el('uv-policy-json').value=JSON.stringify(draft,null,2);}catch(e){el('uv-policy-message').textContent='Correct the advanced policy JSON first.';}});
    el('uv-policy-json').oninput=()=>{try{const draft=JSON.parse(el('uv-policy-json').value);modal.querySelectorAll('[data-policy-param]').forEach(input=>input.value=draft.parameters?.[input.dataset.policyParam]??'');}catch(e){/* Keep the draft while typing. */}};
    el('uv-propose-policy').onclick=async e=>{const button=e.currentTarget,field=el('uv-policy-json'),notice=el('uv-policy-message');button.disabled=true;notice.textContent='DeepSeek is generating and validating a draft; format failures are repaired up to three times…';try{const draft=await api('policy/propose',{session_id:univiewState.session_id,view:mode==='resources'?'spatial':mode});if(!field.isConnected)return;field.value=JSON.stringify(draft.policy,null,2);field.dispatchEvent(new Event('input'));notice.textContent=`The draft passed type validation${draft.validation_repairs?`; repaired ${draft.validation_repairs} time(s)`:''}. It is not applied. Sources: ${draft.source_documents.join(', ')}. ${draft.policy.provenance} Review the conditions, then select Apply constraints and re-run.`;}catch(error){notice.textContent='Draft generation failed: '+error.message;}finally{button.disabled=false;}};
  }
  function openOntology(){
    const s=univiewState,items=s?.ontology_candidates||[];
    const selected={class:new Set(s?.query_plan.active_concepts||[]),relation:new Set(s?.query_plan.active_relations||[]),attribute:new Set(s?.query_plan.active_attributes||s?.query_plan.attributes||[]),constraint:new Set(s?.query_plan.active_constraints||[])};
    const groupFor=item=>{const text=`${item.id} ${item.label} ${(item.domain||[]).join(' ')} ${(item.range||[]).join(' ')}`.toLowerCase(),tags=item.view_tags||[];
      if(tags.includes('spatial')||/(river|reach|spatial|upstream|located|connected|discharge)/.test(text))return 'spatial';
      if(/(monitor|observation|indicator|nh3|nitrogen|oxygen|chloride|conductivity|temperature|metric)/.test(text)||tags.includes('metric'))return 'monitoring';
      if(/(pump|valve|facility|equipment|meter|sampler|operation|maintenance|shutdown|state|status|flow)/.test(text)||tags.includes('time'))return 'operations';
      if(/(enterprise|organization|company|operator)/.test(text))return 'organization';
      return 'evidence';
    };
    const labels={spatial:['Spatial graph','River-network concepts and the only relations permitted in the spatial projection.'],monitoring:['Monitoring and indicators','Stations, observations, and measurable attributes.'],operations:['Facilities and operations','Pumps, valves, equipment states, maintenance, flow, and time-bearing facts.'],organization:['Organizations','Operator and organizational context.'],evidence:['Evidence and constraints','Supporting concepts, relations, provenance, and execution constraints.']};
    const typeLabel={class:'CONCEPT',relation:'RELATION',attribute:'ATTRIBUTE',constraint:'CONSTRAINT'};
    const choice=item=>`<label class="uv-ontology-choice"><input data-uv-${item.kind}="${h(item.id)}" type="checkbox" ${selected[item.kind]?.has(item.id)?'checked':''}><span><b>${h(item.label)}</b><code>${h(item.id)}</code><strong class="uv-ontology-kind ${h(item.kind)}">${typeLabel[item.kind]||item.kind}</strong><small>${h((item.domain||[]).join(' / ')||item.unit||item.datatype||'Registered ontology capability')}</small></span></label>`;
    const section=key=>{const rows=items.filter(item=>groupFor(item)===key);const [title,detail]=labels[key];return `<section class="uv-ontology-selection"><header><h3>${title}</h3><p>${detail}</p></header>${rows.map(choice).join('')||'<p class="uv-muted">No ranked capability in this group.</p>'}</section>`;};
    openModal('Ontology-guided investigation scope','DeepSeek selects registered IDs only from the ranked Top-30 capability slice. The selected document chunk pool is the boundary for triple retrieval; every graph/view projection then uses the resulting shared valid facts.',`<div class="uv-ontology-selection-grid">${['spatial','monitoring','operations','organization','evidence'].map(section).join('')}</div>`,s?'<span>New published ontology elements receive the same view tags from their registered class, relation, or attribute metadata. Changes recompute one shared evidence state.</span><button class="uv-primary" id="uv-apply-ontology">Apply ontology scope and re-run</button>':'');
    el('uv-apply-ontology')?.addEventListener('click',()=>{const payload={active_concepts:[...modal.querySelectorAll('[data-uv-class]:checked')].map(x=>x.dataset.uvClass),active_relations:[...modal.querySelectorAll('[data-uv-relation]:checked')].map(x=>x.dataset.uvRelation),active_attributes:[...modal.querySelectorAll('[data-uv-attribute]:checked')].map(x=>x.dataset.uvAttribute),active_constraints:[...modal.querySelectorAll('[data-uv-constraint]:checked')].map(x=>x.dataset.uvConstraint)};modal.close();action('configure',payload);});
  }
  function openHistory(){const stageNames={scan:'Source scan','semantic-map':'Semantic mapping','valid-filter':'Scope filtering',join:'Evidence joins',spatial:'River-network view',time:'Time view',metric:'Indicator view',relation:'Evidence view'},operationNames={configure:'Investigation conditions updated',add_sources:'Investigation materials added',add_stations:'Comparison station added',undo:'Reverted to previous conditions'};openModal('Investigation operation history','Records scope changes, stage outputs, and shared-operator reuse.',`<div class="uv-history-list">${(univiewState?.history||[]).slice().reverse().map((x,i)=>{const stages=x.stage_outputs||{};const stageText=Object.entries(stages).map(([id,out])=>`${stageNames[id]||id}: ${out.detail||out.count||0}`).join('<br>');return `<article><span>${h(x.timestamp)}</span><b>${h(names[x.view]||operationNames[x.operation]||x.operation)}</b><p>${x.changes?h(JSON.stringify(x.changes)): `Computed: ${h((x.computed_nodes||[]).map(id=>stageNames[id]||id).join(' → ')||'none')}<br>Reused: ${h((x.reused_nodes||[]).map(id=>stageNames[id]||id).join(' → ')||'none')}<br>${stageText}<br>Elapsed: ${h(x.elapsed_ms??'—')} ms`}</p></article>`;}).join('')||'<p>No execution history.</p>'}</div>`);}
  // Replace the legacy entry points while keeping its document and evaluation pages.
  renderUniView = state=>{univiewState=state;render();};
  runUniView = start;
  el('query-run').onclick=start;
  el('run').onclick=start;
  el('run').innerHTML='Start investigation';
  el('reset').onclick=()=>{univiewState=null;mode='resources';inspect=null;lastSummary=null;render();};
  el('question').addEventListener('input',()=>{
    if(!univiewState)return;
    // The resource map is independent from a draft question.  Do not rebuild
    // or settle the full graph while the user is typing; only a new
    // investigation may replace its evidence state.
    if(mode!=='resources'){++layoutRun;render();}
    if(questionChanged())message('Question changed · start a new investigation to update scope, evidence, and answer.');
  });
  const oldLoad=loadOverview;
  loadOverview=async()=>{await oldLoad();if(activeGraphDatabase&&activeGraphDatabase!==currentBusinessDatabase)await loadBusinessGraph(activeGraphDatabase);render();};
  render();
  loadBusinessDatabases();
  // The existing script already requested the corpus; observe completion once.
  const ready=setInterval(()=>{if(fullGraph&&result?.documents){clearInterval(ready);render();}},200);
  setTimeout(()=>clearInterval(ready),30000);
})();
