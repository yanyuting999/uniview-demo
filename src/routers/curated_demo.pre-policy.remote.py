from __future__ import annotations

import json
import hashlib
import math
import re
import time
from collections import Counter, defaultdict, deque
from pathlib import Path
from functools import lru_cache

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from src.common.llm import embed, generate, model_name
from src.core.config import settings
from src.services import eco_reasoner
from src.services import fair_benchmark
from src.services import uniview
from src.core.database import SessionLocal
from src.db_tables import FileRecord, TripleAssertion

router = APIRouter(prefix="/demo", tags=["graph-from-text-demo"])
DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "demo10_graph.json"
# The benchmark compares retrieval strategies under one fixed answer budget.
BENCHMARK_DOC_BUDGET = 5
BENCHMARK_TRIPLE_BUDGET = 18
BENCHMARK_MAX_TOKENS = 500
BENCHMARK_TEMPERATURE = 0.1


class DemoQuery(BaseModel):
    question: str = Field(min_length=8, max_length=1200)


class BenchmarkQuery(BaseModel):
    question_ids: list[str] = Field(default_factory=list, max_length=20)


class BenchmarkMethodQuery(BaseModel):
    question_id: str = Field(min_length=2, max_length=20)
    method_id: str = Field(min_length=2, max_length=40)


class InterventionStart(BaseModel):
    question: str = Field(min_length=8, max_length=1200)


class InterventionApply(BaseModel):
    session_id: str = Field(min_length=8, max_length=80)
    action: str = Field(pattern="^(rewrite_query|targeted_search|continue)$")
    query: str | None = Field(default=None, max_length=1200)


class UniViewSessionRequest(BaseModel):
    question: str = Field(min_length=4, max_length=1200)


class UniViewExecuteRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=80)
    view: str = Field(pattern="^(time|spatial|metric|relation)$")
    operation: str = Field(default="inspect", min_length=2, max_length=80)


class UniViewOntologyRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=80)
    changes: dict = Field(default_factory=dict)


class UniViewSourcesRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=80)
    selected_documents: list[str] = Field(min_length=1, max_length=15)


class UniViewActionRequest(BaseModel):
    session_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    action: str = Field(pattern="^(configure|add_sources|add_stations|undo)$")
    payload: dict = Field(default_factory=dict)


_intervention_sessions: dict[str, dict] = {}
INTERVENTION_DIR = Path(__file__).resolve().parents[2] / "data" / "intervention_runs"


def _save_intervention(session: dict) -> None:
    INTERVENTION_DIR.mkdir(parents=True, exist_ok=True)
    (INTERVENTION_DIR / f"{session['session_id']}.json").write_text(json.dumps(session, ensure_ascii=False, indent=2), encoding="utf-8")


def _load() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _display_index():
    return eco_reasoner.EcologyIndex(_load(),json.loads(eco_reasoner.SCHEMA.read_text(encoding='utf-8')))


@router.get("/graph/full")
def full_published_graph():
    """Return the isolated 10-document graph, including literal/time value nodes."""
    data = _load()
    index=_display_index()
    types={}
    for c in index.claims+index.rejected:
        types[c['subject']]=c['subject_type'];types[c['object']]=c['object_class']
    nodes=[dict(n,class_uris=[types.get(n['label'],'EnvironmentalEntity')]) for n in data['entities']]
    links = [{
        "id": edge["id"],
        "source": edge["source"],
        "target": edge["target"],
        "label": index.schema['relations'].get(edge['property'],{}).get('label',edge['label']),
        "property": edge["property"],
        "confidence": edge["confidence"],
        "source_title": edge.get('source_title',''),
        "chunk_index": edge.get('chunk_index',1),
    } for edge in data["relations"]]
    return {
        "nodes": nodes,
        "links": links,
        "summary": {
            "entity_count": len(data["entities"]),
            "relation_count": len(links),
            "literal_fact_count": sum(1 for node in data["entities"] if node["kind"] == "Value"),
            "source_triples": len(data["triple_records"]),
            "scope": "10-document ecology demo corpus",
        },
    }


@router.get("/graph/fact/{triple_id}")
def full_graph_fact_detail(triple_id: int):
    index = _display_index()
    record = next((item for item in index.claims + index.rejected if int(item["triple_id"][1:]) == triple_id), None)
    if record is None:
        raise HTTPException(status_code=404, detail="事实记录不存在")
    return {
        "id": triple_id,
        "subject": record["subject"],
        "predicate": record["predicate"],
        "object": record["object"],
        "confidence": record["confidence"],
        "source_title": record["source_document"],
        "document_id": record["source_document"].split("_", 1)[0],
        "chunk_index": 1,
        "evidence": record["evidence"],
    }


def _tokens(text: str) -> set[str]:
    text = text.lower()
    words = set(text.replace("，", " ").replace("。", " ").replace("？", " ").replace("：", " ").split())
    chars = {text[i:i + 2] for i in range(max(0, len(text) - 1)) if not text[i:i + 2].isspace()}
    return words | chars


def _build_graph(data: dict) -> tuple[list[dict], list[dict], list[dict]]:
    nodes = [{"id": e["id"], "label": e["label"], "kind": e["kind"], "description": e.get("description", ""), "source": e.get("source")} for e in data["entities"]]
    edges = [{"id": r["id"], "source": r["source"], "target": r["target"], "label": r["label"], "property": r["property"], "evidence": r["evidence"], "confidence": r["confidence"], "stage": r.get("stage", 0)} for r in data["relations"]]
    extraction = []
    for doc in data["documents"]:
        for chunk in doc["chunks"]:
            extraction.append({"chunk_id": chunk["id"], "document_id": doc["id"], "text": chunk["text"], "entities": chunk.get("entities", []), "relations": chunk.get("relations", []), "status": "accepted"})
    return nodes, edges, extraction


@router.post("/pipeline")
def run_demo(body: DemoQuery):
    try:
        return {"run_id": eco_reasoner.start(body.question.strip())}
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/pipeline")
def pipeline_status(run_id: str):
    try:
        return eco_reasoner.status(run_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="查询运行不存在")


@router.get("/overview")
def demo_overview():
    data = _load()
    nodes, edges, extraction = _build_graph(data)
    return {"retrieval_schema": json.loads(eco_reasoner.SCHEMA.read_text(encoding="utf-8")), "title": data["title"], "scope": data["scope"], "documents": data["documents"], "nodes": nodes, "edges": edges, "ontology": data["ontology"], "ontology_catalog": data.get("ontology_catalog", {}), "extraction": extraction, "metrics": {"documents": len(data["documents"]), "distractor_documents": sum(1 for d in data["documents"] if d.get("distractor")), "chunks": len(extraction), "entities": len(nodes), "relations": len(edges)}}


@router.get("/ontology/catalog")
def ontology_catalog():
    """Expose the demo ontology layers used by query validation and propagation."""
    return _load().get("ontology_catalog", {})


@router.get("/uniview/bootstrap")
def uniview_bootstrap():
    """Return the task-ontology and multi-view capabilities for the Uni*View workspace."""
    return uniview.bootstrap()


@router.post("/uniview/session")
def uniview_create_session(body: UniViewSessionRequest):
    return uniview.create_session(body.question.strip())


@router.get("/uniview/session/{session_id}")
def uniview_get_session(session_id: str):
    state = uniview.get_session(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Uni*View 分析会话不存在")
    return state


@router.get("/uniview/session/{session_id}/conclusion")
def uniview_get_conclusion(session_id: str):
    try:
        return uniview.summarize_conclusion(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Uni*View 分析会话不存在") from exc


@router.get("/uniview/session/{session_id}/answer")
def uniview_answer_question(session_id: str):
    try:
        return uniview.answer_question(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Uni*View 分析会话不存在") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/uniview/execute")
def uniview_execute(body: UniViewExecuteRequest):
    try:
        return uniview.execute(body.session_id, body.view, body.operation)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Uni*View 分析会话不存在") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/uniview/ontology/confirm")
def uniview_confirm_ontology(body: UniViewOntologyRequest):
    try:
        return uniview.confirm_ontology(body.session_id, body.changes)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Uni*View 分析会话不存在") from exc


@router.post("/uniview/sources")
def uniview_update_sources(body: UniViewSourcesRequest):
    try:
        return uniview.update_sources(body.session_id, body.selected_documents)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Uni*View 分析会话不存在") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/uniview/action")
def uniview_action(body: UniViewActionRequest):
    try:
        return uniview.apply_action(body.session_id, body.action, body.payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="调查状态不存在") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/intervention/start")
def intervention_start(body: InterventionStart):
    """Run the native branch until its first evidence stop point."""
    try:
        native = eco_reasoner.run(body.question.strip(), allow_intervention=False)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"原生轨迹执行失败：{type(exc).__name__}") from exc
    session_id = native["run_id"]
    _intervention_sessions[session_id] = {"session_id": session_id, "question": body.question.strip(), "native": native, "intervention": None, "state": "paused"}
    _save_intervention(_intervention_sessions[session_id])
    return {"session_id": session_id, "state": "paused", "native": native, "diagnosis": {"stop_reason": native.get("stop_reason", ""), "rounds": len(native.get("rounds", [])), "missing": [x for x in native.get("rounds", [{}])[-1].get("observation", {}).get("coverage", []) if not x.get("supported")]}}


@router.get("/intervention/{session_id}")
def intervention_status(session_id: str):
    session = _intervention_sessions.get(session_id)
    if not session:
        path = INTERVENTION_DIR / f"{session_id}.json"
        if path.is_file():
            session = json.loads(path.read_text(encoding="utf-8"))
            _intervention_sessions[session_id] = session
    if not session:
        raise HTTPException(status_code=404, detail="干预会话不存在")
    return session


@router.post("/intervention/apply")
def intervention_apply(body: InterventionApply):
    """Apply a user-selected remedial branch and persist the before/after pair."""
    session = _intervention_sessions.get(body.session_id)
    if not session:
        path = INTERVENTION_DIR / f"{body.session_id}.json"
        if path.is_file():
            session = json.loads(path.read_text(encoding="utf-8"))
            _intervention_sessions[body.session_id] = session
    if not session:
        raise HTTPException(status_code=404, detail="干预会话不存在")
    question = (body.query or session["question"]).strip()
    try:
        extra = [body.query] if body.action == "targeted_search" and body.query else None
        repaired = eco_reasoner.run(session["question"] if body.action == "targeted_search" else question, allow_intervention=True, supplemental_queries=extra)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"补救执行失败：{type(exc).__name__}") from exc
    native = session["native"]
    native_docs = {x.get("document_id") for x in native.get("ranking", {}).get("document_scores", [])}
    repaired_docs = {x.get("document_id") for x in repaired.get("ranking", {}).get("document_scores", [])}
    session.update({"intervention": repaired, "action": body.action, "query": question, "state": "compared"})
    _save_intervention(session)
    return {"session_id": body.session_id, "action": body.action, "native": native, "intervention": repaired, "delta": {"documents_added": sorted(repaired_docs - native_docs), "documents_removed": sorted(native_docs - repaired_docs), "native_rounds": len(native.get("rounds", [])), "intervention_rounds": len(repaired.get("rounds", [])), "native_stop": native.get("stop_reason"), "intervention_stop": repaired.get("stop_reason")}}


@router.get("/benchmark")
def demo_benchmark():
    return {"questions": [fair_benchmark.public_question(q) for q in fair_benchmark.questions()],
            "methods": fair_benchmark.methods(), "protocol": fair_benchmark.protocol()}


def _benchmark_questions() -> list[dict]:
    """Gold questions are bound to facts in D1-D10, not to precomputed UI answers."""
    return [
        {
            "id": "Q1",
            "question": "S-BEC 在 06:00 出现氨氮异常。跨越监测、排口登记和河网关系，最应优先核查哪个排口？请给出从排口到 S-BEC 的传播链。",
            "gold_answer": "优先核查 E-17。证据链为 E-17 排口 -> R-BEC 河段 -> S-BEC 断面；D1 的 S-BEC 06:00 氨氮为 2.86 mg/L，D2 记录 E-17 在 05:20 开始排放且 NH3-N 为 18.4 mg/L，D5 登记了排口、河段和断面关系。",
            "required_terms": ["E-17", "R-BEC", "S-BEC", "2.86", "18.4"],
            "gold_docs": ["D1", "D2", "D5"],
        },
        {
            "id": "Q2",
            "question": "E-17 在 05:20 开始排放。根据水文传播时间，污染羽流到达 S-HHXG 的理论时间窗是什么？D1 的哪一个观测支持这个判断？",
            "gold_answer": "E-17 到 S-BEC 需要 35 至 45 分钟，再到 S-HHXG 需要 3 小时 40 分钟至 4 小时 10 分钟，因此从 05:20 起算理论到达时间窗为 09:35 至 10:15；D1 记录 S-HHXG 在 10:00 达到 NH3-N 最高值 3.08 mg/L，与该窗口相符。",
            "required_terms": ["09:35", "10:15", "10:00", "3.08"],
            "gold_docs": ["D1", "D2", "D5", "D6"],
        },
        {
            "id": "Q3",
            "question": "仅凭现场位置还不能确定来源。比较 D7 的 NH3-N/TN 比值、电导率和氯离子指纹，S-BEC 06:00 最匹配哪个候选源？为什么 O-09 和 A-03 优先级更低？",
            "gold_answer": "S-BEC 06:00 最匹配 E-17：S-BEC 的比值、电导率和氯离子分别为 0.61、2.0 mS/cm、176 mg/L，接近 E-17 的 0.62、2.1 mS/cm、180 mg/L；O-09 和 A-03 分别只有约 0.22/0.18、0.6/0.4 mS/cm，且氯离子低于 90/75 mg/L。",
            "required_terms": ["E-17", "0.61", "0.62", "176", "180", "O-09", "A-03"],
            "gold_docs": ["D1", "D3", "D4", "D7"],
        },
        {
            "id": "Q4",
            "question": "E-17 关闭后，如何用 D9 的判定条件判断 S-HHXG 是否恢复，并排除藻类暴发风险？请结合 D10 的复测结果给出确定结论。",
            "gold_answer": "可以判定恢复：D10 显示 S-HHXG 的 DO 从 12:00 的 3.8 mg/L 回升到 18:00 的 4.2 mg/L，且 18:00 后未再次低于 4.0 mg/L，满足 D9 的恢复条件；复测期间叶绿素 a 最高 12.4 μg/L，低于 30 μg/L 阈值，因此不满足藻类暴发风险条件。",
            "required_terms": ["3.8", "4.2", "4.0", "12.4", "30"],
            "gold_docs": ["D9", "D10"],
        },
    ]


def _benchmark_methods() -> list[dict]:
    return [
        {"id": "llm", "label": "仅 LLM（基线）", "short": "LLM", "description": "只给问题，不提供语料；只用于测量幻觉基线。"},
        {"id": "bm25", "label": "BM25 + LLM", "short": "BM25", "description": "标准词项 BM25，固定取 Top-5 文档。"},
        {"id": "dense", "label": "Dense + LLM", "short": "Dense", "description": "embedding 余弦检索，固定取 Top-5 文档；页面报告实际后端。"},
        {"id": "ogsp", "label": "OGSP+ 三元组", "short": "OGSP+", "description": "只提供 Top-18 结构化三元组，不提供原文。"},
        {"id": "triple_text", "label": "三元组 + 文本", "short": "T+Text", "description": "用 Top-18 三元组定位文档，再截取统一 Top-5 原文。"},
        {"id": "cot", "label": "分步证据组织（CoT 启发）", "short": "CoT", "description": "同一 Top-5 文档预算，按证据顺序组织提示；不是完整 CoT 实现。"},
        {"id": "selfrag", "label": "BM25 查询扩展（Self-RAG 启发）", "short": "Self-RAG", "description": "用首轮文档扩展查询后重排；不含模型自评判，最终仍限制 Top-5。"},
        {"id": "agentrag", "label": "AgentRAG（图 PPR 简化基线）", "short": "AgentRAG", "description": "按问题实体匹配初始化图 PPR，再聚合来源文档；固定取 Top-5。"},
    ]


def _doc_text(doc: dict) -> str:
    return "\n".join(chunk.get("text", "") for chunk in doc.get("chunks", []))


def _score_text(query: str, text: str) -> float:
    q, t = _tokens(query), _tokens(text)
    if not q or not t:
        return 0.0
    return len(q & t) / math.sqrt(max(1, len(t)))


def _rank_bm25(query: str, docs: list[dict], top_k: int = 5) -> list[dict]:
    def terms(text: str) -> list[str]:
        normalized = text.lower()
        ascii_terms = re.findall(r"[a-z0-9]+(?:[._-][a-z0-9]+)*", normalized)
        cjk_runs = re.findall(r"[\u3400-\u9fff]+", normalized)
        cjk_terms = [run[i:i + 2] for run in cjk_runs for i in range(len(run) - 1)]
        return ascii_terms + cjk_terms

    query_terms = set(terms(query))
    tokenized = [terms(_doc_text(doc)) for doc in docs]
    lengths = [len(tokens) for tokens in tokenized]
    average_length = sum(lengths) / max(1, len(lengths))
    document_frequency = Counter(token for tokens in tokenized for token in set(tokens))
    ranked = []
    for doc, tokens, length in zip(docs, tokenized, lengths):
        frequencies = Counter(tokens)
        score = 0.0
        for token in query_terms:
            frequency = frequencies[token]
            if not frequency:
                continue
            idf = math.log(1 + (len(docs) - document_frequency[token] + 0.5) / (document_frequency[token] + 0.5))
            denominator = frequency + 1.5 * (1 - 0.75 + 0.75 * length / max(1, average_length))
            score += idf * frequency * 2.5 / denominator
        ranked.append({"document_id": doc["id"], "score": round(score, 5)})
    return sorted(ranked, key=lambda x: (-x["score"], x["document_id"]))[:top_k]


def _dense_vector(text: str, size: int = 128) -> list[float]:
    vector = [0.0] * size
    for token in _tokens(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % size
        vector[index] += 1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def _cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right))


def _rank_dense(query: str, docs: list[dict], top_k: int = BENCHMARK_DOC_BUDGET) -> tuple[list[dict], str]:
    qv = embed(query)
    ranked = [{"document_id": doc["id"], "score": round(_cosine(qv, embed(_doc_text(doc))), 5)} for doc in docs]
    backend = f"{settings.embedding_provider}:{settings.embedding_model or settings.ollama_embedding_model}"
    return sorted(ranked, key=lambda x: (-x["score"], x["document_id"]))[:top_k], backend


def _rank_triples(query: str, records: list[dict], top_k: int = 18) -> list[dict]:
    ranked = []
    for record in records:
        searchable = " ".join(str(record.get(key, "")) for key in ("subject", "predicate", "object", "evidence"))
        ranked.append({"record": record, "score": _score_text(query, searchable)})
    return sorted(ranked, key=lambda x: (-x["score"], x["record"].get("triple_id", "")))[:top_k]


def _rank_graph_docs_for_benchmark(question: str, data: dict) -> list[dict]:
    nodes = data["entities"]
    edges = data["relations"]
    query_tokens = _tokens(question)
    raw = {}
    for node in nodes:
        overlap = len(query_tokens & _tokens(node.get("label", "")))
        raw[node["id"]] = float(overlap)
    # Seed only nodes matched by the current question; no hand-picked node IDs.
    seed_total = sum(raw.values())
    if not seed_total:
        return []
    ppr = {node_id: score / seed_total for node_id, score in raw.items()}
    teleport = ppr.copy()
    adjacency = defaultdict(list)
    for edge in edges:
        adjacency[edge["source"]].append((edge["target"], float(edge.get("confidence", 0.5))))
        adjacency[edge["target"]].append((edge["source"], float(edge.get("confidence", 0.5))))
    for _ in range(20):
        nxt = {node["id"]: 0.15 * teleport[node["id"]] for node in nodes}
        for node_id, score in ppr.items():
            neighbors = adjacency.get(node_id, [])
            total_weight = sum(weight for _, weight in neighbors)
            if total_weight:
                for target, weight in neighbors:
                    nxt[target] += 0.85 * score * weight / total_weight
        ppr = nxt
    doc_scores = defaultdict(float)
    for node in nodes:
        if node.get("source"):
            doc_scores[node["source"]] += ppr[node["id"]]
    return sorted(
        ({"document_id": doc_id, "score": round(score, 6)} for doc_id, score in doc_scores.items()),
        key=lambda item: (-item["score"], item["document_id"]),
    )[:BENCHMARK_DOC_BUDGET]


def _context_docs(data: dict, ids: list[str]) -> list[dict]:
    wanted = set(ids)
    return [doc for doc in data["documents"] if doc["id"] in wanted]


def _fallback_benchmark_answer(question_id: str) -> str:
    return next(item["gold_answer"] for item in _benchmark_questions() if item["id"] == question_id)


def _answer_with_llm(question: str, context: str, fallback: str, *, mode: str) -> tuple[str, str]:
    if not context:
        prompt = (
            "你是生态环境多跳问答评测模型。当前没有外部证据，只能说明无法从语料确定；不要凭常识补全。"
            f"\n问题：{question}\n请给出 2-4 句答案。"
        )
    else:
        prompt = (
            "你是生态环境多跳问答评测模型。只能使用给定证据回答，保留文档编号和关键数值；不要把相关性写成因果证明。"
            f"\n问题：{question}\n证据：\n{context}\n请给出 2-4 句最终答案。"
        )
    pinned_provider = settings.llm_provider if settings.llm_provider != "auto" else "ollama"
    answer, provider = generate(prompt, temperature=BENCHMARK_TEMPERATURE, max_tokens=BENCHMARK_MAX_TOKENS, timeout=60, provider=pinned_provider)
    if not answer or not answer.strip():
        raise RuntimeError("模型返回空答案")
    return answer.strip(), f"{provider}/{model_name(provider)}"


def _evaluate_benchmark(question: dict, answer: str, selected_docs: list[str], method_id: str) -> dict:
    normalized = re.sub(r"[\s\W_]+", "", answer.lower(), flags=re.UNICODE)
    aliases = question.get("term_aliases", {})
    term_hits = {term: any(re.sub(r"[\s\W_]+", "", alias.lower(), flags=re.UNICODE) in normalized for alias in aliases.get(term, [term])) for term in question["required_terms"]}
    gold_docs = set(question["gold_docs"])
    selected = set(selected_docs)
    covered = sorted(gold_docs & selected)
    missing_terms = [term for term, hit in term_hits.items() if not hit]
    missing_docs = sorted(gold_docs - selected)
    correct = not missing_terms
    return {
        "correct": correct,
        "status": "correct" if correct else "wrong",
        "term_hits": term_hits,
        "missing_terms": missing_terms,
        "answer_fact_recall": round(sum(term_hits.values()) / len(term_hits), 3) if term_hits else 1.0,
        "gold_documents": sorted(gold_docs),
        "selected_documents": sorted(selected),
        "covered_documents": covered,
        "evidence_recall": round(len(covered) / len(gold_docs), 3) if gold_docs else 0,
        "error": "答案缺少关键事实：" + "、".join(missing_terms) if missing_terms else ("答案事实齐全；金标准文档召回不足：" + "、".join(missing_docs) if missing_docs else ""),
    }


def _run_benchmark_method(data: dict, question: dict, method_id: str) -> dict:
    started = time.perf_counter()
    docs = data["documents"]
    records = data["triple_records"]
    steps = [{"label": "Query", "status": "done", "detail": "解析问题中的实体、数值和关系约束"}]
    selected_docs: list[str] = []
    context_parts: list[str] = []
    retrieval_started = time.perf_counter()
    if method_id == "llm":
        steps.append({"label": "LLM", "status": "running", "detail": "不提供外部证据，直接请求模型"})
        answer, provider = _answer_with_llm(question["question"], "", "", mode="direct")
        steps[-1]["status"] = "done"
        retrieval_ms = 0.0
    else:
        if method_id == "dense":
            ranked, dense_backend = _rank_dense(question["question"], docs, BENCHMARK_DOC_BUDGET)
            retrieval_label = f"Dense cosine · {dense_backend}"
        elif method_id in {"ogsp", "triple_text"}:
            triples = _rank_triples(question["question"], records)
            selected_docs = sorted({item["record"]["source_document"].split("_", 1)[0] for item in triples[:5]})
            ranked = [{"document_id": doc_id, "score": round(sum(item["score"] for item in triples if item["record"]["source_document"].startswith(doc_id + "_")), 5)} for doc_id in selected_docs]
            ranked.sort(key=lambda x: (-x["score"], x["document_id"]))
            retrieval_label = "OGSP+ triple ranking"
            triple_lines = [f"{x['record']['subject']} --{x['record']['predicate']}--> {x['record']['object']} [{x['record']['source_document']}]" for x in triples]
            context_parts.append("结构化三元组：\n" + "\n".join(triple_lines))
        elif method_id == "agentrag":
            ranked = _rank_graph_docs_for_benchmark(question["question"], data)
            retrieval_label = "Question-seeded graph PPR"
        else:
            ranked = _rank_bm25(question["question"], docs, BENCHMARK_DOC_BUDGET)
            retrieval_label = "BM25"
        if not selected_docs:
            selected_docs = [item["document_id"] for item in ranked[:BENCHMARK_DOC_BUDGET]]
        steps.append({"label": retrieval_label, "status": "done", "detail": f"得到 {len(selected_docs)} 个候选文档"})
        if method_id == "selfrag":
            first = _rank_bm25(question["question"], docs, top_k=min(3, BENCHMARK_DOC_BUDGET))
            expanded = question["question"] + " " + " ".join(_doc_text(doc)[:180] for doc in _context_docs(data, [x["document_id"] for x in first]))
            ranked = _rank_bm25(expanded, docs, top_k=BENCHMARK_DOC_BUDGET)
            selected_docs = [x["document_id"] for x in ranked[:BENCHMARK_DOC_BUDGET]]
            steps.append({"label": "Coverage heuristic", "status": "done", "detail": "启发式检查首轮文本线索；不调用模型自评判"})
            steps.append({"label": "Query expansion", "status": "done", "detail": "追加首轮命中文档片段并重排，限制 Top-5"})
        if method_id == "cot":
            steps.append({"label": "Evidence chain", "status": "done", "detail": "按来源 → 传播 → 观测顺序组织多跳证据"})
        if method_id == "agentrag":
            steps.append({"label": "Graph PPR", "status": "done", "detail": "由当前问题匹配的图节点作为个性化种子传播并汇总来源文档；该基线不声称完整复现 OGSP+"})
        retrieval_ms = round((time.perf_counter() - retrieval_started) * 1000, 1)
        if method_id == "ogsp":
            context = "\n".join(context_parts[0].splitlines()[:BENCHMARK_TRIPLE_BUDGET + 1])
        else:
            selected_for_context = selected_docs[:5]
            context_parts.append("原始文档：\n" + "\n\n".join(f"[{doc['id']}] {_doc_text(doc)}" for doc in _context_docs(data, selected_for_context)))
            context = "\n\n".join(context_parts)
        context = context[:12000]
        answer, provider = _answer_with_llm(question["question"], context, _fallback_benchmark_answer(question["id"]), mode=method_id)
        steps.append({"label": "Answer", "status": "done", "detail": f"{provider} 生成答案并进行金标准判定"})
    evaluation = _evaluate_benchmark(question, answer, selected_docs, method_id)
    total_ms = round((time.perf_counter() - started) * 1000, 1)
    return {
        "question_id": question["id"],
        "method_id": method_id,
        "label": next(x["label"] for x in _benchmark_methods() if x["id"] == method_id),
        "answer": answer,
        "provider": provider,
        "steps": steps,
        "selected_documents": selected_docs,
        "latency_ms": total_ms,
        "retrieval_ms": retrieval_ms,
        "generation_ms": round(max(0.0, total_ms - retrieval_ms), 1),
        "evaluation": evaluation,
        "protocol": {"document_budget": BENCHMARK_DOC_BUDGET, "temperature": BENCHMARK_TEMPERATURE, "max_tokens": BENCHMARK_MAX_TOKENS},
    }


@router.post("/benchmark/method")
def run_benchmark_method(body: BenchmarkMethodQuery):
    question = next((item for item in fair_benchmark.questions() if item["id"] == body.question_id), None)
    if question is None:
        raise HTTPException(status_code=404, detail="评测问题不存在")
    if body.method_id not in {item["id"] for item in fair_benchmark.methods()}:
        raise HTTPException(status_code=400, detail="评测方法不存在")
    try:
        return fair_benchmark.run_method(question, body.method_id)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"方法执行失败：{exc}") from exc


@router.post("/benchmark")
def run_benchmark(body: BenchmarkQuery):
    return fair_benchmark.run(body.question_ids)


@router.get("/health")
def demo_health():
    return {"status": "alive", "dataset": "graph-from-text-ecology-v3"}
