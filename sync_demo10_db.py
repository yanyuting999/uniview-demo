from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import or_

from src.core.database import SessionLocal
from src.db_tables import (
    Chunk,
    FileRecord,
    OntologyConcept,
    OntologyConstraint,
    OntologyProperty,
    OntologyRelation,
    OntologyVersion,
    TripleAssertion,
)


ROOT = Path(__file__).resolve().parent
GRAPH_PATH = ROOT / "data" / "demo10_graph.json"
VERSION = "demo10-v23.0"
NS = "https://example.org/ecotrace/demo10/ontology#"
ENTITY_NS = "https://example.org/ecotrace/demo10/entity/"
GRAPH_URI = "https://example.org/ecotrace/demo10/graph"
TYPE_INDEX = {}
PROPERTY_INDEX = {}


HIERARCHY = [
    ("demo10_EnvironmentalEntity", "环境调查实体", None, "三日水环境调查任务本体的根类"),
    ("demo10_MonitoringEntity", "监测实体", "demo10_EnvironmentalEntity", "用于表示监测位置和观测记录"),
    ("demo10_MonitoringStation", "监测断面", "demo10_MonitoringEntity", "河道水质监测位置"),
    ("demo10_Observation", "观测记录", "demo10_MonitoringEntity", "带时间、指标和值的监测记录"),
    ("demo10_SourceEntity", "污染源与排水设施", "demo10_EnvironmentalEntity", "可能产生或输送污染负荷的设施"),
    ("demo10_DischargeOutlet", "工业排放口", "demo10_SourceEntity", "生产废水排放设施"),
    ("demo10_PumpStation", "泵站", "demo10_SourceEntity", "城市排水泵站"),
    ("demo10_AgriculturalDrain", "农业排水沟", "demo10_SourceEntity", "农田排水设施"),
    ("demo10_HydrographicEntity", "水文实体", "demo10_EnvironmentalEntity", "河网和传播空间单元"),
    ("demo10_RiverReach", "河段", "demo10_HydrographicEntity", "承载污染物传播的河道空间单元"),
    ("demo10_RiverRoute", "河网路径", "demo10_HydrographicEntity", "多个断面或河段之间的路径"),
    ("demo10_AssessmentEntity", "评价实体", "demo10_EnvironmentalEntity", "阈值、风险和生态评价项"),
    ("demo10_Threshold", "环境评价阈值", "demo10_AssessmentEntity", "生态环境判定条件"),
    ("demo10_EcologicalRisk", "生态风险", "demo10_AssessmentEntity", "由监测指标定义的生态风险项"),
    ("demo10_InterventionEntity", "处置实体", "demo10_EnvironmentalEntity", "现场处置和复测动作"),
    ("demo10_ResponseAction", "现场处置动作", "demo10_InterventionEntity", "关闭、检查、复测和加密采样"),
    ("demo10_ValueEntity", "值实体", "demo10_EnvironmentalEntity", "数值、时间和状态字面值"),
    ("demo10_NumericValue", "数值", "demo10_ValueEntity", "带单位或计量含义的数值"),
    ("demo10_TimeInstant", "时间点", "demo10_ValueEntity", "观测或处置时间"),
]


RELATION_DEFS = {
    "connectedTo": ("连接河段", "demo10_HydrographicEntity", "demo10_HydrographicEntity"),
    "upstreamOf": ("位于上游", "demo10_HydrographicEntity", "demo10_HydrographicEntity"),
    "entersBetween": ("汇入两断面之间", "demo10_SourceEntity", "demo10_RiverRoute"),
    "dischargesTo": ("排入", "demo10_SourceEntity", "demo10_RiverReach"),
    "locatedAt": ("位于", "demo10_SourceEntity", "demo10_EnvironmentalEntity"),
    "isOutletOf": ("属于排水单元", "demo10_DischargeOutlet", "demo10_EnvironmentalEntity"),
    "travelTimeTo": ("传播至", "demo10_HydrographicEntity", "demo10_RiverReach"),
    "followedBy": ("后续观测为", "demo10_Observation", "demo10_Observation"),
    "verifiedAt": ("核验时间", "demo10_SourceEntity", "demo10_TimeInstant"),
    "recheckedAt": ("复查时间", "demo10_SourceEntity", "demo10_TimeInstant"),
}

LITERAL_PREDICATES = {"alertType", "pumpState", "intensiveSamplingTimes", "isRecoveryObservation"}


def iri(name: str) -> str:
    return NS + name


def entity_iri(value: str) -> str:
    encoded = hashlib.sha1(value.encode("utf-8")).hexdigest()[:16]
    return ENTITY_NS + encoded


def class_for(value: str, object_type: str = "entity") -> str:
    if object_type=='entity' and value in TYPE_INDEX:
        return iri('demo10_'+TYPE_INDEX[value])
    if object_type=='string':
        return iri('demo10_ValueEntity')
    if object_type in {"number", "string"}:
        return iri("demo10_NumericValue")
    if object_type == "boolean":
        return iri("demo10_ValueEntity")
    if object_type == "time":
        return iri("demo10_TimeInstant")
    if ":2026-" in value or value.startswith("FOLLOWUP:"):
        return iri("demo10_Observation")
    if value.startswith("S-"):
        return iri("demo10_MonitoringStation")
    if value in {"E-17", "E-99"}:
        return iri("demo10_DischargeOutlet")
    if value in {"O-09"}:
        return iri("demo10_PumpStation")
    if value in {"A-03"}:
        return iri("demo10_AgriculturalDrain")
    if value.startswith("R-") or value.endswith("支渠"):
        return iri("demo10_RiverReach")
    if value == "S-BEC|S-HHXG":
        return iri("demo10_RiverRoute")
    if value in {"DO_WARNING", "SEVERE_LOW_DO", "ALGAL_BLOOM_RISK", "RECOVERY"}:
        return iri("demo10_Threshold")
    if value.startswith("ALERT:"):
        return iri("demo10_ResponseAction")
    if value in {"精细化工车间末端调节池", "老城区排水支管末端", "农田排水沟", "S-UP1上游支渠"}:
        return iri("demo10_SourceEntity")
    return iri("demo10_EnvironmentalEntity")


def property_def(predicate: str, object_type: str) -> tuple[str, str, str, str]:
    if predicate in PROPERTY_INDEX:
        spec=PROPERTY_INDEX[predicate]
        return spec['label'],spec.get('datatype','string'),'demo10_'+spec.get('domain',['EnvironmentalEntity'])[0],'demo10_'+spec.get('range',['ValueEntity'])[0]
    mapping = {
        "observedAt": ("观测时间", "dateTime", "demo10_Observation", "demo10_TimeInstant"),
        "observedNH3N": ("观测氨氮", "decimal", "demo10_Observation", "demo10_NumericValue"),
        "observedTN": ("观测总氮", "decimal", "demo10_Observation", "demo10_NumericValue"),
        "observedDO": ("观测溶解氧", "decimal", "demo10_Observation", "demo10_NumericValue"),
        "dischargeStartedAt": ("排放开始时间", "dateTime", "demo10_DischargeOutlet", "demo10_TimeInstant"),
        "dischargeEndedAt": ("排放结束时间", "dateTime", "demo10_DischargeOutlet", "demo10_TimeInstant"),
        "dischargeFlow": ("排放流量", "decimal", "demo10_DischargeOutlet", "demo10_NumericValue"),
        "dischargeNH3N": ("排放氨氮", "decimal", "demo10_DischargeOutlet", "demo10_NumericValue"),
        "dischargeTN": ("排放总氮", "decimal", "demo10_DischargeOutlet", "demo10_NumericValue"),
        "pumpState": ("泵站状态", "string", "demo10_PumpStation", "demo10_ValueEntity"),
        "flowDuringWindow": ("窗口流量", "decimal", "demo10_PumpStation", "demo10_NumericValue"),
        "meanFlow": ("平均流量", "decimal", "demo10_RiverReach", "demo10_NumericValue"),
        "sampleNH3N": ("样品氨氮", "decimal", "demo10_SourceEntity", "demo10_NumericValue"),
        "rainfallDuringWindow": ("窗口降雨量", "decimal", "demo10_AgriculturalDrain", "demo10_NumericValue"),
        "NH3N_TN_Ratio": ("氨氮总氮比", "decimal", "demo10_EnvironmentalEntity", "demo10_NumericValue"),
        "conductivity": ("电导率", "decimal", "demo10_EnvironmentalEntity", "demo10_NumericValue"),
        "chloride": ("氯离子", "decimal", "demo10_EnvironmentalEntity", "demo10_NumericValue"),
        "alertType": ("异常提示类型", "string", "demo10_ResponseAction", "demo10_ValueEntity"),
        "inspectionAt": ("现场检查时间", "dateTime", "demo10_DischargeOutlet", "demo10_TimeInstant"),
        "verifiedAt": ("核验时间", "dateTime", "demo10_PumpStation", "demo10_TimeInstant"),
        "recheckedAt": ("复查时间", "dateTime", "demo10_AgriculturalDrain", "demo10_TimeInstant"),
        "isolatedAt": ("隔离时间", "dateTime", "demo10_DischargeOutlet", "demo10_TimeInstant"),
        "intensiveSamplingTimes": ("加密采样时间", "string", "demo10_Observation", "demo10_ValueEntity"),
        "isRecoveryObservation": ("是否为恢复观测", "boolean", "demo10_Observation", "demo10_ValueEntity"),
        "followupNH3N": ("复测氨氮", "decimal", "demo10_Observation", "demo10_NumericValue"),
        "followupDO": ("复测溶解氧", "decimal", "demo10_Observation", "demo10_NumericValue"),
        "maximumChlorophyllA": ("最大叶绿素a", "decimal", "demo10_Observation", "demo10_NumericValue"),
        "thresholdValue": ("阈值数值", "decimal", "demo10_Threshold", "demo10_NumericValue"),
        "requiredConsecutiveReadings": ("要求连续监测次数", "integer", "demo10_Threshold", "demo10_NumericValue"),
        "chlorophyllThreshold": ("叶绿素阈值", "decimal", "demo10_Threshold", "demo10_NumericValue"),
        "requiredDurationHours": ("要求持续小时数", "integer", "demo10_Threshold", "demo10_NumericValue"),
        "DOThreshold": ("恢复溶解氧阈值", "decimal", "demo10_Threshold", "demo10_NumericValue"),
    }
    if predicate in mapping:
        return mapping[predicate]
    return (predicate, "string", "demo10_EnvironmentalEntity", "demo10_ValueEntity")


def reset_demo10(session, filenames: set[str]):
    hashes = {hashlib.sha256(("demo10:" + filename).encode()).hexdigest() for filename in filenames}
    # A synthetic document may be renamed while retaining its stable task ID.
    # Include its previous hash before recreating it.  Earlier demo imports did
    # not consistently persist graph_uri on FileRecord, so task_no is the
    # stable cleanup key for this isolated DEMO10 namespace.
    task_numbers = {"DEMO10-" + filename.split("_", 1)[0] for filename in filenames}
    legacy_task_filter = FileRecord.task_no.like("DEMO10-%")
    hashes.update(row[0] for row in session.query(FileRecord.file_hash).filter(
        legacy_task_filter).all())
    session.query(TripleAssertion).filter(or_(
        TripleAssertion.graph_uri == GRAPH_URI,
        TripleAssertion.source_task_no.like("DEMO10-%"),
    )).delete(synchronize_session=False)
    session.query(Chunk).filter(Chunk.file_hash.in_(hashes)).delete(synchronize_session=False)
    session.query(FileRecord).filter(or_(
        FileRecord.file_hash.in_(hashes),
        legacy_task_filter,
    )).delete(synchronize_session=False)
    session.query(OntologyProperty).filter(OntologyProperty.property_id.like("demo10_%")).delete(synchronize_session=False)
    session.query(OntologyRelation).filter(OntologyRelation.relation_id.like("demo10_%")).delete(synchronize_session=False)
    session.query(OntologyConcept).filter(OntologyConcept.concept_id.like("demo10_%")).delete(synchronize_session=False)
    session.query(OntologyConstraint).filter(OntologyConstraint.constraint_id.like("demo10_%")).delete(synchronize_session=False)
    session.query(OntologyVersion).filter(OntologyVersion.version_tag.like("demo10-v%")).delete(synchronize_session=False)
    session.flush()


def main():
    global HIERARCHY, RELATION_DEFS, TYPE_INDEX, PROPERTY_INDEX
    data = json.loads(GRAPH_PATH.read_text(encoding="utf-8"))
    catalog=data['ontology_catalog']
    HIERARCHY=[('demo10_'+c['id'],c['label'],'demo10_'+c['parent'] if c.get('parent') else None,c.get('description','')) for c in catalog['atomic_classes']]
    HIERARCHY.extend(
        ('demo10_'+c['id'], c['label'], 'demo10_EnvironmentalEntity', c['definition'])
        for c in catalog.get('defined_classes', [])
    )
    TYPE_INDEX={n['label']:next((p['class'] for p in n.get('properties',[]) if p.get('class')),'EnvironmentalEntity') for n in data['entities'] if n.get('kind')!='Value'}
    PROPERTY_INDEX={p['id']:p for p in catalog['attributes']}
    RELATION_DEFS={r['id']:(r['label'],'demo10_'+r['domain'][0],'demo10_'+r['range'][0]) for r in catalog['relations']}
    session = SessionLocal()
    try:
        filenames = {
            item["source_filename"]
            for item in data["documents"]
            if item.get("source_filename")
        }
        # A recoverable snapshot scoped to demo rows; no connection credentials.
        snapshot={}
        for model,query in [(TripleAssertion,session.query(TripleAssertion).filter(TripleAssertion.graph_uri==GRAPH_URI)),
            (FileRecord,session.query(FileRecord).filter(FileRecord.graph_uri==GRAPH_URI)),
            (OntologyConcept,session.query(OntologyConcept).filter(OntologyConcept.concept_id.like('demo10_%'))),
            (OntologyRelation,session.query(OntologyRelation).filter(OntologyRelation.relation_id.like('demo10_%'))),
            (OntologyProperty,session.query(OntologyProperty).filter(OntologyProperty.property_id.like('demo10_%'))),
            (OntologyConstraint,session.query(OntologyConstraint).filter(OntologyConstraint.constraint_id.like('demo10_%')))]:
            snapshot[model.__name__]=[{column.name:getattr(row,column.name) for column in model.__table__.columns} for row in query.all()]
        backup=ROOT/'data/backups'/('demo-db-before-v12-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.json')
        backup.parent.mkdir(exist_ok=True);backup.write_text(json.dumps(snapshot,ensure_ascii=False,default=str),encoding='utf-8')
        reset_demo10(session, filenames)
        concepts = {}
        for concept_id, name, parent_id, description in HIERARCHY:
            concepts[concept_id] = OntologyConcept(concept_id=concept_id, name=name, iri=iri(concept_id), description=description, parent_id=parent_id, status="active", synonyms_json="[]")
        session.add_all(concepts.values())
        session.flush()

        relation_records = [item for item in data["triple_records"] if item.get("object_type", "entity") == "entity" and item["predicate"] not in LITERAL_PREDICATES]
        relation_names = {item["predicate"] for item in relation_records}
        for predicate in sorted(relation_names):
            label, default_domain, default_range = RELATION_DEFS.get(predicate, (predicate, "demo10_EnvironmentalEntity", "demo10_EnvironmentalEntity"))
            domain_ids = sorted({class_for(item["subject"]).rsplit("#", 1)[-1] for item in relation_records if item["predicate"] == predicate}) or [default_domain]
            range_ids = sorted({class_for(item["object"]).rsplit("#", 1)[-1] for item in relation_records if item["predicate"] == predicate}) or [default_range]
            session.add(OntologyRelation(relation_id=f"demo10_{predicate}", predicate=predicate, iri=iri(f"demo10_{predicate}"), description=label, domain_ids_json=json.dumps(domain_ids), range_ids_json=json.dumps(range_ids), status="active"))
        property_records = [item for item in data["triple_records"] if item.get("object_type", "entity") != "entity" or item["predicate"] in LITERAL_PREDICATES]
        property_names = {item["predicate"] for item in property_records}
        for predicate in sorted(property_names):
            label, datatype, domain, range_ = property_def(predicate, "literal")
            session.add(OntologyProperty(property_id=f"demo10_{predicate}", name=predicate, iri=iri(f"demo10_{predicate}"), description=label, data_type=datatype, domain_ids_json=json.dumps([domain]), range_ids_json=json.dumps([range_]), status="active"))
        version = OntologyVersion(
            version_tag=VERSION,
            description="Approved Uni*View demonstration task ontology for the three-day Binhe operations and water-quality investigation corpus.",
            approved_count=len(HIERARCHY),
            total_count=len(HIERARCHY),
            approval_rate=1.0,
            snapshot_path="data/graph_deltas/v23-reviewed-topology-and-sup2.json",
            sha256=hashlib.sha256(json.dumps(HIERARCHY, ensure_ascii=False).encode()).hexdigest(),
            is_published=1,
        )
        session.add(version)
        for item in catalog.get("constraints", []):
            session.add(OntologyConstraint(
                constraint_id=f"demo10_{item['id']}",
                constraint_type="business_rule",
                target_id=None,
                expression=item["expression"],
                enabled=1,
            ))
        for index, item in enumerate(catalog.get("vocabulary_entries", []), start=1):
            target = item.get("mapped_attribute") or item.get("mapped_class")
            session.add(OntologyConstraint(
                constraint_id=f"demo10_vocab_{index:02d}",
                constraint_type="vocabulary_entry",
                target_id=f"demo10_{target}" if target else None,
                expression=json.dumps(item, ensure_ascii=False),
                enabled=1,
            ))
        session.flush()

        triple_rows = []
        for doc in data["documents"]:
            filename = doc.get("source_filename") or sorted(name for name in filenames if name.startswith(doc["id"] + "_"))[0]
            content = doc["chunks"][0]["text"]
            file_hash = hashlib.sha256(("demo10:" + filename).encode()).hexdigest()
            task_no = f"DEMO10-{doc['id']}"
            file_record = FileRecord(task_no=task_no, file_hash=file_hash, original_path=f"corpus_demo10/{filename}", file_size=len(content.encode()), mime_type="text/markdown", status="published", task_type="triple_generation", graph_uri=GRAPH_URI, ontology_version=VERSION, confidence_threshold=0.7, total_chunks=1, processed_chunks=1, triple_count=0, current_stage="published", processing_status="completed", extraction_status="completed", validation_status="passed", stage_results_json=json.dumps({"demo10": True, "document_id": doc["id"]}, ensure_ascii=False))
            session.add(file_record)
            session.add(Chunk(file_hash=file_hash, chunk_index=1, content_type="text/markdown", text_content=content, text_preview=content[:1000], token_estimate=len(content) // 2, section_title=doc["title"], status="published", triple_count=0))
            session.flush()
            records = [item for item in data["triple_records"] if item["source_document"].split("_", 1)[0] == doc["id"]]
            file_record.triple_count = len(records)
            for item in records:
                obj_type = item.get("object_type", "entity")
                is_entity = obj_type == "entity" and item["predicate"] not in LITERAL_PREDICATES
                if not is_entity:
                    obj_type = {"pumpState": "string", "alertType": "string", "intensiveSamplingTimes": "string", "isRecoveryObservation": "boolean"}.get(item["predicate"], obj_type)
                subject_class = class_for(item["subject"], "entity")
                object_class = class_for(item["object"], obj_type)
                subject_uri = entity_iri(item["subject"])
                object_uri = entity_iri(item["object"]) if is_entity else None
                if is_entity:
                    relation_id = f"demo10_{item['predicate']}"
                    predicate_uri = iri(relation_id)
                    property_uris = []
                    ontology_relation_id = relation_id
                else:
                    relation_id = None
                    object_class = iri(property_def(item["predicate"], obj_type)[3])
                    property_uri = iri(f"demo10_{item['predicate']}")
                    predicate_uri = property_uri
                    property_uris = [property_uri]
                    ontology_relation_id = None
                datatype = "string" if is_entity else property_def(item["predicate"], obj_type)[1]
                triple_rows.append(TripleAssertion(subject=item["subject"], predicate=item["predicate"], object=item["object"], object_type="entity" if is_entity else "literal", datatype=datatype, confidence=item["confidence"], provenance=file_hash, graph_uri=GRAPH_URI, created_at=datetime.utcnow(), ontology_version=VERSION, kg_relation_id=f"demo10_{item['triple_id']}", subject_entity_id=f"demo10_{hashlib.sha1(item['subject'].encode()).hexdigest()[:24]}", object_entity_id=f"demo10_{hashlib.sha1(item['object'].encode()).hexdigest()[:24]}" if is_entity else None, ontology_relation_id=ontology_relation_id, subject_uri=subject_uri, predicate_uri=predicate_uri, object_uri=object_uri, review_status="approved", status="published", source_id=f"demo10_{doc['id']}", source_task_no=task_no, chunk_index=1, evidence_text=item["evidence"], sources_json=json.dumps([{"file_hash": file_hash, "document_id": doc["id"], "original_filename": filename, "chunk_index": 1, "evidence_text": item["evidence"]}], ensure_ascii=False), subject_class_uris_json=json.dumps([subject_class]), object_class_uris_json=json.dumps([object_class]), ontology_property_uris_json=json.dumps(property_uris), extraction_payload_json=json.dumps({"triple_id": item["triple_id"], "extraction_rule": item["extraction_rule"], "object_type": obj_type}, ensure_ascii=False), validation_status="passed", validation_result_json=json.dumps({"valid": True, "source": "demo10_sync"}), generator_type="rule", model_name="demo10-deterministic", algorithm_version="demo10-v1", prompt_version="none", published_at=datetime.utcnow()))
        session.add_all(triple_rows)
        session.commit()
        # Keep the authored graph immutable during database projection.  The
        # source graph is the evidence-bearing corpus used by retrieval and
        # must remain byte-for-byte identical before and after a DB reload.
        sync_manifest = {
            "version": VERSION,
            "ontology_namespace": NS,
            "ontology_hierarchy": [
                {"id": cid, "label": name, "parent_id": parent, "iri": iri(cid), "description": desc}
                for cid, name, parent, desc in HIERARCHY
            ],
            "ontology_relations": [
                {"id": f"demo10_{p}", "predicate": p, "iri": iri(f"demo10_{p}")}
                for p in sorted(relation_names)
            ],
            "ontology_properties": [
                {"id": f"demo10_{p}", "predicate": p, "iri": iri(f"demo10_{p}")}
                for p in sorted(property_names)
            ],
            "source_graph_sha256": hashlib.sha256(GRAPH_PATH.read_bytes()).hexdigest(),
            "synced_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        }
        (ROOT / "data" / "demo10_db_sync_manifest.json").write_text(
            json.dumps(sync_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps({"version": VERSION, "documents": len(data["documents"]), "concepts": len(HIERARCHY), "relations": len(relation_names), "properties": len(property_names), "triples": len(triple_rows)}, ensure_ascii=False))
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
