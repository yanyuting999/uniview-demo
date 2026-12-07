from pathlib import Path

p = Path('src/services/uniview.py')
s = p.read_text(encoding='utf-8')

def replace(name, text):
    global s
    start = s.index('def ' + name + '(')
    end = s.find('\n\ndef ', start + 4)
    if end < 0:
        end = len(s)
    s = s[:start] + text.strip() + '\n' + s[end:]

replace('_ontology_plan', '''
def _ontology_plan(question: str, data: dict, schema: dict) -> dict:
    text = _norm(question)
    entities = [e['label'] for e in data['entities'] if _entity_type(data, e['id']) in {'MonitoringStation', 'DischargeOutlet', 'PumpStation', 'AgriculturalDrain', 'RiverReach'}]
    targets = [label for label in entities if re.search(r'(?<![a-z0-9-])' + re.escape(label.lower()) + r'(?![a-z0-9-])', text)]
    stations = [x for x in targets if _entity_type(data, x) == 'MonitoringStation']
    sources = [x for x in targets if _entity_type(data, x) in {'DischargeOutlet', 'PumpStation', 'AgriculturalDrain'}]
    # Source candidates come from typed entities, never from the expected answer.
    if not sources:
        sources = [x for x in entities if _entity_type(data, x) in {'DischargeOutlet', 'PumpStation', 'AgriculturalDrain'}]
    if not stations:
        stations = [x for x in entities if _entity_type(data, x) == 'MonitoringStation']
    concepts = [{'id': _entity_type(data, x), 'label': x, 'kind': '实体', 'matched': x} for x in targets]
    attributes = []
    for aliases, attr, label in [(['氨氮','nh3-n'], 'observedNH3N','氨氮 / NH3-N'), (['总氮'], 'observedTN','总氮 / TN'), (['溶解氧'], 'observedDO','溶解氧 / DO'), (['电导率'], 'conductivity','电导率'), (['氯离子'], 'chloride','氯离子')]:
        matched = next((a for a in aliases if a in text), None)
        if matched:
            attributes.append(attr)
            concepts.append({'id': attr, 'label': label, 'kind': '属性', 'matched': matched})
    date = re.search(r'(20\\d{2})\\s*(?:年|-)\\s*(\\d{1,2})\\s*(?:月|-)\\s*(\\d{1,2})', question)
    date_value = f'{int(date[1]):04d}-{int(date[2]):02d}-{int(date[3]):02d}' if date else ''
    relations = [x['id'] for x in _catalog(data).get('relations', [])]
    return {'intent': '关联调查' if any(x in text for x in ['有关','上游','下游','排放']) else '对比探索',
        'target_entities': targets, 'start_terms': sources, 'end_terms': stations,
        'date': date_value, 'concepts': concepts, 'relations': relations, 'attributes': attributes,
        'constraints': [{'id':'time-window','label':'计算传播到达窗口','source':'排放开始时间 + 逐段水文时长'}],
        'candidate_paths': [{'label':'候选源项 → 有向河网 → 所选断面','relations': ['dischargesTo','connectedTo','upstreamOf']}],
        'required_evidence': []}
''')

replace('_temporal_alignment', '''
def _temporal_alignment(claims: list[dict], end_terms: list[str] | None = None, allowed_pairs: set | None = None) -> list[dict]:
    travel = defaultdict(list)
    for c in claims:
        if c['predicate'] != 'travelTimeTo':
            continue
        match = re.match(r'([^|]+)\\|(\\d+)\\s*[-~至]\\s*(\\d+)\\s*(min|分钟|小时)', str(c['object']))
        if match:
            target, low, high, unit = match.groups()
            factor = 60 if unit == '小时' else 1
            travel[c['subject']].append((target, int(low)*factor, int(high)*factor, c))
    output = []
    for start in [c for c in claims if c['predicate'] == 'dischargeStartedAt']:
        try:
            origin = datetime.fromisoformat(start['object'])
        except ValueError:
            continue
        queue = deque([(start['subject'], 0, 0, [], {start['subject']})])
        while queue:
            node, low, high, segments, seen = queue.popleft()
            if segments and (not end_terms or node in end_terms) and (allowed_pairs is None or (start['subject'], node) in allowed_pairs):
                lower, upper = origin + timedelta(minutes=low), origin + timedelta(minutes=high)
                observations = []
                for c in claims:
                    timestamp = _extract_time(c['subject'])
                    if c['subject'].split(':',1)[0] == node and timestamp and lower <= datetime.fromisoformat(timestamp) <= upper and c['predicate'] in {'observedNH3N','observedTN','observedDO','followupNH3N','followupDO'}:
                        observations.append({'triple_id':c['triple_id'],'time':timestamp[-5:],'timestamp':timestamp,'predicate':c['predicate'],'value':c['object'],'document_id':c['document_id'],'evidence':c['evidence']})
                output.append({'kind':'discharge_to_station','source':start['subject'],'from':origin.strftime('%H:%M'),'target':node,
                    'expected_window':[lower.strftime('%H:%M'),upper.strftime('%H:%M')],
                    'window_iso':[lower.isoformat(),upper.isoformat()], 'duration_minutes':[low,high],
                    'segments':[{'from':x['subject'],'to':x['object'].split('|')[0],'value':x['object'],'triple_id':x['triple_id'],'document_id':x['document_id']} for x in segments],
                    'matched_observations':observations,'sources':sorted({start['document_id']} | {x['document_id'] for x in segments+observations}),
                    'method':'排放开始时间 + 沿有向河网的逐段传播时长区间累加','status':'matched' if observations else 'computed_no_observation'})
            if len(segments) >= 6:
                continue
            for target, lo, hi, c in travel[node]:
                if target not in seen:
                    queue.append((target, low+lo, high+hi, segments+[c], seen|{target}))
    return output
''')

replace('_run_view', '''
def _run_view(view: str, claims: list[dict], data: dict, plan: dict, joined: dict | None = None) -> dict:
    joined = joined or {}
    if view == 'spatial':
        paths = joined.get('paths', [])
        return {'view':view,'title':'河网关系','paths':paths,'summary':f'当前来源与关系条件支持 {len(paths)} 条有向路径。路径相符仅表示关联证据，不等于因果确认。'}
    if view == 'time':
        rows = joined.get('observations', [])
        return {'view':view,'title':'时间趋势','rows':rows,'temporal_links':joined.get('temporal_links',[]),'summary':f'在当前断面与时间范围内关联 {len(rows)} 条指标观测；点击曲线上的点查看原始证据。'}
    if view == 'metric':
        rows = [x for x in claims if x['predicate'] in {'observedNH3N','observedTN','observedDO','followupNH3N','followupDO','conductivity','chloride','NH3N_TN_Ratio','dischargeNH3N','dischargeTN','sampleNH3N'}]
        return {'view':view,'title':'指标比较','rows':rows,'observations':joined.get('observations',[]),'comparison':_metric_comparison(rows),'summary':f'按本体属性与单位分组，保留 {len(rows)} 条数值证据；不同单位不混用同一数轴。'}
    return {'view':view,'title':'证据关系','rows':claims,'paths':joined.get('paths',[]),'summary':f'{len(claims)} 条有效事实可回溯到文档与原文位置。'}
''')

replace('execute', '''
def execute(session_id: str, view: str, operation: str = 'inspect') -> dict:
    state = get_session(session_id)
    if not state:
        raise KeyError(session_id)
    if view not in {'time','spatial','metric','relation'}:
        raise ValueError('未知分析视角')
    started = time.perf_counter()
    data, schema = _load()
    plan = state['query_plan']
    filters = state.get('filters', {})
    selected = set(state['selected_documents'])
    version = _digest([data, schema])
    cache = state.setdefault('operator_cache', {})
    shared = {}
    computed, reused = [], []
    signatures = {}
    def stage(identifier, args, compute):
        node = next(n for n in state['shared_dag'] if n['id'] == identifier)
        signature = _digest([identifier, args])
        signatures[identifier] = signature
        before = time.perf_counter()
        if cache.get(identifier, {}).get('signature') == signature:
            value = deepcopy(cache[identifier]['output'])
            reused.append(identifier)
            node['status'] = 'reused'
        else:
            value = compute()
            cache[identifier] = {'signature':signature, 'output':deepcopy(value)}
            computed.append(identifier)
            node['status'] = 'done'
        node['elapsed_ms'] = round((time.perf_counter()-before)*1000,3)
        node['output_summary'] = f"{len(value) if isinstance(value,list) else len(value.get('paths',value.get('rows',[])))} 项"
        node['signature'] = signature[:12]
        shared[identifier] = value
        return value
    scanned = stage('scan', [version, sorted(selected)], lambda: [x for x in data['triple_records'] if x['source_document'].split('_',1)[0] in selected])
    mapped = stage('semantic-map', [signatures['scan'], data.get('ontology_catalog')], lambda: _claims({**data,'triple_records':scanned}, selected, plan))
    state['claims'] = mapped
    valid = stage('valid-filter', [signatures['semantic-map'], filters.get('stations'), filters.get('time_start'), filters.get('time_end'), plan['active_relations']], lambda: _scope_claims(mapped, filters, plan, data))
    joined = stage('join', [signatures['valid-filter'],plan['start_terms'],plan['end_terms'],plan['active_constraints']], lambda: _join_evidence(valid, data, plan))
    result = stage(view, [signatures['join'], view], lambda: _run_view(view, valid, data, plan, joined))
    result.update({'operation':operation,'reused_nodes':reused,'computed_nodes':computed,'elapsed_ms':round((time.perf_counter()-started)*1000,2)})
    state['shared_results'] = {k:v for k,v in shared.items() if k in {'scan','semantic-map','valid-filter','join'}}
    # A different source, ontology, or filter must never leave a stale view visible.
    for other in list(state['views']):
        expected = _digest([other,[signatures['join'],other]])
        if cache.get(other,{}).get('signature') != expected:
            state['views'].pop(other,None)
            next(n for n in state['shared_dag'] if n['id']==other)['status']='pending'
    state['views'][view] = result
    state['active_view'] = view
    state['status'] = 'exploring'
    state['data_version'] = version[:16]
    state['history'].append({'view':view,'operation':operation,'reused_nodes':reused,'computed_nodes':computed,'timestamp':datetime.now().isoformat(timespec='seconds')})
    state['diagnosis'] = _diagnose(state, data, valid, joined)
    state['advisor'] = _advisor(state)
    _save(state)
    return {'state':state,'result':result}
''')

replace('_advisor', '''
def _advisor(state: dict) -> list[dict]:
    suggestions = []
    for gap in state.get('diagnosis',{}).get('gaps',[]):
        if gap.get('documents'):
            suggestions.append({'id':gap['id'],'view':'spatial','label':gap['action_label'],'reason':gap['reason'],'operation':'add_sources','documents':gap['documents']})
    data, _ = _load()
    targets = set(state.get('filters',{}).get('stations',[]))
    labels = {e['id']:e['label'] for e in data['entities']}
    downstream = sorted({labels[e['target']] for e in data['relations'] if e['property']=='upstreamOf' and labels[e['source']] in targets and _entity_type(data,e['target'])=='MonitoringStation'} - targets)
    if downstream and 'upstreamOf' in state['query_plan'].get('active_relations',[]):
        suggestions.append({'id':'expand-downstream','view':'time','label':'加入下游断面 '+ '、'.join(downstream),'reason':'本体 upstreamOf 关系中存在尚未纳入的下游断面；加入后比较两地时序。','operation':'add_stations','stations':downstream})
    for view,label,reason in [('time','检查传播时间是否对应','将排放开始时刻与每段水文时长相加，与实际采样点比较。'),('metric','比较多指标变化','对同一组观测比较 NH3-N、TN 和 DO，不混合单位。'),('relation','核查证据来源','查看当前关联使用了哪些原始记录，以及它们的具体内容。')]:
        if view not in state.get('views',{}):
            suggestions.append({'id':'view-'+view,'view':view,'label':label,'reason':reason,'operation':'switch_view'})
    return suggestions[:4]
''')

replace('confirm_ontology', '''
def confirm_ontology(session_id: str, changes: dict) -> dict:
    return apply_action(session_id, 'configure', changes)
''')
replace('update_sources', '''
def update_sources(session_id: str, selected_documents: list[str]) -> dict:
    return apply_action(session_id, 'configure', {'selected_documents':selected_documents})
''')

s += '''

def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def _scope_claims(claims, filters, plan, data):
    relations, _, _ = _catalog_predicates(data)
    stations = set(filters.get('stations', []))
    output = []
    for c in claims:
        if c['validation']['status'] != 'validated':
            continue
        if c['predicate'] in relations and c['predicate'] not in plan['active_relations']:
            continue
        stamp = _extract_time(c['subject'])
        if stamp:
            station = c['subject'].split(':',1)[0]
            if stations and station not in stations:
                continue
            if filters.get('time_start') and stamp < filters['time_start']:
                continue
            if filters.get('time_end') and stamp > filters['time_end']:
                continue
        output.append(c)
    return output


def _join_evidence(claims, data, plan):
    ids = {c['triple_id'] for c in claims}
    graph = {**data, 'relations':[e for e in data['relations'] if e.get('triple_id') in ids]}
    paths = _graph_paths(graph, set(plan['start_terms']), set(plan['end_terms']), allowed_relations=set(plan['active_relations']))
    pairs = {(p['nodes'][0],p['nodes'][-1]) for p in paths}
    observations = []
    for c in claims:
        stamp = _extract_time(c['subject'])
        if stamp and c['predicate'] in {'observedNH3N','observedTN','observedDO','followupNH3N','followupDO'}:
            number = re.match(r'^([0-9]+(?:\\.[0-9]+)?)', str(c['object']))
            if number:
                observations.append({'station':c['subject'].split(':',1)[0],'time':stamp,'metric':c['predicate'],'value':float(number[1]),'unit':'mg/L','document_id':c['document_id'],'triple_id':c['triple_id'],'evidence':c['evidence']})
    observations.sort(key=lambda x:(x['time'],x['station'],x['metric'],x['document_id']))
    return {'paths':paths,'observations':observations,'temporal_links':_temporal_alignment(claims,plan['end_terms'],pairs) if 'time-window' in plan['active_constraints'] else [], 'claim_ids':sorted(ids)}


def _diagnose(state, data, valid, joined):
    gaps = []
    plan = state['query_plan']
    all_claims = _scope_claims(_claims(data,{d['id'] for d in data['documents']},plan),state.get('filters',{}),plan,data)
    all_joined = _join_evidence(all_claims,data,plan)
    if not joined['paths']:
        missing = sorted({e['document_id'] for p in all_joined['paths'] for e in p['edges']} - set(state['selected_documents']))
        gaps.append({'id':'missing-route','label':'当前无法连接候选源项与目标断面','reason':'当前选定来源与已启用关系没有组成完整有向路径。' + ('可补充河网连接记录。' if missing else '请检查关系开关与目标实体。'), 'documents':missing,'action_label':'补充路径来源 '+ '、'.join(missing)})
    if joined['paths'] and not joined['temporal_links'] and 'time-window' in plan['active_constraints']:
        missing = sorted({c['document_id'] for c in all_claims if c['predicate'] in {'travelTimeTo','dischargeStartedAt'}} - set(state['selected_documents']))
        gaps.append({'id':'missing-time','label':'路径存在，传播时间证据未连齐','reason':'还需要排放开始时间与逐段传播时长。','documents':missing,'action_label':'补充时间依据 '+ '、'.join(missing)})
    if not joined['observations']:
        gaps.append({'id':'missing-observation','label':'当前时间与断面范围没有指标观测','reason':'扩大时间范围或纳入包含这些断面观测的来源。','documents':[]})
    return {'path_count':len(joined['paths']),'observation_count':len(joined['observations']),'aligned_windows':len(joined['temporal_links']),'gaps':gaps,
        'scope_note':'图路径、传播窗口与实测值是关联证据；当前分析没有自动证明污染因果。'}


def apply_action(session_id: str, action: str, payload: dict) -> dict:
    state = get_session(session_id)
    if not state:
        raise KeyError(session_id)
    data, _ = _load()
    checkpoints = state.setdefault('checkpoints',[])
    if action == 'undo':
        if not checkpoints:
            raise ValueError('没有可回退的条件修改')
        snapshot = checkpoints.pop()
        for key,value in snapshot.items():
            state[key] = value
    else:
        plan = deepcopy(state['query_plan'])
        filters = deepcopy(state.get('filters',{}))
        selected = list(state['selected_documents'])
        if action == 'add_sources':
            payload = {'selected_documents':list(dict.fromkeys(selected+payload.get('documents',[])))}
        elif action == 'add_stations':
            payload = {'stations':list(dict.fromkeys(filters.get('stations',[])+payload.get('stations',[])))}
        elif action != 'configure':
            raise ValueError('不支持的调查操作')
        if 'selected_documents' in payload:
            available = {d['id'] for d in data['documents']}
            selected = sorted(set(payload['selected_documents']) & available)
            if not selected:
                raise ValueError('至少保留一份文档')
        if 'active_relations' in payload:
            known,_,_ = _catalog_predicates(data)
            plan['active_relations'] = sorted(set(payload['active_relations']) & known)
        if 'active_constraints' in payload:
            plan['active_constraints'] = sorted(set(payload['active_constraints']) & {'time-window'})
        if 'stations' in payload:
            known = {e['label'] for e in data['entities'] if _entity_type(data,e['id'])=='MonitoringStation'}
            filters['stations'] = sorted(set(payload['stations']) & known)
            if not filters['stations']:
                raise ValueError('至少保留一个目标断面')
            plan['end_terms'] = filters['stations']
        for key in ['time_start','time_end']:
            if key in payload:
                value = payload[key]
                if value:
                    datetime.fromisoformat(value)
                filters[key] = value
        if filters.get('time_start') and filters.get('time_end') and filters['time_start']>filters['time_end']:
            raise ValueError('起始时间不能晚于结束时间')
        snapshot = {k:deepcopy(state.get(k)) for k in ['query_plan','filters','selected_documents']}
        checkpoints.append(snapshot)
        del checkpoints[:-30]
        state.update(query_plan=plan,filters=filters,selected_documents=selected)
        state['ontology_confirmation'] = {'confirmed_at':datetime.now().isoformat(timespec='seconds')}
    state['claims'] = _claims(data,set(state['selected_documents']),state['query_plan'])
    state['views'] = {}
    state['active_view'] = None
    state['shared_results'] = {}
    state.pop('diagnosis',None)
    for node in state['shared_dag']:
        node['status']='pending'
    state['history'].append({'operation':action,'changes':payload,'timestamp':datetime.now().isoformat(timespec='seconds')})
    state['advisor'] = _advisor(state)
    _save(state)
    return state
'''

# Remove corpus-specific expansions from the lexical component.
s = s.replace('"排口": ["排口", "E-17"]', '"排口": ["排口"]')
s = s.replace('"evidence": x.get("evidence", "")', '"evidence": x.get("evidence_text", x.get("evidence", "")), "triple_id": x.get("triple_id")')
p.write_text(s,encoding='utf-8')
