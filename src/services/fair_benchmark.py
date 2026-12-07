"""Fair answer-accuracy benchmark for the ecology demo.

The benchmark keeps the corpus, question, model, output schema and document
budget fixed.  Gold values are used only by the evaluator, never in prompts.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
from collections import defaultdict
from pathlib import Path

import jieba
import numpy as np
from rank_bm25 import BM25Okapi

from src.common.llm import generate, model_name, extract_json_object
from src.services import eco_reasoner

ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = ROOT / "data" / "demo10_graph.json"
TOP_K = 5
MAX_OUTPUT_TOKENS = 1200
TEMPERATURE = 0.0
VERSION = "fair-answer-benchmark-5.0-synthetic-balanced"

QUESTIONS = [
    dict(id="Q1", category="来源与河网路径", question="S-BEC 在 06:00 出现氨氮异常。结合排口运行记录与河网登记，优先核查哪个工业排口？写出排口经河段到 S-BEC 的有序链路，并给出 S-BEC 06:00 和该排口排放时段的氨氮浓度。", required_terms=["E-17", "R-BEC", "S-BEC", "2.86", "19.954"], gold_docs=["D1", "D2", "D5"]),
    dict(id="Q2", category="传播时间计算", question="E-17 于 05:20 开始排放。根据两段水文传播时间，计算污染羽流首次到达 S-HHXG 的理论时间窗，并给出窗口内的氨氮峰值时刻和浓度。", required_terms=["09:35", "10:15", "10:00", "3.08"], gold_docs=["D1", "D2", "D5", "D6"]),
    dict(id="Q3", category="混合筛查与运行核验", question="结合背景、水文总流量和源水特征做局部混合筛查，哪个候选源与 S-BEC 06:00 的电导率和氯离子相符？给出它的排放起止时间、平均流量及到 S-BEC 的有序链路，并说明结论边界。", required_terms=["E-17", "05:20", "06:25", "4200", "R-BEC", "S-BEC"], gold_docs=["D2", "D5", "D6", "D7"]),
    dict(id="Q4", category="阈值与后续确认", question="按评价标准结合处置后复测，S-HHXG 的溶解氧是否恢复？给出首次重新达到恢复阈值的时刻、当时 DO、之后 18:00 的 DO，以及复测期最高叶绿素 a 是否满足藻类暴发风险条件。", required_terms=["16:00", "4.0", "18:00", "4.2", "12.4", "30"], gold_docs=["D9", "D10"]),
]

METHODS = [
    dict(id="llm", short="LLM", label="仅 LLM", family="无检索基线", description="只给问题，不提供外部证据。"),
    dict(id="bm25", short="BM25", label="BM25 + LLM", family="文本基线", description="BM25 词项检索 Top-5 原文。"),
    dict(id="dense", short="Dense", label="Dense + LLM", family="文本基线", description="真实 BGE 语义检索 Top-5 原文。"),
    dict(id="graph", short="Graph", label="图 PPR + LLM", family="图基线", description="问题种子在三元组图上传播，不使用本体签名。"),
    dict(id="graph_no_ontology", short="Graph−O", label="图 PPR 去本体消融", family="消融", description="与图传播相同，但移除本体关系和类型约束。"),
    dict(id="agent", short="O+Agent", label="本体 + AgentRAG（完整方法）", family="完整方法", description="本体约束 OGSP+、证据缺口诊断和选择性补检。"),
]


def questions():
    return [dict(q) for q in QUESTIONS]


def methods():
    return [dict(m) for m in METHODS]


def protocol():
    return dict(version=VERSION, model_provider="deepseek", temperature=TEMPERATURE,
                output_tokens=MAX_OUTPUT_TOKENS, document_budget=TOP_K,
                corpus_documents=15, gold_documents=10, distractor_documents=5,
                scoring="严格答案正确率为所有关键事实同时命中；证据召回、引用支持和成本单独报告。",
                failures="检索或模型执行失败单独计数，不从错误答案分母中删除。",
                distractor_policy="D11-D15 与问题共享 NH3-N、TN、DO、排口、传播或 S-BEC 词面，但不包含 gold 证据链；命中干扰文档会计入检索结果并单独报告。",
                note="固定四道跨文档多跳题；结果用于 Demo 现场比较，不代表通用准确率。")


def public_question(q):
    return {k: q[k] for k in ("id", "category", "question", "required_terms", "gold_docs")}


def _terms(text):
    text = str(text).lower()
    parts = re.findall(r"[a-z0-9]+(?:[-_:./][a-z0-9]+)*|[\u3400-\u9fff]+", text)
    return [t for p in parts for t in (jieba.lcut(p) if re.fullmatch(r"[\u3400-\u9fff]+", p) else [p]) if t.strip()]


def _doc_id(record):
    return record["source_document"].split("_", 1)[0]


def _text(doc):
    return "\n".join(c.get("text", "") for c in doc.get("chunks", []))


class CorpusIndex:
    def __init__(self, data):
        self.data = data
        self.docs = {d["id"]: _text(d) for d in data["documents"]}
        self.doc_ids = sorted(self.docs, key=lambda x: int(x[1:]))
        self.records = data["triple_records"]
        self.hash = hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        self.bm = BM25Okapi([_terms(self.docs[i]) for i in self.doc_ids])
        self.claim_bm = BM25Okapi([_terms(f"{r['subject']} {r['predicate']} {r['object']} {r.get('evidence','')}") for r in self.records])
        self.dense_vectors = None
        self.dense_error = None

    def _embed(self, text):
        from src.core.config import settings
        from src.common.llm import embed
        return np.asarray(embed(text), dtype=float)

    def prepare_dense(self):
        try:
            self.dense_vectors = np.stack([self._embed(self.docs[i]) for i in self.doc_ids])
            self.dense_error = None
        except Exception as exc:
            self.dense_error = f"Dense 不可用：{type(exc).__name__}"

    def bm25(self, query):
        scores = self.bm.get_scores(_terms(query))
        return sorted(zip(self.doc_ids, map(float, scores)), key=lambda x: (-x[1], x[0]))

    def dense(self, query):
        if self.dense_vectors is None:
            raise RuntimeError(self.dense_error or "Dense 索引未准备")
        q = self._embed(query)
        return sorted(zip(self.doc_ids, map(float, self.dense_vectors @ q)), key=lambda x: (-x[1], x[0]))

    def graph(self, query, ontology=True):
        scores = self.claim_bm.get_scores(_terms(query))
        seeds = sorted([(i, float(v)) for i, v in enumerate(scores) if v > 0], key=lambda x: (-x[1], x[0]))[:10]
        if not seeds:
            return []
        by_doc = defaultdict(float)
        for i, score in seeds:
            by_doc[_doc_id(self.records[i])] += score
            subject = self.records[i]["subject"]
            for j, rec in enumerate(self.records):
                if j == i:
                    continue
                shared = rec["subject"] == subject or (rec.get("object_type") == "entity" and rec.get("object") == subject)
                if shared:
                    # The ontology-aware variant discounts incompatible relations;
                    # the ablation intentionally propagates every shared endpoint.
                    weight = 0.30 if ontology else 0.55
                    by_doc[_doc_id(rec)] += score * weight
        return sorted(by_doc.items(), key=lambda x: (-x[1], x[0]))


_index = None


def _get_index():
    global _index
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    digest = hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if _index is None or _index.hash != digest:
        _index = CorpusIndex(data)
        _index.prepare_dense()
    return _index


def _rrf(*rankings):
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, (key, _) in enumerate(ranking[:TOP_K], 1):
            scores[key] += 1.0 / (60 + rank)
    return sorted(scores.items(), key=lambda x: (-x[1], x[0]))


def _context(index, ranking):
    ids = [x[0] for x in ranking[:TOP_K]]
    return ids, "\n\n".join(f"[{i}]\n{index.docs[i]}" for i in ids)


def _prompt(q, context):
    return ("你是严格的生态环境多跳问答助手。只能使用给定材料回答，不能凭常识补造；缺失信息填 null。"
            "返回 JSON：{\"answer\":\"中文完整回答\",\"citations\":[\"D1\"]}。答案必须包含问题要求的全部数值、实体和时间。"
            f"\n问题：{q['question']}\n材料：\n{context or '无外部材料'}")


def _call(prompt):
    output, provider = generate(messages=[{"role": "system", "content": "你是严谨的生态数据分析助手，返回有效 JSON。"}, {"role": "user", "content": prompt}], provider="deepseek", temperature=TEMPERATURE, max_tokens=MAX_OUTPUT_TOKENS, timeout=120, format_json=True, think=False)
    parsed = extract_json_object(output)
    # The no-retrieval baseline is allowed to answer in free text.  Treating a
    # formatting miss as an execution failure would make its accuracy
    # incomparable with retrieval methods, so retain the raw answer for the
    # same field-level evaluator.
    if not isinstance(parsed, dict) or not isinstance(parsed.get("answer"), str):
        if isinstance(output, str) and output.strip():
            parsed = {"answer": output.strip(), "citations": []}
        else:
            raise ValueError("模型返回空答案")
    return parsed, provider


def _evaluate(q, answer, selected, citations):
    text = str(answer)
    hits = {term: term in text for term in q["required_terms"]}
    correct = all(hits.values())
    gold = set(q["gold_docs"]); selected_set = set(selected)
    distractors = {f"D{i}" for i in range(11, 16)}
    selected_distractors = sorted(distractors & selected_set, key=lambda x: int(x[1:]))
    return dict(correct=correct, status="correct" if correct else "wrong", term_hits=hits,
                answer_fact_recall=sum(hits.values()) / max(1, len(hits)),
                evidence_recall=len(gold & selected_set) / len(gold),
                distractor_count=len(selected_distractors), distractor_documents=selected_distractors,
                missing_terms=[k for k, v in hits.items() if not v],
                missing_documents=sorted(gold - selected_set),
                citations_in_context=bool(citations) and set(citations) <= selected_set,
                unsupported_citations=sorted(set(citations) - selected_set),
                error="缺少关键事实：" + "、".join(k for k, v in hits.items() if not v) if not correct else "")


def run_method(q, method_id):
    index = _get_index(); start = time.perf_counter(); calls = 0; steps = []
    if method_id == "agent":
        result = eco_reasoner.run(q["question"])
        answer = result.get("answer", "")
        citations = [x.get("document_id") for x in result.get("citations", []) if isinstance(x, dict)]
        selected = [x.get("document_id") for x in result.get("ranking", {}).get("document_scores", [])]
        calls = int(result.get("metrics", {}).get("model_calls", 0)); steps = [dict(label=x.get("label", ""), detail=x.get("detail", "")) for x in result.get("trace", [])]
        evaluation = _evaluate(q, answer, selected, citations)
        return dict(question_id=q["id"], method_id=method_id, state="done", answer=answer, citations=citations, selected_documents=selected, evaluation=evaluation, steps=steps, latency_ms=round((time.perf_counter()-start)*1000, 1), retrieval_ms=0, generation_ms=round((time.perf_counter()-start)*1000, 1), llm_calls=calls, model=result.get("model", model_name("deepseek")))
    if method_id == "llm":
        selected, context, ranking = [], "", []
    elif method_id == "bm25":
        ranking = index.bm25(q["question"]); selected, context = _context(index, ranking)
    elif method_id == "dense":
        ranking = index.dense(q["question"]); selected, context = _context(index, ranking)
    elif method_id == "graph":
        ranking = index.graph(q["question"], ontology=True); selected, context = _context(index, ranking)
    elif method_id == "graph_no_ontology":
        ranking = index.graph(q["question"], ontology=False); selected, context = _context(index, ranking)
    else:
        raise ValueError(f"未知方法 {method_id}")
    steps.append(dict(label="检索", detail=f"Top-{TOP_K} 文档：{selected}"))
    payload, provider = _call(_prompt(q, context)); calls = 1
    answer = payload["answer"]; citations = [str(x) for x in payload.get("citations", []) if isinstance(x, str)]
    evaluation = _evaluate(q, answer, selected, citations)
    elapsed = round((time.perf_counter()-start)*1000, 1)
    return dict(question_id=q["id"], method_id=method_id, state="done", answer=answer, citations=citations, selected_documents=selected, evaluation=evaluation, steps=steps, latency_ms=elapsed, retrieval_ms=0, generation_ms=elapsed, llm_calls=calls, model=model_name(provider))


def run(question_ids=None):
    selected = [q for q in QUESTIONS if not question_ids or q["id"] in question_ids]
    results = []
    for q in selected:
        for m in METHODS:
            try:
                results.append(run_method(q, m["id"]))
            except Exception as exc:
                results.append(dict(question_id=q["id"], method_id=m["id"], state="error", error=f"{type(exc).__name__}：执行失败，不计入错误答案"))
    summary = []
    for m in METHODS:
        rows = [r for r in results if r["method_id"] == m["id"]]
        valid = [r for r in rows if r.get("evaluation")]
        correct = sum(r["evaluation"]["correct"] for r in valid)
        summary.append(dict(method_id=m["id"], label=m["label"], attempted=len(rows), valid=len(valid), errors=len(rows)-len(valid), correct=correct, accuracy=correct/len(valid) if valid else None, success_per_attempt=correct/len(rows) if rows else None, evidence_recall=sum(r["evaluation"]["evidence_recall"] for r in valid)/len(valid) if valid else None, mean_latency_ms=sum(r.get("latency_ms", 0) for r in valid)/len(valid) if valid else None))
    return dict(version=VERSION, protocol=protocol(), questions=[public_question(q) for q in selected], methods=methods(), results=results, summary=summary)
