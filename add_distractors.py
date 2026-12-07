"""Extend the curated ecology corpus with keyword-overlap distractors.

The records are deliberately plausible, source-grounded observations from
different monitoring contexts. They share terms such as NH3-N, TN, DO, outlet,
and propagation with the benchmark questions, but do not connect to the gold
S-BEC chain. This keeps retrieval evaluation honest without adding gold facts.
"""
from __future__ import annotations

import json
import hashlib
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PATH = ROOT / "data" / "demo10_graph.json"
SCHEMA_PATH = ROOT / "data" / "demo10_retrieval_schema.json"


DISTRACTORS = [
    {
        "id": "D11",
        "title": "D11 北郊支流常规监测记录",
        "type": "environmental_record",
        "date": "2026-08-14",
        "distractor": True,
        "chunks": [{"id": "D11-C1", "text": "# 北郊支流常规监测\n\n北郊支流 R-BEI 的 S-BEI 断面在 06:00 记录 NH3-N 0.34 mg/L、TN 1.18 mg/L、DO 7.1 mg/L。该断面属于独立支流，附近没有 E-17 排口，也没有与 R-BEC 相连的水文路径。记录用于常规背景监测，不作为海河新港事件的来源判断。\n", "entities": ["D11_OBS_S-BEI_0600", "D11_S-BEI", "D11_R-BEI", "D11_NH3_034", "D11_TN_118", "D11_DO_71"], "relations": [200, 201, 202, 203, 204]}],
    },
    {
        "id": "D12",
        "title": "D12 实验室水样仪器校准记录",
        "type": "calibration_record",
        "date": "2026-08-14",
        "distractor": True,
        "chunks": [{"id": "D12-C1", "text": "# 水质分析仪器校准记录\n\n实验室使用含氨氮、总氮和溶解氧的标准样进行校准。样品标签中出现 S-BEC，但该标签只表示仪器质控批次，不代表 S-BEC 断面现场观测；校准液没有排口、河段或传播关系。校准记录不能用于推断 E-17 的排放时段。\n", "entities": ["D12_CAL_S-BEC", "D12_STD_NH3", "D12_STD_TN", "D12_STD_DO"], "relations": [205, 206, 207]}],
    },
    {
        "id": "D13",
        "title": "D13 污水厂工艺月报（西部园区）",
        "type": "process_report",
        "date": "2026-08-13",
        "distractor": True,
        "chunks": [{"id": "D13-C1", "text": "# 西部园区污水厂工艺月报\n\nE-99 排放口的生化池出水在 14:00 的 NH3-N 为 1.06 mg/L、TN 为 8.2 mg/L，DO 为 2.4 mg/L。该数据来自厂内工艺控制点，排放进入 R-WEST，不流向 R-BEC；报告中提到的污染羽流传播仅是工艺模拟，不是 S-BEC 现场事件。\n", "entities": ["D13_OBS_E99_1400", "D13_E-99", "D13_R-WEST", "D13_NH3_106", "D13_TN_82", "D13_DO_24"], "relations": [208, 209, 210, 211, 212]}],
    },
    {
        "id": "D14",
        "title": "D14 生态风险判定培训材料",
        "type": "guidance_note",
        "date": "2026-08-10",
        "distractor": True,
        "chunks": [{"id": "D14-C1", "text": "# 生态风险判定培训摘录\n\n培训案例使用‘排口—河段—断面—生态风险’的通用传播链，并讨论氨氮、总氮和 DO 的阈值。文中的数值是教学示例，不对应 2026-08-14 的 S-BEC 或 S-HHXG 监测记录，也不能作为 E-17 的运行证据。\n", "entities": ["D14_MATERIAL", "D14_EXAMPLE_CHAIN", "D14_NH3N", "D14_TN", "D14_DO"], "relations": [219, 220, 221, 222]}],
    },
    {
        "id": "D15",
        "title": "D15 海湾入海口背景监测",
        "type": "environmental_record",
        "date": "2026-08-14",
        "distractor": True,
        "chunks": [{"id": "D15-C1", "text": "# 海湾入海口背景监测\n\nS-BAY 断面 06:00 的 NH3-N 为 0.28 mg/L、TN 为 1.42 mg/L、DO 为 6.8 mg/L，叶绿素 a 为 4.1 μg/L。S-BAY 位于入海口外侧，与 S-BEC、S-HHXG 不在同一河网，本记录不提供排口溯源或内河传播证据。\n", "entities": ["D15_OBS_S-BAY_0600", "D15_S-BAY", "D15_NH3_028", "D15_TN_142", "D15_DO_68", "D15_CHLA_41"], "relations": [213, 214, 215, 216, 217, 218]}],
    },
]


def entity(eid: str, label: str, kind: str = "Entity", source: str = "D11") -> dict:
    return {"id": eid, "label": label, "kind": kind, "description": "关键词相似干扰语料中的独立节点", "source": source, "degree": 0, "in_degree": 0, "out_degree": 0, "properties": []}


def triple(tid: str, subject: str, predicate: str, obj: str, source: str, evidence: str, object_type: str = "entity") -> dict:
    return {"triple_id": tid, "subject": subject, "predicate": predicate, "object": obj, "source_document": f"{source}_distractor.md", "evidence": evidence, "extraction_rule": "deterministic-distractor-extraction", "confidence": 0.96, "object_type": object_type, "evidence_locator": f"{source} 干扰文档独立记录"}


def main() -> None:
    data = json.loads(PATH.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    data["documents"] = [d for d in data["documents"] if d["id"] not in {x["id"] for x in DISTRACTORS}] + DISTRACTORS
    distractor_ids = {x["id"] for x in DISTRACTORS}
    records = {r["triple_id"]: r for r in data["triple_records"] if r.get("source_document", "").split("_", 1)[0] not in distractor_ids}
    entities = {e["id"]: e for e in data["entities"] if e.get("source") not in distractor_ids}
    rels = {r["triple_id"]: r for r in data["relations"] if r.get("source_title", "").split("_", 1)[0] not in distractor_ids}
    specs = [
        ("T0200", "S-BEI:2026-08-14T06:00:00", "observedAtStation", "S-BEI", "D11", "北郊支流监测表 06:00"),
        ("T0201", "S-BEI:2026-08-14T06:00:00", "observedAt", "2026-08-14T06:00:00", "D11", "北郊支流监测表 06:00", "time"),
        ("T0202", "S-BEI:2026-08-14T06:00:00", "observedNH3N", "0.34", "D11", "北郊支流监测表 06:00", "number"),
        ("T0203", "S-BEI:2026-08-14T06:00:00", "observedTN", "1.18", "D11", "北郊支流监测表 06:00", "number"),
        ("T0204", "S-BEI:2026-08-14T06:00:00", "observedDO", "7.1", "D11", "北郊支流监测表 06:00", "number"),
        ("T0205", "D12_CAL_S-BEC", "calibrationSampleLabel", "S-BEC（校准标签）", "D12", "实验室校准批次标签", "entity"),
        ("T0206", "D12_CAL_S-BEC", "containsAnalyte", "氨氮标准样", "D12", "实验室校准批次标签", "entity"),
        ("T0207", "D12_CAL_S-BEC", "containsAnalyte", "总氮标准样", "D12", "实验室校准批次标签", "entity"),
        ("T0208", "E-99:2026-08-14T14:00:00", "observedAtStation", "S-WEST", "D13", "西部园区工艺控制点 14:00"),
        ("T0209", "E-99", "dischargesTo", "R-WEST", "D13", "西部园区工艺控制点 14:00"),
        ("T0210", "E-99:2026-08-14T14:00:00", "observedNH3N", "1.06", "D13", "西部园区工艺控制点 14:00", "number"),
        ("T0211", "E-99:2026-08-14T14:00:00", "observedTN", "8.2", "D13", "西部园区工艺控制点 14:00", "number"),
        ("T0212", "E-99:2026-08-14T14:00:00", "observedDO", "2.4", "D13", "西部园区工艺控制点 14:00", "number"),
        ("T0213", "S-BAY:2026-08-14T06:00:00", "observedAtStation", "S-BAY", "D15", "海湾背景监测 06:00"),
        ("T0214", "S-BAY:2026-08-14T06:00:00", "observedNH3N", "0.28", "D15", "海湾背景监测 06:00", "number"),
        ("T0215", "S-BAY:2026-08-14T06:00:00", "observedTN", "1.42", "D15", "海湾背景监测 06:00", "number"),
        ("T0216", "S-BAY:2026-08-14T06:00:00", "observedDO", "6.8", "D15", "海湾背景监测 06:00", "number"),
        ("T0217", "S-BAY:2026-08-14T06:00:00", "observedChlorophyllA", "4.1", "D15", "海湾背景监测 06:00", "number"),
        ("T0218", "S-BAY:2026-08-14T06:00:00", "observedAt", "2026-08-14T06:00:00", "D15", "海湾背景监测 06:00", "time"),
        ("T0219", "生态风险培训材料", "usesIllustrativePattern", "排口—河段—断面—生态风险（教学示例）", "D14", "生态风险判定培训案例", "entity"),
        ("T0220", "生态风险培训材料", "mentionsAnalyte", "氨氮（通用指标）", "D14", "生态风险判定培训案例", "entity"),
        ("T0221", "生态风险培训材料", "mentionsAnalyte", "总氮（通用指标）", "D14", "生态风险判定培训案例", "entity"),
        ("T0222", "生态风险培训材料", "mentionsAnalyte", "DO（通用指标）", "D14", "生态风险判定培训案例", "entity"),
    ]
    source_quotes = {
        "D11": "S-BEI 断面在 06:00 记录 NH3-N 0.34 mg/L、TN 1.18 mg/L、DO 7.1 mg/L。",
        "D12": "校准记录不能用于推断 E-17 的排放时段。",
        "D13": "E-99 排放口的生化池出水在 14:00 的 NH3-N 为 1.06 mg/L、TN 为 8.2 mg/L，DO 为 2.4 mg/L。",
        "D15": "S-BAY 断面 06:00 的 NH3-N 为 0.28 mg/L、TN 为 1.42 mg/L、DO 为 6.8 mg/L，叶绿素 a 为 4.1 μg/L。",
        "D14": "培训案例使用‘排口—河段—断面—生态风险’的通用传播链，并讨论氨氮、总氮和 DO 的阈值。",
    }
    node_labels = {
        "D11_OBS_S-BEI_0600": "S-BEI:2026-08-14T06:00:00", "D11_S-BEI": "S-BEI",
        "D12_CAL_S-BEC": "校准批次:S-BEC", "D13_OBS_E99_1400": "E-99:2026-08-14T14:00:00", "D13_E-99": "E-99", "D13_R-WEST": "R-WEST", "D13_S-WEST": "S-WEST",
        "D15_OBS_S-BAY_0600": "S-BAY:2026-08-14T06:00:00", "D15_S-BAY": "S-BAY",
        "D14_MATERIAL": "生态风险培训材料", "D14_EXAMPLE_CHAIN": "排口—河段—断面—生态风险（教学示例）",
        "D14_NH3N": "氨氮（通用指标）", "D14_TN": "总氮（通用指标）", "D14_DO": "DO（通用指标）",
    }
    for eid, label in node_labels.items():
        entities[eid] = entity(eid, label, "Entity", eid.split("_")[0])
    for spec in specs:
        tid, subject, predicate, obj, source, evidence, *rest = spec
        for value, obj_type in ((subject, "entity"), (obj, rest[0] if rest else "entity")):
            if value in {row["label"] for row in entities.values()}:
                continue
            kind = "Value" if obj_type in {"number", "time", "boolean", "string"} else "Entity"
            slug = re.sub(r'[^A-Za-z0-9]+', '_', value).strip('_')
            if not slug:
                slug = hashlib.sha1(value.encode('utf-8')).hexdigest()[:10]
            eid = f"{source}_{slug}"
            if eid in entities and entities[eid]["label"] != value:
                eid = f"{eid}_{hashlib.sha1(value.encode('utf-8')).hexdigest()[:8]}"
            entities.setdefault(eid, entity(eid, value, kind, source))
    next_relation_id = max(int(r["id"]) for r in data["relations"]) + 1
    existing_ids = set(records)
    for index, spec in enumerate(specs):
        tid, subject, predicate, obj, source, evidence, *rest = spec
        evidence = source_quotes[source]
        if tid in existing_ids:
            continue
        ot = rest[0] if rest else "entity"
        records[tid] = triple(tid, subject, predicate, obj, source, evidence, ot)
        sid = next((e["id"] for e in entities.values() if e["label"] == subject), subject)
        oid = next((e["id"] for e in entities.values() if e["label"] == obj), obj)
        rels[tid] = {"id": next_relation_id, "triple_id": tid, "source": sid, "target": oid, "label": predicate, "property": predicate, "evidence": f"{source}_distractor.md", "source_title": f"{source}_distractor.md", "chunk_index": 1, "evidence_text": evidence, "confidence": 0.96, "stage": 0}
        next_relation_id += 1
    data["entities"] = list(entities.values())
    data["triple_records"] = sorted(records.values(), key=lambda r: int(r["triple_id"][1:]))
    data["relations"] = sorted(rels.values(), key=lambda r: int(r["id"]))
    defined_classes = [
        {"id": "PollutionEvent", "label": "污染事件", "definition": "至少由一个观测记录、一个污染指标和一个时间点组成"},
        {"id": "EvidencePath", "label": "证据路径", "definition": "跨文档且由本体允许关系连接的有向 Claim 链"},
        {"id": "RecoveryAssessment", "label": "恢复判定", "definition": "阈值、持续时间与复测结果共同支持的判定"},
    ]
    known_predicates = set(schema["relations"])
    candidate_relations = {}
    for record in data["triple_records"]:
        predicate = record["predicate"]
        if predicate not in known_predicates:
            candidate_relations[predicate] = candidate_relations.get(predicate, 0) + 1
    data["ontology_catalog"] = {
        "version": "demo10-ontology-1.1-distractor-aware",
        "atomic_classes": [
            {"id": class_id, "label": spec.get("label", class_id), "parent": spec.get("parent"), "description": spec.get("description", "")}
            for class_id, spec in schema["classes"].items()
        ],
        "defined_classes": defined_classes,
        "relations": [
            {"id": relation_id, "label": spec.get("label", relation_id), "domain": spec["domain"], "range": spec["range"], "constraint": spec.get("constraint", ""), "literal": False}
            for relation_id, spec in schema["relations"].items() if not spec.get("literal", False)
        ],
        "attributes": [
            {"id": relation_id, "label": spec.get("label", relation_id), "domain": spec["domain"], "range": spec["range"], "datatype": spec.get("datatype", ""), "unit": spec.get("unit", "")}
            for relation_id, spec in schema["relations"].items() if spec.get("literal", False)
        ],
        "candidate_relations": [
            {"id": relation_id, "count": count, "status": "unmapped", "note": "证据保留在抽取结果中，签名确认前不参与本体传播"}
            for relation_id, count in sorted(candidate_relations.items())
        ],
        "constraints": [
            {"id": "C1", "label": "Domain/Range", "rule": "关系两端类型必须满足关系签名"},
            {"id": "C2", "label": "Evidence grounding", "rule": "每条 Claim 的证据片段必须能在来源文档中定位"},
            {"id": "C3", "label": "No literal bridge", "rule": "数值和时间字面量不能作为跨文档传播实体"},
            {"id": "C4", "label": "Independent context", "rule": "明确标记为独立流域或校准批次的记录不能连接到 S-BEC 事件链"},
        ],
    }
    PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"documents": len(data["documents"]), "entities": len(data["entities"]), "relations": len(data["relations"]), "triples": len(data["triple_records"]), "ontology_version": data["ontology_catalog"]["version"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
