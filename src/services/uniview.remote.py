"""Uni*View progressive, ontology-guided multi-view analysis state.

The service deliberately keeps the execution model small and inspectable.  It
uses the curated graph as a document/structured-record adapter, builds a
shared execution DAG, and computes view-specific projections over the same
validated evidence.  LLMs are not used for deterministic relationship checks.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = ROOT / "data" / "demo10_graph.json"
SCHEMA_PATH = ROOT / "data" / "demo10_retrieval_schema.json"
RUN_DIR = ROOT / "data" / "uniview_sessions"

_sessions: dict[str, dict] = {}


def _load() -> tuple[dict, dict]:
    return (
        json.loads(DATA_PATH.read_text(encoding="utf-8")),
        json.loads(SCHEMA_PATH.read_text(encoding="utf-8")),
    )


def _norm(value: object) -> str:
    return re.sub(r"\s+", "", str(value or "")).lower()


def _terms(value: object) -> set[str]:
    text = str(value or "").lower()
    words = set(re.findall(r"[a-z0-9][a-z0-9_:.\-/]*|[\u3400-\u9fff]", text))
    words.update(text[i : i + 2] for i in range(max(0, len(text) - 1)) if not text[i : i + 2].isspace())
    return {x for x in words if x.strip()}


def _document_text(doc: dict) -> str:
    return "\n".join(chunk.get("text", "") for chunk in doc.get("chunks", []))


def _catalog(data: dict) -> dict:
    return data.get("ontology_catalog", {})


def _catalog_predicates(data: dict) -> tuple[set[str], set[str], set[str]]:
    catalog = _catalog(data)
    relations = {x["id"] for x in catalog.get("relations", [])}
    attributes = {x["id"] for x in catalog.get("attributes", [])}
    candidates = {x["id"] for x in catalog.get("candidate_relations", [])}
    return relations, attributes, candidates


def _entity_type(data: dict, identifier: str) -> str:
    for entity in data.get("entities", []):
        if entity.get("id") == identifier or entity.get("label") == identifier:
            props = entity.get("properties") or []
            for prop in props:
                if isinstance(prop, dict) and prop.get("class"):
                    return prop["class"]
            label = entity.get("label", identifier)
            if re.match(r"S-[A-Z0-9]+(?::|$)", label):
                return "Observation" if ":" in label else "MonitoringStation"
            if re.match(r"E-[A-Z0-9]+$", label):
                return "DischargeOutlet"
            if re.match(r"O-[A-Z0-9]+$", label):
                return "PumpStation"
            if re.match(r"A-[A-Z0-9]+$", label):
                return "AgriculturalDrain"
            if re.match(r"R-[A-Z0-9]+$", label):
                return "RiverReach"
            kind = entity.get("kind", "Entity")
            return "ValueEntity" if kind == "Value" else "EnvironmentalEntity"
    return "EnvironmentalEntity"


def _claim_validation(record: dict, data: dict, selected: set[str]) -> dict:
    relations, attributes, candidates = _catalog_predicates(data)
    predicate = record.get("predicate", "")
    doc_id = record.get("source_document", "").split("_", 1)[0]
    if doc_id not in selected:
        return {"status": "out_of_scope", "reason": "来源未进入当前候选集合"}
    if predicate in candidates:
        return {"status": "candidate", "reason": "候选关系尚未通过本体签名确认"}
    if predicate not in relations and predicate not in attributes:
        return {"status": "unmapped", "reason": "谓词未映射到当前任务本体"}
    if record.get("evidence") and not record.get("evidence_locator"):
        return {"status": "grounded", "reason": "有文本证据，但缺少精确定位信息"}
    if not record.get("evidence"):
        return {"status": "rejected", "reason": "缺少来源证据片段"}
    if predicate in relations:
        signature = next((x for x in _catalog(data).get("relations", []) if x["id"] == predicate), {})
        subject_type = _entity_type(data, record.get("subject", ""))
        object_type = _entity_type(data, record.get("object", ""))
        classes = {x["id"]: x.get("parent") for x in _catalog(data).get("atomic_classes", [])}
        def is_a(actual: str, expected: str) -> bool:
            current = actual
            while current:
                if current == expected:
                    return True
                current = classes.get(current)
            return expected == "EnvironmentalEntity" and actual in {"MonitoringStation", "Observation", "DischargeOutlet", "PumpStation", "AgriculturalDrain", "RiverReach", "RiverRoute", "SpatialEntity", "SourceEntity", "EnvironmentalEntity"}
        domains = signature.get("domain", [])
        ranges = signature.get("range", [])
        if object_type != "ValueEntity" and domains and ranges and not (any(is_a(subject_type, x) for x in domains) and any(is_a(object_type, x) for x in ranges)):
            return {"status": "rejected", "reason": f"Domain/Range 不匹配：{subject_type} -{predicate}-> {object_type}，本体要求 {domains} -> {ranges}"}
    return {"status": "validated", "reason": "通过本体登记、证据锚定和当前来源范围检查"}


def _extract_time(value: str) -> str | None:
    match = re.search(r"(20\d{2}-\d{2}-\d{2}T\d{2}:\d{2})", value or "")
    return match.group(1) if match else None


def _minutes(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"T(\d{2}):(\d{2})", value)
    return int(match.group(1)) * 60 + int(match.group(2)) if match else None


def _graph_paths(data: dict, start_terms: set[str], end_terms: set[str], max_hops: int = 4, allowed_relations: set[str] | None = None, allowed_documents: set[str] | None = None) -> list[dict]:
    relations, _, candidates = _catalog_predicates(data)
    labels = {e["id"]: e.get("label", e["id"]) for e in data.get("entities", [])}
    adjacency: dict[str, list[dict]] = defaultdict(list)
    for edge in data.get("relations", []):
        source_document = edge.get("source_title", "").split("_", 1)[0]
        if edge.get("property") not in relations or edge.get("property") in candidates or (allowed_relations is not None and edge.get("property") not in allowed_relations) or (allowed_documents is not None and source_document not in allowed_documents):
            continue
        source, target = edge.get("source"), edge.get("target")
        adjacency[source].append(edge)
    starts = [entity_id for entity_id, label in labels.items() if any(_norm(term) in _norm(label) or _norm(term) in _norm(entity_id) for term in start_terms)]
    ends = {entity_id for entity_id, label in labels.items() if any(_norm(term) in _norm(label) or _norm(term) in _norm(entity_id) for term in end_terms)}
    paths = []
    for start in starts:
        queue = deque([(start, [], {start})])
        while queue:
            node, path, seen = queue.popleft()
            if path and node in ends:
                paths.append({"nodes": [labels.get(start, start)] + [labels.get(x["target"], x["target"]) for x in path], "edges": [{"source_id": x.get("source"), "source": labels.get(x["source"], x["source"]), "predicate": x.get("property"), "label": x.get("label"), "target_id": x.get("target"), "target": labels.get(x["target"], x["target"]), "evidence": x.get("evidence_text", x.get("evidence", "")), "triple_id": x.get("triple_id"), "document_id": x.get("source_title", "").split("_", 1)[0]} for x in path], "hop_count": len(path), "status": "validated"})
            if len(path) >= max_hops:
                continue
            for edge in adjacency.get(node, []):
                target = edge.get("target")
                if target in seen:
                    continue
                queue.append((target, path + [edge], seen | {target}))
    unique = {}
    for path in paths:
        key = tuple((edge["source"], edge["predicate"], edge["target"]) for edge in path["edges"])
        unique[key] = path
    return sorted(unique.values(), key=lambda x: (x["hop_count"], [edge["predicate"] for edge in x["edges"]]))[:20]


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
    date = re.search(r'(20\d{2})\s*(?:年|-)\s*(\d{1,2})\s*(?:月|-)\s*(\d{1,2})', question)
    date_value = f'{int(date[1]):04d}-{int(date[2]):02d}-{int(date[3]):02d}' if date else ''
    relations = [x['id'] for x in _catalog(data).get('relations', [])]
    return {'intent': '关联调查' if any(x in text for x in ['有关','上游','下游','排放']) else '对比探索',
        'target_entities': targets, 'start_terms': sources, 'end_terms': stations,
        'date': date_value, 'concepts': concepts, 'relations': relations, 'attributes': attributes,
        'constraints': [{'id':'time-window','label':'计算传播到达窗口','source':'排放开始时间 + 逐段水文时长'}],
        'candidate_paths': [{'label':'候选源项 → 有向河网 → 所选断面','relations': ['dischargesTo','connectedTo','upstreamOf']}],
        'required_evidence': []}


def _rank_documents(question: str, data: dict, plan: dict) -> list[dict]:
    aliases = {"氨氮": ["NH3-N", "氨氮"], "总氮": ["TN", "总氮"], "溶解氧": ["DO", "溶解氧"], "海河新港": ["S-BEC", "S-BEC"], "排口": ["排口"], "传播": ["传播", "河段"]}
    expanded = set(_terms(question))
    for key, values in aliases.items():
        if key in _norm(question):
            for value in values:
                expanded.update(_terms(value))
    expanded.update(_terms(" ".join(x["id"] for x in plan["concepts"])))
    # Reserve retrieval capacity for documents that make the ontology path
    # executable. A lexical rank can otherwise hide the river-network record
    # behind keyword-similar distractors and leave the graph with no route.
    relation_ids = {item["id"] for item in _catalog(data).get("relations", [])}
    path_docs = set()
    for path in _graph_paths(data, set(plan.get("start_terms", [])), set(plan.get("end_terms", [])), allowed_relations=relation_ids):
        path_docs.update(edge.get("document_id") for edge in path.get("edges", []) if edge.get("document_id"))
    temporal_docs = {
        edge.get("source_title", "").split("_", 1)[0]
        for edge in data.get("relations", [])
        if edge.get("property") == "travelTimeTo"
        and (any(_norm(term) in _norm(edge.get("source", "")) for term in plan.get("start_terms", []))
             or any(_norm(term) in _norm(edge.get("target", "")) for term in plan.get("end_terms", [])))
    }
    path_docs.update(temporal_docs)
    rows = []
    for doc in data["documents"]:
        terms = _terms(_document_text(doc))
        overlap = len(expanded & terms)
        exact = sum(1 for concept in plan["concepts"] if _norm(concept["label"]) in _norm(_document_text(doc)))
        structural_bonus = 15.0 if doc["id"] in path_docs else 0.0
        score = overlap + exact * 1.7 + structural_bonus
        rows.append({"document_id": doc["id"], "title": doc["title"], "score": round(score, 4), "distractor": bool(doc.get("distractor")), "structural_match": doc["id"] in path_docs, "matched_terms": sorted(expanded & terms)[:12]})
    return sorted(rows, key=lambda x: (-x["score"], int(re.sub(r"\D", "", x["document_id"]) or 0)))


def _shared_dag() -> list[dict]:
    return [
        {"id": "scan", "label": "Shared Scan", "detail": "读取当前材料与结构化 Claim 记录", "layer": "shared", "depends_on": [], "status": "pending"},
        {"id": "semantic-map", "label": "Semantic Mapping", "detail": "本体概念、词表和属性映射", "layer": "shared", "depends_on": ["scan"], "status": "pending"},
        {"id": "valid-filter", "label": "Valid Filtering", "detail": "证据定位、已注册关系/属性签名与场景约束", "layer": "shared", "depends_on": ["semantic-map"], "status": "pending"},
        {"id": "join", "label": "Valid Joins", "detail": "按实体、时间和本体关系关联跨来源记录", "layer": "shared", "depends_on": ["valid-filter"], "status": "pending"},
        {"id": "time", "label": "Time Operator", "detail": "时间排序、窗口和趋势聚合", "layer": "view", "depends_on": ["join"], "status": "pending"},
        {"id": "spatial", "label": "Spatial Operator", "detail": "河网方向与空间路径", "layer": "view", "depends_on": ["join"], "status": "pending"},
        {"id": "metric", "label": "Metric Operator", "detail": "指标对齐、比较和异常摘要", "layer": "view", "depends_on": ["join"], "status": "pending"},
        {"id": "relation", "label": "Relation Operator", "detail": "业务对象关系和来源链", "layer": "view", "depends_on": ["join"], "status": "pending"},
    ]


def _claims(data: dict, selected: set[str], plan: dict) -> list[dict]:
    rows = []
    for record in data.get("triple_records", []):
        doc = record.get("source_document", "").split("_", 1)[0]
        if doc not in selected:
            continue
        validation = _claim_validation(record, data, selected)
        rows.append({"triple_id": record["triple_id"], "document_id": doc, "subject": record["subject"], "predicate": record["predicate"], "object": record["object"], "evidence": record.get("evidence", ""), "evidence_locator": record.get("evidence_locator", ""), "ontology_match": validation["status"] == "validated", "validation": validation, "confidence": record.get("confidence", 0), "subject_type": _entity_type(data, record["subject"]), "object_type": _entity_type(data, record["object"])})
    return sorted(rows, key=lambda x: (x["validation"]["status"] != "validated", x["document_id"], x["triple_id"]))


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


def _temporal_alignment(claims: list[dict], end_terms: list[str] | None = None, allowed_pairs: set | None = None) -> list[dict]:
    travel = defaultdict(list)
    for c in claims:
        if c['predicate'] != 'travelTimeTo':
            continue
        match = re.match(r'([^|]+)\|(\d+)\s*[-~至]\s*(\d+)\s*(min|分钟|小时)', str(c['object']))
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


def _metric_comparison(rows: list[dict]) -> list[dict]:
    groups = defaultdict(dict)
    for row in rows:
        subject = row["subject"]
        groups[subject][row["predicate"]] = row["object"]
    return [{"entity": entity, "metrics": metrics} for entity, metrics in groups.items() if len(metrics) > 1][:30]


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


def bootstrap() -> dict:
    data, schema = _load()
    catalog = data.get("ontology_catalog", {})
    return {
        "product": "Uni*View",
        "subtitle": "Ontology-Guided Progressive Multi-View Query Processing",
        "ontology": catalog,
        "schema_version": schema.get("version"),
        "vocabulary": [
            {"canonical": "NH3-N", "aliases": ["氨氮", "氨态氮"], "mapped_attribute": "observedNH3N"},
            {"canonical": "TN", "aliases": ["总氮"], "mapped_attribute": "observedTN"},
            {"canonical": "DO", "aliases": ["溶解氧"], "mapped_attribute": "observedDO"},
            {"canonical": "S-BEC", "aliases": ["海河新港断面", "北侧支流下游"], "mapped_class": "MonitoringStation"},
            {"canonical": "E-17", "aliases": ["精细化工车间末端调节池排口"], "mapped_class": "DischargeOutlet"},
        ],
        "sources": [{"id": d["id"], "title": d["title"], "type": d.get("type"), "distractor": bool(d.get("distractor"))} for d in data["documents"]],
        "perspectives": [
            {"id": "time", "label": "时间", "icon": "◷", "description": "趋势、峰值、窗口和传播时序"},
            {"id": "spatial", "label": "空间", "icon": "⌖", "description": "河网方向、上游和下游路径"},
            {"id": "metric", "label": "指标", "icon": "∿", "description": "多指标比较和指纹特征"},
            {"id": "relation", "label": "关系", "icon": "⋈", "description": "跨文档关系及证据溯源"},
        ],
        "capabilities": ["task_ontology", "ontology_guided_retrieval", "progressive_state", "shared_dag", "active_advisor"],
    }


def create_session(question: str) -> dict:
    data, schema = _load()
    plan = _ontology_plan(question, data, schema)
    catalog_relations = {item["id"] for item in _catalog(data).get("relations", [])}
    plan["active_relations"] = sorted(catalog_relations)
    plan["active_constraints"] = [item["id"] for item in plan["constraints"]]
    ranking = _rank_documents(question, data, plan)
    selected = {x["document_id"] for x in ranking[:5]}
    state = {
        "session_id": uuid.uuid4().hex,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "question": question,
        "ontology_version": data.get("ontology_catalog", {}).get("version", schema.get("version")),
        "ontology_catalog": data.get("ontology_catalog", {}),
        "vocabulary": bootstrap()["vocabulary"],
        "query_plan": plan,
        "ranking": ranking,
        "selected_documents": sorted(selected, key=lambda x: int(re.sub(r"\D", "", x) or 0)),
        "claims": _claims(data, selected, plan),
        "shared_dag": _shared_dag(),
        "views": {},
        "active_view": None,
        "history": [],
        "advisor": [],
        "status": "planned",
        "filters": {"stations": plan.get("end_terms", []), "time_start": plan.get("date", "") + "T00:00" if plan.get("date") else "", "time_end": plan.get("date", "") + "T23:59" if plan.get("date") else "", "metric": "observedNH3N"},
        "checkpoints": [],
    }
    state["advisor"] = _advisor(state)
    _sessions[state["session_id"]] = state
    _save(state)
    return state


def get_session(session_id: str) -> dict | None:
    if session_id in _sessions:
        return _sessions[session_id]
    path = RUN_DIR / f"{session_id}.json"
    if path.is_file():
        state = json.loads(path.read_text(encoding="utf-8"))
        _sessions[session_id] = state
        return state
    return None


def _save(state: dict) -> None:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    (RUN_DIR / f"{state['session_id']}.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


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
    if state.get('diagnosis_signature') != signatures['join'] or 'diagnosis' not in state:
        state['diagnosis'] = _diagnose(state, data, valid, joined)
        state['diagnosis_signature'] = signatures['join']
    state['advisor'] = _advisor(state)
    _save(state)
    return {'state':state,'result':result}


def _output_summary(value: dict) -> str:
    if "count" in value:
        return f"{value['count']} 项"
    return ", ".join(f"{key}: {len(items) if isinstance(items, list) else '就绪'}" for key, items in value.items())


def confirm_ontology(session_id: str, changes: dict) -> dict:
    return apply_action(session_id, 'configure', changes)


def update_sources(session_id: str, selected_documents: list[str]) -> dict:
    return apply_action(session_id, 'configure', {'selected_documents':selected_documents})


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
            number = re.match(r'^([0-9]+(?:\.[0-9]+)?)', str(c['object']))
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
