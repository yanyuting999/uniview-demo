"""Adapt a reviewed ontology-workspace publication to the UniView runtime.

The ontology laboratory keeps source documents, reviewed schema candidates and
reviewed fact candidates in an isolated store. UniView consumes that published
material through the same evidence model as the operational corpus; it never
falls back to the operational database when a lab is selected.
"""
from __future__ import annotations

import hashlib
import re

from src.services import ontology_bootstrap_store


_CLASS_MAP = {
    "outfall": "DischargeOutlet", "watercourse": "RiverReach",
    "location": "SpatialEntity", "industrialfacility": "Facility",
    "equipment": "Facility", "organization": "OperatingOrganization",
    "drainagesystem": "OperatingOrganization", "dischargeevent": "ResponseAction",
    "watersample": "WaterSample", "monitoringstation": "MonitoringStation",
    "pumpstation": "PumpStation",
}
_RELATION_MAP = {
    "flowsto": "upstreamOf", "locatedon": "locatedOn",
    "hasdischargeevent": "hasRecord", "hassample": "sampleOf",
    "hasequipment": "hasFacility", "belongstosystem": "belongsToEnterprise",
    "operatedby": "operatedBy", "hasmeasurement": "hasRecord",
}
_ATTRIBUTE_MAP = {
    "ammonianitrogen": "observedNH3N", "nh3n": "observedNH3N",
    "totalnitrogen": "observedTN", "dissolvedoxygen": "observedDO",
    "chlorophyll": "observedChlorophyllA", "conductivity": "conductivity",
    "chloride": "chloride", "chainage": "chainage",
    "shorelineoffset": "shorelineOffset", "distancevalue": "distanceValue",
    "alongchanneldistance": "distanceValue", "straightlinedistance": "distanceValue",
}
_CORE_CLASSES = {
    "EnvironmentalEntity": None, "SpatialEntity": "EnvironmentalEntity",
    "MonitoringStation": "SpatialEntity", "RiverReach": "SpatialEntity",
    "DischargeOutlet": "EnvironmentalEntity", "PumpStation": "EnvironmentalEntity",
    "OperatingOrganization": "EnvironmentalEntity", "Facility": "EnvironmentalEntity",
    "Observation": "EnvironmentalEntity", "ResponseAction": "EnvironmentalEntity",
    "WaterSample": "Observation", "ValueEntity": "EnvironmentalEntity",
}


def _slug(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def _mapped_class(value: object) -> str:
    raw = str(value or "EnvironmentalEntity")
    return _CLASS_MAP.get(_slug(raw), raw or "EnvironmentalEntity")


def _mapped_relation(value: object) -> str:
    raw = str(value or "relatedTo")
    return _RELATION_MAP.get(_slug(raw), raw[:1].lower() + raw[1:])


def _mapped_attribute(value: object) -> str:
    raw = str(value or "attribute")
    return _ATTRIBUTE_MAP.get(_slug(raw), raw[:1].lower() + raw[1:])


def _validated(rows: list[dict]) -> list[dict]:
    return [row for row in rows if row.get("validation", {}).get("status") == "validated"]


def _entity_hints(documents: list[dict], register) -> None:
    """Register code-like entities named in source text without inventing facts."""
    code_re = re.compile(r"\b(?:S|E|O|P|R|A)-[A-Z0-9]+\b")
    for doc in documents:
        for label in code_re.findall(doc.get("text", "")):
            prefix = label.split("-", 1)[0]
            klass = {"S": "MonitoringStation", "R": "RiverReach", "E": "DischargeOutlet",
                     "O": "DischargeOutlet", "P": "PumpStation", "A": "SpatialEntity"}.get(prefix, "EnvironmentalEntity")
            register(label, klass, doc["id"])


def build_uniview_dataset(lab_id: str) -> tuple[dict, dict]:
    """Return a UniView data/schema pair for one isolated published workspace.

    Only validated facts are executable. View tags travel from the reviewed
    ontology into the runtime catalogue, so a missing time/metric fact remains
    an explicit evidence gap rather than a fabricated analytical result.
    """
    workspace = ontology_bootstrap_store.workspace_data(lab_id)
    database = workspace["database"]
    source_documents = workspace.get("documents", [])
    ontology = workspace.get("ontology", {})
    schema_rows = _validated(ontology.get("published_schema", []))
    triples = _validated(ontology.get("published_triples", []))
    attributes = _validated(ontology.get("published_attribute_facts", []))
    if not ontology.get("publication_id"):
        raise ValueError("Publish a reviewed ontology version before starting an investigation in this database.")

    document_ids = {row["id"]: f"D{index + 1}" for index, row in enumerate(source_documents)}
    documents = [{
        "id": document_ids[row["id"]], "title": row.get("title") or f"Source {index + 1}",
        "type": row.get("document_type") or "source_record", "text": row.get("text", ""), "revision": row.get("content_sha256", "")[:16],
        "source_filename": row["id"], "chunks": [{"id": f"D{index + 1}-C1", "text": row.get("text", "")}],
    } for index, row in enumerate(source_documents)]
    entities, entity_by_key = [], {}

    def register(label: object, klass: object = "EnvironmentalEntity", doc_id: str | None = None) -> str:
        text = str(label or "").strip()
        if not text:
            return ""
        mapped = _mapped_class(klass)
        key = (text.casefold(), mapped)
        if key not in entity_by_key:
            identifier = f"N_{len(entities) + 1:04d}"
            entity_by_key[key] = identifier
            entities.append({"id": identifier, "label": text, "kind": "Entity", "source": doc_id or "", "description": "",
                             "properties": [{"class": mapped}]})
        return entity_by_key[key]

    _entity_hints(documents, register)
    catalog_classes = {key: {"id": key, "label": key, "parent": parent, "view_tags": ["evidence"]}
                       for key, parent in _CORE_CLASSES.items()}
    catalog_relations, catalog_attributes, vocabulary, catalog_defined_classes, catalog_constraints = {}, {}, [], [], []
    for row in schema_rows:
        kind, signature = row.get("kind"), row.get("parent_or_signature", {}) or {}
        tags = [tag for tag in row.get("suggested_view_tags", []) if tag in {"spatial", "time", "metric", "evidence"}] or ["evidence"]
        proposed = row.get("proposed_id") or row.get("label")
        if kind == "entity_class":
            identifier = _mapped_class(proposed)
            catalog_classes[identifier] = {"id": identifier, "label": row.get("label", identifier), "parent": _mapped_class(signature.get("parent")), "view_tags": tags}
        elif kind == "defined_class":
            identifier = _mapped_class(proposed)
            catalog_defined_classes.append({"id": identifier, "label": row.get("label", identifier),
                                            "base_class": _mapped_class(signature.get("base_class", signature.get("parent"))),
                                            "definition": signature.get("definition", ""), "view_tags": tags})
        elif kind == "relation":
            identifier = _mapped_relation(proposed)
            catalog_relations[identifier] = {"id": identifier, "label": row.get("label", identifier),
                                             "domain": [_mapped_class(item) for item in signature.get("domain", [])], "range": [_mapped_class(item) for item in signature.get("range", [])], "view_tags": tags}
        elif kind == "attribute":
            identifier = _mapped_attribute(proposed)
            catalog_attributes[identifier] = {"id": identifier, "label": row.get("label", identifier),
                                               "domain": [_mapped_class(item) for item in signature.get("domain", [])], "datatype": signature.get("datatype", "string"), "unit": signature.get("unit", ""), "view_tags": tags}
        elif kind == "vocabulary_alias":
            canonical = signature.get("canonical")
            if canonical:
                vocabulary.append({"canonical": canonical, "aliases": [row.get("label", "")], "mapped_class": _mapped_class(signature.get("mapped_class") or canonical)})
        elif kind == "constraint":
            target_id = signature.get("target_id", signature.get("relation", signature.get("attribute", "")))
            expression = signature.get("expression", signature.get("rule", ""))
            if target_id and expression:
                # Preserved below as an executable registry entry rather than
                # a decorative annotation in the source document.
                catalog_constraints.append({"id": _mapped_relation(proposed), "label": row.get("label", proposed),
                                            "target_id": target_id, "expression": expression, "view_tags": tags})

    relation_rows, triple_records = [], []
    def evidence_meta(row: dict) -> tuple[str, str, str]:
        evidence = (row.get("evidence") or [{}])[0]
        doc_id = document_ids.get(evidence.get("document_id"), "")
        excerpt = evidence.get("excerpt", "") or row.get("label", "")
        return doc_id, excerpt, f"{doc_id}: reviewed ontology evidence" if doc_id else "reviewed ontology evidence"

    for index, row in enumerate(triples, 1):
        sig = row.get("parent_or_signature", {}) or {}
        doc_id, excerpt, locator = evidence_meta(row)
        source, target = register(sig.get("subject"), sig.get("subject_class"), doc_id), register(sig.get("object"), sig.get("object_class"), doc_id)
        predicate = _mapped_relation(sig.get("predicate"))
        if not source or not target:
            continue
        if predicate not in catalog_relations:
            catalog_relations[predicate] = {"id": predicate, "label": sig.get("predicate_label", predicate), "domain": [], "range": [], "view_tags": row.get("suggested_view_tags", ["evidence"])}
        triple_id = f"T{index:04d}"
        triple_records.append({"triple_id": triple_id, "subject": str(sig.get("subject")), "predicate": predicate, "object": str(sig.get("object")), "object_type": "entity", "source_document": f"{doc_id}_reviewed_ontology.md", "evidence": excerpt, "evidence_locator": locator, "confidence": 1.0, "extraction_rule": "reviewed_lightweight_ontology"})
        relation_rows.append({"id": len(relation_rows) + 1, "triple_id": triple_id, "source": source, "target": target, "property": predicate, "label": catalog_relations[predicate]["label"], "source_title": f"{doc_id}_reviewed_ontology.md", "chunk_index": 1, "confidence": 1.0, "evidence_text": excerpt, "evidence": excerpt, "stage": 0})

    for index, row in enumerate(attributes, len(triple_records) + 1):
        sig = row.get("parent_or_signature", {}) or {}
        doc_id, excerpt, locator = evidence_meta(row)
        register(sig.get("subject"), sig.get("subject_class"), doc_id)
        predicate = _mapped_attribute(sig.get("attribute"))
        if predicate not in catalog_attributes:
            catalog_attributes[predicate] = {"id": predicate, "label": sig.get("attribute_label", predicate), "domain": [], "datatype": "decimal", "unit": "", "view_tags": row.get("suggested_view_tags", ["metric"])}
        triple_records.append({"triple_id": f"T{index:04d}", "subject": str(sig.get("subject")), "predicate": predicate, "object": str(sig.get("value", "")), "object_type": "value", "source_document": f"{doc_id}_reviewed_ontology.md", "evidence": excerpt, "evidence_locator": locator, "confidence": 1.0, "extraction_rule": "reviewed_lightweight_ontology"})

    for entity in entities:
        entity["in_degree"] = sum(edge["target"] == entity["id"] for edge in relation_rows)
        entity["out_degree"] = sum(edge["source"] == entity["id"] for edge in relation_rows)
        entity["degree"] = entity["in_degree"] + entity["out_degree"]
    version = ontology.get("version_tag") or hashlib.sha256(database["id"].encode()).hexdigest()[:12]
    catalog = {"version": version, "atomic_classes": list(catalog_classes.values()), "defined_classes": catalog_defined_classes, "relations": list(catalog_relations.values()), "attributes": list(catalog_attributes.values()), "candidate_relations": [], "constraints": catalog_constraints, "vocabulary_entries": vocabulary}
    data = {"title": f"{database['name']} — reviewed ontology investigation", "version": version, "scope": f"{len(documents)} selected documents · {len(triple_records)} reviewed facts", "ontology": list(catalog_classes.values()), "documents": documents, "entities": entities, "relations": relation_rows, "triple_records": triple_records, "ontology_catalog": catalog, "metrics": {"document_count": len(documents), "entity_count": len(entities), "triple_count": len(triple_records), "relation_count": len(relation_rows)}, "workspace_database": {"id": database["id"], "publication_id": ontology.get("publication_id"), "publication_state": ontology.get("publication_state")}}
    schema = {"version": version, "classes": {item["id"]: item for item in catalog["atomic_classes"] + catalog["defined_classes"]}, "relations": {item["id"]: item for item in catalog["relations"] + catalog["attributes"]}, "vocabulary_entries": vocabulary, "constraints": catalog_constraints, "query_concepts": {}}
    return data, schema
