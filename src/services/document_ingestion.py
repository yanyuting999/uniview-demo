"""Draft-first ingestion for the Uni*View demonstration corpus.

This module deliberately keeps the proposed graph delta separate from the
published graph.  A document is first parsed into candidate ontology terms and
facts, then validated and resolved against the published catalogue.  Nothing
becomes queryable until the caller publishes an explicit selection.
"""
from __future__ import annotations

import json
import hashlib
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DRAFT_DIR = ROOT / "data" / "ingestion_drafts"
DELTA_DIR = ROOT / "data" / "graph_deltas"
BOOTSTRAP_DRAFT_DIR = ROOT / "data" / "ontology_bootstrap_drafts"
# Identifiers are discovered from the *published corpus*, rather than from a
# frozen list of prefixes.  This accepts records such as F-22 and R-SOUTH
# while keeping the actual class decision tied to the current ontology.
CODE_RE = re.compile(r"\b[A-Z][A-Z0-9]{0,15}-[A-Z0-9][A-Z0-9-]{0,30}\b", re.I)
CODE_TOKEN = r"[A-Z][A-Z0-9]{0,15}-[A-Z0-9][A-Z0-9-]{0,30}"
# These names are the four executable UniView perspectives.  "evidence" was
# an older presentation-only label; relations now map explicitly to the
# relation view so every published capability has a stable analytical home.
VIEW_TAGS = ("spatial", "time", "relation", "metric")

# A bootstrap starts without a domain ontology, but never without semantics.
# These roots are a small domain-neutral scaffold, not a hand-authored water
# ontology.  The model may only attach discovered classes to these roots in
# the initial draft; more specific hierarchies are ordinary reviewed deltas.
BOOTSTRAP_META_CLASSES = (
    {"id": "Entity", "label": "Entity", "parent": "", "description": "A distinguishable real-world or informational thing."},
    {"id": "Event", "label": "Event", "parent": "Entity", "description": "An occurrence with an optional time interval."},
    {"id": "Location", "label": "Location", "parent": "Entity", "description": "A physical or logical place."},
    {"id": "Organization", "label": "Organization", "parent": "Entity", "description": "An organization, operator, or accountable party."},
    {"id": "Observation", "label": "Observation", "parent": "Event", "description": "A measurement, sample, or observed state."},
    {"id": "Document", "label": "Document", "parent": "Entity", "description": "A source record that carries evidence."},
)
BOOTSTRAP_META_IDS = {row["id"] for row in BOOTSTRAP_META_CLASSES}


def _normalise_view_tags(raw: Any, *, kind: str, label: str = "", signature: Any = None) -> list[str]:
    """Return user-visible view availability for a lightweight update.

    Tags organize and expose the newly approved capability in UniView. They do
    not override the fixed river-topology allowlist used by the current spatial
    investigation view.
    """
    supplied = ["relation" if str(value).strip().lower() == "evidence" else str(value).strip().lower() for value in raw or []]
    tags = {value for value in supplied if value in VIEW_TAGS}
    text = f"{label} {signature or ''}".lower()
    if not tags:
        if kind in {"relation", "instance_triple"}:
            tags.add("relation")
        if kind == "attribute" and any(token in text for token in ("time", "date", "start", "end", "state", "status", "operation", "maintenance", "valve", "pump")):
            tags.add("time")
        if kind == "attribute" and any(token in text for token in ("decimal", "integer", "mg/", "m³", "flow", "concentration", "conductivity", "chloride", "nitrogen", "oxygen")):
            tags.add("metric")
        if kind == "relation" and any(token in text for token in ("river", "reach", "upstream", "downstream", "located", "connected", "spatial")):
            tags.add("spatial")
    return [tag for tag in VIEW_TAGS if tag in tags]

RELATION_PATTERNS = (
    ("dischargesTo", re.compile(rf"\b(?P<s>{CODE_TOKEN})\b\s+(?:discharges?\s+(?:to|into)|releases?\s+(?:to|into))\s+(?P<o>{CODE_TOKEN})\b", re.I)),
    ("flowsInto", re.compile(rf"\b(?P<s>{CODE_TOKEN})\b\s+flows?\s+into\s+(?P<o>{CODE_TOKEN})\b", re.I)),
    ("upstreamOf", re.compile(rf"\b(?P<s>{CODE_TOKEN})\b\s+is\s+(?:located\s+)?upstream\s+of\s+(?P<o>{CODE_TOKEN})\b", re.I)),
    # Natural-language direction is normalized to the registered predicate:
    # "F-22 sits downstream of S-SOUTH" => S-SOUTH upstreamOf F-22.
    ("upstreamOf_reverse", re.compile(rf"\b(?P<s>{CODE_TOKEN})\b(?:(?!\.\s).){{0,90}}?\bdownstream\s+of\s+(?P<o>{CODE_TOKEN})\b", re.I)),
    ("locatedOn", re.compile(rf"\b(?P<s>{CODE_TOKEN})\b\s+is\s+located\s+on\s+(?P<o>{CODE_TOKEN})\b", re.I)),
    ("locatedOn", re.compile(rf"\b(?P<s>{CODE_TOKEN})\b(?:(?!\.\s).){{0,140}}?\b(?:sits|is\s+positioned|is\s+located|lies)\b(?:(?!\.\s).){{0,120}}?\bon\s+(?P<o>{CODE_TOKEN})\b", re.I)),
)

# Published records use one portable time representation.  The anchor lives
# beside every event/state fact so downstream views never have to guess which
# document-level date belongs to a repeated operation.
ISO_DATETIME_RE = re.compile(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})[T\s](\d{1,2}):(\d{2})(?::(\d{2}))?\b")
MONTH_DATETIME_RE = re.compile(
    r"\b(?:on\s+)?(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)"
    r"(?:\s+(20\d{2}))?(?:\s*(?:at)?\s*(\d{1,2}):(\d{2})(?::(\d{2}))?)?\b", re.I)
TIME_DATE_RE = re.compile(
    r"\b(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(?:on\s+)?(\d{1,2})\s+"
    r"(January|February|March|April|May|June|July|August|September|October|November|December)(?:\s+(20\d{2}))?\b", re.I)
TIME_ONLY_RE = re.compile(r"\b(\d{1,2}):(\d{2})(?::(\d{2}))?\b")
MONTHS = {name: index for index, name in enumerate((
    "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December",
), start=1)}
TIME_BOUND_TOKENS = ("started", "ended", "state", "status", "operation", "discharge", "flow", "pump", "valve", "irrigation", "tailwater", "action", "inspect", "check", "seal", "maintenance", "sample", "closed", "opened")


def _default_year(text: str) -> int | None:
    years = {int(value) for value in re.findall(r"\b(20\d{2})\b", text)}
    return next(iter(years)) if len(years) == 1 else None


def _default_date(text: str, *, default_year: int | None = None) -> str | None:
    """Return one unambiguous document-level date for adjacent time-only lines."""
    dates = set()
    for match in ISO_DATETIME_RE.finditer(text):
        year, month, day = match.group(1), match.group(2), match.group(3)
        dates.add(f"{int(year):04d}-{int(month):02d}-{int(day):02d}")
    for match in MONTH_DATETIME_RE.finditer(text):
        day, month_name, year = match.group(1), match.group(2), match.group(3)
        year_value = int(year) if year else default_year
        if year_value:
            dates.add(f"{year_value:04d}-{MONTHS[month_name.title()]:02d}-{int(day):02d}")
    return next(iter(dates)) if len(dates) == 1 else None


def _normalise_datetime(value: str, *, default_year: int | None = None, default_date: str | None = None) -> str | None:
    """Return an explicit source time as ``YYYY-MM-DDTHH:MM:SS``.

    A missing year is filled only when the submitted document contains one
    unambiguous year; otherwise the draft remains unbound rather than inventing
    a calendar context.
    """
    text = str(value or "")
    match = ISO_DATETIME_RE.search(text)
    if match:
        year, month, day, hour, minute, second = match.groups()
        return f"{int(year):04d}-{int(month):02d}-{int(day):02d}T{int(hour):02d}:{int(minute):02d}:{int(second or 0):02d}"
    match = TIME_DATE_RE.search(text)
    if match:
        hour, minute, second, day, month_name, year = match.groups()
        year_value = int(year) if year else default_year
        if year_value:
            return f"{year_value:04d}-{MONTHS[month_name.title()]:02d}-{int(day):02d}T{int(hour):02d}:{int(minute):02d}:{int(second or 0):02d}"
    match = MONTH_DATETIME_RE.search(text)
    if match:
        day, month_name, year, hour, minute, second = match.groups()
        year_value = int(year) if year else default_year
        if year_value and hour is not None:
            return f"{year_value:04d}-{MONTHS[month_name.title()]:02d}-{int(day):02d}T{int(hour):02d}:{int(minute):02d}:{int(second or 0):02d}"
    match = TIME_ONLY_RE.search(text)
    if match and default_date:
        hour, minute, second = match.groups()
        return f"{default_date}T{int(hour):02d}:{int(minute):02d}:{int(second or 0):02d}"
    return None


def _is_time_bound_attribute(attribute: str, spec: dict) -> bool:
    identifier = str(attribute or "").casefold()
    return spec.get("datatype") == "dateTime" or any(token in identifier for token in TIME_BOUND_TOKENS)


def _temporal_metadata(attribute: str, value: str, evidence: str, spec: dict, document_text: str) -> dict:
    """Normalise explicit event time and record the binding for publication."""
    year = _default_year(document_text)
    date = _default_date(document_text, default_year=year)
    value_time = _normalise_datetime(value, default_year=year, default_date=date)
    anchor = value_time or _normalise_datetime(evidence, default_year=year, default_date=date)
    is_temporal = _is_time_bound_attribute(attribute, spec)
    return {
        "value": value_time if spec.get("datatype") == "dateTime" and value_time else value,
        "time_anchor": anchor or "",
        "time_binding": "explicit" if anchor else ("missing_explicit_time" if is_temporal else "not_applicable"),
    }


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_stem(name: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.strip() or "uploaded-record")
    return value[:120].strip(".-") or "uploaded-record"


def _classes(data: dict) -> set[str]:
    catalog = data.get("ontology_catalog", {})
    return {
        item["id"] for section in ("atomic_classes", "defined_classes")
        for item in catalog.get(section, []) if item.get("id")
    }


def _relation_specs(data: dict) -> dict[str, dict]:
    return {item["id"]: item for item in data.get("ontology_catalog", {}).get("relations", [])}


def _attribute_specs(data: dict) -> dict[str, dict]:
    return {item["id"]: item for item in data.get("ontology_catalog", {}).get("attributes", [])}


def _class_of_entity(entity: dict | None) -> str:
    return ((entity or {}).get("properties") or [{}])[0].get("class", "EnvironmentalEntity")


def _class_parents(data: dict) -> dict[str, str | None]:
    catalog = data.get("ontology_catalog", {})
    parents = {row["id"]: row.get("parent") for row in catalog.get("atomic_classes", []) if row.get("id")}
    # Defined classes are intentionally not expanded into a general theorem
    # prover.  Their optional base class is enough for signature validation.
    parents.update({row["id"]: row.get("base_class", row.get("parent"))
                    for row in catalog.get("defined_classes", []) if row.get("id")})
    return parents


def _is_instance_of(data: dict, class_id: str, allowed: list[str] | tuple[str, ...]) -> bool:
    parents = _class_parents(data)
    cursor = class_id
    seen = set()
    while cursor and cursor not in seen:
        if cursor in allowed:
            return True
        seen.add(cursor)
        cursor = parents.get(cursor)
    return False


def ontology_alignment_registry(data: dict) -> dict:
    """Build the compact alignment registry from the published version.

    It is deliberately a catalogue, not a dump of every document or graph
    fact.  The LLM can choose registered IDs and resolve known instances, but
    cannot invent a private parallel vocabulary.
    """
    catalog = data.get("ontology_catalog", {})
    prefix_classes: dict[str, set[str]] = {}
    for entity in data.get("entities", []):
        # Derive conventions only from canonical instance identifiers, not
        # timestamped segments and samples such as S-UP1:2026-08-13.
        match = re.match(r"^([A-Za-z][A-Za-z0-9]*)-[A-Za-z0-9]+$", entity.get("label", ""))
        if match:
            prefix_classes.setdefault(match.group(1).upper(), set()).add(_class_of_entity(entity))
    return {
        "ontology_version": catalog.get("version", data.get("version", "unknown")),
        "classes": [{"id": row["id"], "parent": row.get("parent")} for row in catalog.get("atomic_classes", [])],
        "relations": [{"id": row["id"], "domain": row.get("domain", []), "range": row.get("range", [])} for row in catalog.get("relations", [])],
        "attributes": [{"id": row["id"], "domain": row.get("domain", []), "datatype": row.get("datatype", "string"), "unit": row.get("unit", "")} for row in catalog.get("attributes", [])],
        "vocabulary": catalog.get("vocabulary_entries", []),
        "known_entities": [{"id": row["id"], "label": row["label"], "class": _class_of_entity(row)} for row in data.get("entities", [])],
        "identifier_prefixes": {prefix: sorted(classes) for prefix, classes in prefix_classes.items()},
    }


def _prefix_class(data: dict, label: str) -> str | None:
    match = re.match(r"^([A-Za-z][A-Za-z0-9]*)-", label)
    if not match:
        return None
    values = ontology_alignment_registry(data)["identifier_prefixes"].get(match.group(1).upper(), [])
    return values[0] if len(values) == 1 else None


def _contextual_class(data: dict, label: str, excerpt: str) -> str | None:
    """Resolve a new identifier from its stated role before any fallback."""
    text = excerpt.casefold()
    if any(word in text for word in ("overflow outlet", "discharge outlet", "outfall", "discharge point")):
        return "DischargeOutlet"
    if "pump station" in text or "pumping station" in text:
        return "PumpStation"
    if any(word in text for word in ("monitoring station", "monitoring section", "sampling station")):
        return "MonitoringStation"
    if "river reach" in text or "river segment" in text:
        return "RiverReach"
    # Existing canonical naming convention remains a compact non-generative
    # fallback after the source wording has been considered.
    return _prefix_class(data, label)


def _resolution_for_label(data: dict, label: str) -> dict:
    fold = label.casefold()
    for entity in data.get("entities", []):
        if entity.get("label", "").casefold() == fold:
            return {"status": "resolved", "entity_id": entity["id"], "canonical_label": entity["label"], "class_id": _class_of_entity(entity)}
    for vocab in data.get("ontology_catalog", {}).get("vocabulary_entries", []):
        if fold in {str(item).casefold() for item in vocab.get("aliases", []) + [vocab.get("canonical", "")] }:
            class_id = vocab.get("mapped_class")
            if class_id:
                return {"status": "vocabulary_aligned", "entity_id": None, "canonical_label": vocab.get("canonical", label), "class_id": class_id}
    inferred = _prefix_class(data, label)
    return {"status": "new_entity" if inferred else "needs_ontology_update", "entity_id": None,
            "canonical_label": label, "class_id": inferred or "EnvironmentalEntity"}


def _validation(status: str, reason: str) -> dict:
    return {"status": status, "reason": reason}


def _sentence_at(text: str, start: int, end: int) -> str:
    left = max(text.rfind(".", 0, start), text.rfind("\n", 0, start)) + 1
    right_candidates = [p for p in (text.find(".", end), text.find("\n", end)) if p >= 0]
    right = min(right_candidates) + 1 if right_candidates else len(text)
    return text[left:right].strip()


def _operation_entities(sentence: str) -> list[str]:
    """Return the identifiers that are explicitly described as acting.

    A river reach mentioned after ``discharged to`` is a destination, not an
    operating record.  Keeping that distinction here prevents publication
    validation from asking a reach to provide a pump/discharge timestamp.
    """
    actor_patterns = (
        # Direct discharge/operation verbs.  The identifier must occur before
        # the verb; this deliberately excludes ``P-02 discharged to R-BEC``'s
        # destination reach.
        rf"\b(?P<actor>{CODE_TOKEN})\b[^.!?]{{0,100}}?\b(?:discharg(?:e|ed|es|ing)|releas(?:e|ed|es|ing)|irrigat(?:e|ed|es|ing)|pump(?:ed|ing|s)?|operat(?:e|ed|es|ing)|record(?:ed|s|ing)|sampl(?:ed|es|ing)|inspect(?:ed|s|ing)|maintain(?:ed|s|ing))\b",
        # Explicit state constructions, including ``V-P02 was opened`` and
        # ``P-02 pump state was running``.
        rf"\b(?P<actor>{CODE_TOKEN})\b[^.!?]{{0,70}}?\b(?:was|were|is|are)\s+(?:opened|closed|running|stopped|idle|started|sealed|inspected|maintained)\b",
        rf"\b(?P<actor>{CODE_TOKEN})\b[^.!?]{{0,50}}?\b(?:pump|valve|equipment)\s+(?:state|status|position)\s+(?:was|is|were|are)\b",
    )
    actors: list[str] = []
    for pattern in actor_patterns:
        for match in re.finditer(pattern, sentence, re.I):
            actor = match.group("actor").upper()
            if actor not in actors:
                actors.append(actor)
    if actors:
        return actors
    # Preserve directly stated one-identifier operational records without
    # turning every identifier in a multi-entity relation sentence into an
    # actor.
    mentioned = [match.group(0).upper() for match in CODE_RE.finditer(sentence)]
    return mentioned[:1]


def _temporal_requirements(text: str) -> list[dict]:
    """List explicit operation-bearing sentences that must retain a time link."""
    default_year = _default_year(text)
    default_date = _default_date(text, default_year=default_year)
    requirements, seen = [], set()
    for sentence in (part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()):
        anchor = _normalise_datetime(sentence, default_year=default_year, default_date=default_date)
        if not anchor:
            continue
        folded = sentence.casefold()
        if not any(token in folded for token in TIME_BOUND_TOKENS):
            continue
        for entity in _operation_entities(sentence):
            key = (entity, anchor)
            if key in seen:
                continue
            seen.add(key)
            requirements.append({"entity": entity, "time_anchor": anchor, "source_excerpt": sentence})
    return requirements


def _refresh_temporal_validation(draft: dict) -> None:
    requirements = draft.get("temporal_requirements", [])
    candidates = draft.get("attribute_candidates", [])
    covered = {
        (str(item.get("subject", "")).casefold(), str(item.get("time_anchor", "")))
        for item in candidates
        if item.get("validation", {}).get("status") == "validated" and item.get("time_anchor")
    }
    for item in requirements:
        item["status"] = "bound" if (item["entity"].casefold(), item["time_anchor"]) in covered else "missing"
    draft["temporal_validation"] = {
        "explicit_operation_records": len(requirements),
        "bound_records": sum(item["status"] == "bound" for item in requirements),
        "status": "passed" if all(item["status"] == "bound" for item in requirements) else "review_required",
    }


def _compact_operation_value(sentence: str) -> str:
    value = re.sub(r"^\s*(?:on\s+)?\d{1,2}\s+[A-Za-z]+(?:\s+20\d{2})?\s*,?\s*", "", sentence, flags=re.I)
    value = re.sub(r"^\s*at\s+\d{1,2}:\d{2}(?::\d{2})?\s*,?\s*", "", value, flags=re.I)
    return value.strip().rstrip(".") or sentence.strip().rstrip(".")


def _add_explicit_temporal_candidates(data: dict, draft: dict) -> None:
    """Recover directly stated event/state facts the model left unproposed.

    This is an evidence-preserving completion step, not semantic guessing: it
    operates only when a source sentence has a resolved identifier, an explicit
    normalised timestamp, and an operational/state phrase.  The chosen fields
    are existing ontology attributes and still pass normal signature checks.
    """
    specs = _attribute_specs(data)
    entities = {item["label"].casefold(): item for item in draft.get("ontology_candidates", [])}
    existing = {(str(item.get("subject", "")).casefold(), item.get("attribute"), str(item.get("time_anchor", "")), str(item.get("value", ""))) for item in draft.get("attribute_candidates", [])}
    year = _default_year(draft["document"]["text"])
    date = _default_date(draft["document"]["text"], default_year=year)
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", draft["document"]["text"]) if part.strip()]
    for sentence in sentences:
        active_entities = _operation_entities(sentence)
        anchor = _normalise_datetime(sentence, default_year=year, default_date=date)
        folded = sentence.casefold()
        if not anchor or not active_entities or not any(token in folded for token in TIME_BOUND_TOKENS):
            continue
        candidates: list[tuple[str, str]] = []
        if any(token in folded for token in ("valve", "pump", "closed", "opened", "inspection", "inspect", "check", "seal", "maintenance")):
            candidates.append(("equipmentStatus", _compact_operation_value(sentence)))
        if "pump" in folded and any(token in folded for token in ("not start", "started", "stopped", "running", "idle")):
            candidates.append(("pumpState", _compact_operation_value(sentence)))
        if "discharg" in folded and "start" in folded:
            candidates.append(("dischargeStartedAt", anchor))
        if "discharg" in folded and any(token in folded for token in ("end", "stop", "close")):
            candidates.append(("dischargeEndedAt", anchor))
        for entity_label in active_entities:
            entity = entities.get(entity_label.casefold())
            if not entity:
                continue
            for attribute, value in candidates:
                spec = specs.get(attribute)
                if not spec or not _is_instance_of(data, entity["suggested_class"], spec.get("domain", [])):
                    continue
                temporal = _temporal_metadata(attribute, value, sentence, spec, draft["document"]["text"])
                key = (entity_label.casefold(), attribute, temporal["time_anchor"], str(temporal["value"]))
                if key in existing:
                    continue
                object_type = "number" if spec.get("datatype") in {"decimal", "integer", "bounded_decimal"} else "time" if spec.get("datatype") == "dateTime" else "literal"
                draft.setdefault("attribute_candidates", []).append({
                    "candidate_id": f"ATT-{len(draft.get('attribute_candidates', []))+1}",
                    "subject": entity["label"], "attribute": attribute, "attribute_label": spec.get("label", attribute),
                    "value": temporal["value"], "unit": spec.get("unit", ""), "object_type": object_type,
                    "source_excerpt": sentence, "time_anchor": temporal["time_anchor"], "time_binding": temporal["time_binding"],
                    "validation": _validation("validated" if temporal["time_binding"] == "explicit" else "needs_ontology_update",
                        "Direct source sentence is bound to a registered ontology attribute and ISO event time." if temporal["time_binding"] == "explicit" else "Explicit operation time could not be normalised."),
                })
                existing.add(key)


def _candidate_entities(data: dict, text: str) -> list[dict]:
    results, seen = [], set()
    for match in CODE_RE.finditer(text):
        label = match.group(0).upper()
        if label in seen:
            continue
        seen.add(label)
        resolution = _resolution_for_label(data, label)
        excerpt = _sentence_at(text, match.start(), match.end())
        if resolution["status"] == "needs_ontology_update":
            inferred = _contextual_class(data, label, excerpt)
            if inferred:
                resolution = {"status": "new_entity", "entity_id": None, "canonical_label": label, "class_id": inferred}
        class_id = resolution["class_id"]
        aligned = resolution["status"] in {"resolved", "vocabulary_aligned"} or class_id != "EnvironmentalEntity"
        results.append({
            "candidate_id": f"ENT-{len(results)+1}",
            "label": label,
            "suggested_class": class_id,
            "source_excerpt": excerpt,
            "resolution": {
                "status": resolution["status"],
                "entity_id": resolution["entity_id"],
                "canonical_label": resolution["canonical_label"],
            },
            "validation": _validation(
                "validated" if aligned and class_id in _classes(data) else "needs_ontology_update",
                "Matched the current published entity/alias." if resolution["status"] in {"resolved", "vocabulary_aligned"}
                else "Identifier prefix was observed with one registered class in the current published corpus." if aligned
                else "No published entity, alias, or unambiguous current identifier convention resolves this identifier; select a lightweight ontology proposal if needed.",
            ),
        })
    return results


def _candidate_relations(data: dict, text: str, entities: list[dict]) -> list[dict]:
    entity_by_label = {item["label"]: item for item in entities}
    relations, seen, specs = [], set(), _relation_specs(data)
    for predicate, pattern in RELATION_PATTERNS:
        for match in pattern.finditer(text):
            subject, obj = match.group("s").upper(), match.group("o").upper().strip(" .")
            if predicate == "upstreamOf_reverse":
                subject, obj, predicate = obj, subject, "upstreamOf"
            key = (subject, predicate, obj)
            if key in seen:
                continue
            seen.add(key)
            s_entity, o_entity = entity_by_label.get(subject), entity_by_label.get(obj)
            spec = specs.get(predicate)
            type_ok = bool(spec and s_entity and o_entity and _is_instance_of(data, s_entity["suggested_class"], spec.get("domain", []))
                           and _is_instance_of(data, o_entity["suggested_class"], spec.get("range", [])))
            status = "validated" if type_ok else "needs_ontology_update"
            relations.append({
                "candidate_id": f"REL-{len(relations)+1}",
                "subject": subject,
                "predicate": predicate,
                "predicate_label": (spec or {}).get("label", predicate),
                "object": obj,
                "source_excerpt": _sentence_at(text, match.start(), match.end()),
                "validation": {
                    "status": status,
                    "reason": "Relation is registered and its domain/range matches the resolved current ontology classes." if status == "validated" else "The predicate or endpoint class is not aligned to the current ontology signature; resolve it or select a lightweight update proposal.",
                },
            })
    return relations


def _refresh_validation(draft: dict) -> None:
    entities = draft["ontology_candidates"]
    relations = draft["relation_candidates"]
    attributes = draft.get("attribute_candidates", [])
    updates = draft.get("ontology_update_candidates", [])
    draft["validation"] = {
        "aligned_ontology_version": draft["ontology_alignment"]["version"],
        "type_and_role_validation": "passed" if all(x["validation"]["status"] == "validated" for x in entities + relations + attributes) else "review_required",
        "entity_resolution": {"resolved": sum(x["resolution"]["status"] == "resolved" for x in entities), "new": sum(x["resolution"]["status"] != "resolved" for x in entities)},
        "relation_validation": {"validated": sum(x["validation"]["status"] == "validated" for x in relations), "review_required": sum(x["validation"]["status"] != "validated" for x in relations)},
        "attribute_validation": {"validated": sum(x["validation"]["status"] == "validated" for x in attributes), "review_required": sum(x["validation"]["status"] != "validated" for x in attributes)},
        "ontology_updates": {"pending": len(updates), "selected_by_default": 0},
    }


def _revalidate_relation_candidates(data: dict, draft: dict) -> None:
    entities = {row["label"].casefold(): row for row in draft.get("ontology_candidates", [])}
    for relation in draft.get("relation_candidates", []):
        spec = _relation_specs(data).get(relation["predicate"])
        subject, object_ = entities.get(relation["subject"].casefold()), entities.get(relation["object"].casefold())
        valid = bool(spec and subject and object_ and _is_instance_of(data, subject["suggested_class"], spec.get("domain", [])) and _is_instance_of(data, object_["suggested_class"], spec.get("range", [])))
        relation["validation"] = _validation("validated" if valid else "needs_ontology_update", "Relation is registered and its domain/range matches the resolved current ontology classes." if valid else "The predicate or endpoint class is not aligned to the current ontology signature; resolve it or select a lightweight update proposal.")


def _revalidate_attribute_candidates(data: dict, draft: dict) -> None:
    """Refresh stored draft facts against the current published signatures.

    This makes a draft resilient to a compatible ontology broadening made
    between extraction and publication, without approving any new term that
    is still absent from the ontology catalogue.
    """
    entities = {row["label"].casefold(): row for row in draft.get("ontology_candidates", [])}
    specs = _attribute_specs(data)
    for attribute in draft.get("attribute_candidates", []):
        subject = entities.get(str(attribute.get("subject", "")).casefold())
        spec = specs.get(attribute.get("attribute"))
        time_ok = attribute.get("time_binding") != "missing_explicit_time"
        valid = bool(spec and subject and time_ok and _is_instance_of(data, subject["suggested_class"], spec.get("domain", [])))
        attribute["validation"] = _validation(
            "validated" if valid else "needs_ontology_update",
            "Attribute, subject class, and explicit time binding match the current published ontology." if valid
            else "Attribute signature, subject class, unit, or required operation-time binding needs confirmation before publication.",
        )


def refresh_draft_against_ontology(data: dict, draft: dict) -> bool:
    """Re-evaluate a saved review draft without changing its selected content."""
    before = json.dumps({
        "temporal_requirements": draft.get("temporal_requirements", []),
        "relation_validation": [item.get("validation") for item in draft.get("relation_candidates", [])],
        "attribute_validation": [item.get("validation") for item in draft.get("attribute_candidates", [])],
    }, sort_keys=True)
    draft["temporal_requirements"] = _temporal_requirements(draft["document"]["text"])
    draft.setdefault("ontology_alignment", {})["version"] = ontology_alignment_registry(data)["ontology_version"]
    _revalidate_relation_candidates(data, draft)
    _revalidate_attribute_candidates(data, draft)
    _refresh_temporal_validation(draft)
    _refresh_validation(draft)
    after = json.dumps({
        "temporal_requirements": draft.get("temporal_requirements", []),
        "relation_validation": [item.get("validation") for item in draft.get("relation_candidates", [])],
        "attribute_validation": [item.get("validation") for item in draft.get("attribute_candidates", [])],
    }, sort_keys=True)
    return before != after


def _append_ontology_update(data: dict, draft: dict, item: dict, text_folded: str) -> bool:
    kind = str(item.get("kind", "")).strip()
    label = str(item.get("label", "")).strip()
    proposed_id = re.sub(r"[^A-Za-z0-9_]", "", str(item.get("proposed_id", "")).strip())
    signature = item.get("parent_or_signature", item.get("signature", ""))
    if kind not in {"entity_class", "relation", "attribute", "vocabulary_alias"} or not label or label.casefold() not in text_folded:
        return False
    if not proposed_id:
        proposed_id = re.sub(r"[^A-Za-z0-9]", "", label.title())[:60] or "ProposedTerm"
    registered = _classes(data) | set(_relation_specs(data)) | set(_attribute_specs(data))
    if proposed_id in registered:
        return False
    key = (kind, proposed_id)
    if key in {(row["kind"], row["proposed_id"]) for row in draft.get("ontology_update_candidates", [])}:
        return False
    evidence = str(item.get("evidence", "")).strip()
    draft.setdefault("ontology_update_candidates", []).append({
        "candidate_id": f"ONT-{len(draft.get('ontology_update_candidates', []))+1}",
        "kind": kind, "label": label, "proposed_id": proposed_id,
        "parent_or_signature": signature, "source_excerpt": evidence or label,
        "suggested_view_tags": _normalise_view_tags(item.get("view_tags"), kind=kind, label=label, signature=signature),
        "validation": _validation("needs_confirmation", "No compatible registered ontology ID was available. This is a lightweight pending proposal and is not queryable until explicitly published."),
    })
    return True


def merge_llm_proposals(data: dict, draft: dict, raw_proposal: str, provider: str) -> dict:
    """Merge model extraction only after current-version signature checks."""
    try:
        cleaned = re.sub(r"^\s*```(?:json)?|```\s*$", "", raw_proposal.strip(), flags=re.I | re.M)
        proposed = json.loads(cleaned)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{provider} returned an invalid ontology-constrained extraction contract; no semantic draft was created.") from exc
    if not isinstance(proposed, dict):
        _add_explicit_temporal_candidates(data, draft)
        _refresh_temporal_validation(draft)
        _refresh_validation(draft)
        return draft
    text_folded = draft["document"]["text"].casefold()
    classes = _classes(data)
    entity_by_label = {item["label"].casefold(): item for item in draft["ontology_candidates"]}
    accepted_entities = accepted_relations = accepted_attributes = accepted_updates = 0
    for item in proposed.get("entities", []):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label", "")).strip()
        if not label or label.casefold() not in text_folded:
            continue
        selected = str(item.get("class_id", item.get("class", ""))).strip()
        existing_candidate = entity_by_label.get(label.casefold())
        if existing_candidate:
            # Regex discovery supplies the mention; the ontology-constrained
            # model may still resolve its type using a registered ID.  This is
            # an alignment upgrade, not a duplicate entity.
            if (existing_candidate["resolution"]["status"] != "resolved" and selected in classes):
                existing_candidate["suggested_class"] = selected
                existing_candidate["validation"] = _validation("validated", "LLM selected a registered current ontology class for this detected identifier.")
                existing_candidate["source_excerpt"] = str(item.get("evidence", "")).strip() or existing_candidate["source_excerpt"]
                accepted_entities += 1
            continue
        resolution = _resolution_for_label(data, label)
        class_id = resolution["class_id"] if resolution["status"] in {"resolved", "vocabulary_aligned"} else (selected if selected in classes else resolution["class_id"])
        status = "validated" if class_id in classes and (resolution["status"] != "needs_ontology_update" or selected in classes) else "needs_ontology_update"
        candidate = {"candidate_id": f"ENT-{len(draft['ontology_candidates'])+1}", "label": resolution["canonical_label"] if resolution["status"] == "resolved" else label,
            "suggested_class": class_id, "source_excerpt": str(item.get("evidence", "")).strip() or label,
            "resolution": {key: resolution[key] for key in ("status", "entity_id", "canonical_label")},
            "validation": _validation(status, "LLM class selection matched a registered current ontology ID and passed entity resolution." if status == "validated" else "No registered class could be verified for this extracted entity; retain only with a lightweight ontology proposal.")}
        draft["ontology_candidates"].append(candidate); entity_by_label[candidate["label"].casefold()] = candidate; accepted_entities += 1
    predicates = _relation_specs(data)
    relation_keys = {(x["subject"].casefold(), x["predicate"], x["object"].casefold()) for x in draft["relation_candidates"]}
    for item in proposed.get("relations", []):
        if not isinstance(item, dict):
            continue
        subject, predicate, obj = (str(item.get("subject", "")).strip(), str(item.get("predicate", "")).strip(), str(item.get("object", "")).strip())
        s_candidate, o_candidate, spec = entity_by_label.get(subject.casefold()), entity_by_label.get(obj.casefold()), predicates.get(predicate)
        key = (subject.casefold(), predicate, obj.casefold())
        if not subject or not obj or key in relation_keys:
            continue
        type_ok = bool(spec and s_candidate and o_candidate and _is_instance_of(data, s_candidate["suggested_class"], spec.get("domain", [])) and _is_instance_of(data, o_candidate["suggested_class"], spec.get("range", [])))
        if not spec:
            continue
        draft["relation_candidates"].append({"candidate_id": f"REL-{len(draft['relation_candidates'])+1}", "subject": s_candidate["label"] if s_candidate else subject, "predicate": predicate,
            "predicate_label": spec.get("label", predicate), "object": o_candidate["label"] if o_candidate else obj, "source_excerpt": str(item.get("evidence", "")).strip() or f"{subject} {predicate} {obj}",
            "validation": _validation("validated" if type_ok else "needs_ontology_update", "LLM relation proposal passed the registered predicate and domain/range signature." if type_ok else "Registered predicate does not match the resolved endpoint classes.")})
        relation_keys.add(key); accepted_relations += 1
    attributes = _attribute_specs(data)
    attribute_keys = {(x["subject"].casefold(), x["attribute"], str(x["value"])) for x in draft.get("attribute_candidates", [])}
    for item in proposed.get("attributes", []):
        if not isinstance(item, dict):
            continue
        subject, attribute, value = str(item.get("subject", "")).strip(), str(item.get("attribute", "")).strip(), str(item.get("value", "")).strip()
        subject_candidate, spec = entity_by_label.get(subject.casefold()), attributes.get(attribute)
        key = (subject.casefold(), attribute, value)
        if not subject or not value or key in attribute_keys or not spec:
            continue
        type_ok = bool(subject_candidate and _is_instance_of(data, subject_candidate["suggested_class"], spec.get("domain", [])))
        expected_unit, supplied_unit = str(spec.get("unit", "")), str(item.get("unit", "")).strip()
        unit_ok = not expected_unit or not supplied_unit or supplied_unit == expected_unit
        object_type = "number" if spec.get("datatype") in {"decimal", "integer", "bounded_decimal"} else "time" if spec.get("datatype") == "dateTime" else "literal"
        evidence = str(item.get("evidence", "")).strip() or f"{subject} {attribute} {value}"
        temporal = _temporal_metadata(attribute, value, evidence, spec, draft["document"]["text"])
        value = temporal["value"]
        draft.setdefault("attribute_candidates", []).append({"candidate_id": f"ATT-{len(draft.get('attribute_candidates', []))+1}", "subject": subject_candidate["label"] if subject_candidate else subject,
            "attribute": attribute, "attribute_label": spec.get("label", attribute), "value": value, "unit": supplied_unit or expected_unit, "object_type": object_type,
            "source_excerpt": evidence, "time_anchor": temporal["time_anchor"], "time_binding": temporal["time_binding"],
            "validation": _validation("validated" if type_ok and unit_ok and temporal["time_binding"] != "missing_explicit_time" else "needs_ontology_update",
                "Attribute, subject class, unit, and explicit time binding align to the current ontology." if type_ok and unit_ok and temporal["time_binding"] != "missing_explicit_time" else "Attribute signature, subject class, unit, or required operation-time binding needs confirmation before publication.")})
        attribute_keys.add(key); accepted_attributes += 1
    for item in proposed.get("ontology_updates", []):
        if isinstance(item, dict) and _append_ontology_update(data, draft, item, text_folded):
            accepted_updates += 1
    _revalidate_relation_candidates(data, draft)
    _add_explicit_temporal_candidates(data, draft)
    draft["proposal_engine"] = f"{provider} proposal + current-version alignment"
    draft["llm_proposal"] = {"accepted_entities": accepted_entities, "accepted_relations": accepted_relations, "accepted_attributes": accepted_attributes, "accepted_ontology_updates": accepted_updates}
    _refresh_temporal_validation(draft)
    _refresh_validation(draft)
    return draft


def create_draft(data: dict, *, title: str, source_filename: str, document_type: str, text: str, proposal_engine: str = "LLM", llm_proposal: str | None = None, llm_provider: str = "") -> dict:
    clean_text = text.strip()
    if len(clean_text) < 12:
        raise ValueError("Document text must contain at least 12 characters.")
    entities = _candidate_entities(data, clean_text)
    relations = _candidate_relations(data, clean_text, entities)
    draft_id = uuid.uuid4().hex
    known_entity_ids = {item["resolution"]["entity_id"] for item in entities if item["resolution"]["entity_id"]}
    draft = {
        "draft_id": draft_id,
        "created_at": _now(),
        "status": "awaiting_confirmation",
        "proposal_engine": proposal_engine,
        "ontology_alignment": {
            "version": ontology_alignment_registry(data)["ontology_version"],
            "mode": "published_catalogue_and_entity_registry",
            "rule": "Entities, relations, and attributes must resolve to the current published ontology version. Only unresolved concepts may enter the pending lightweight-update list.",
        },
        "evolution_protocol": {
            "phase": "quarantined_proposal",
            "separation": "New instances are data candidates; only genuinely unmodeled classes, relations, attributes, or aliases may become ontology-update candidates.",
            "admission_gates": [
                "source-sentence evidence",
                "published-identifier alignment where available",
                "relation domain/range or attribute domain/datatype/unit validation",
                "time binding for explicit operational records",
                "reviewer-selected publication after revalidation",
            ],
            "publication_effect": "No candidate in this draft changes the published ontology or evidence graph before explicit confirmation.",
        },
        "document": {
            "title": title.strip() or "Untitled source record",
            "source_filename": _safe_stem(source_filename or "uploaded-record.md"),
            "type": document_type.strip() or "Operational record",
            "text": clean_text,
        },
        "ontology_candidates": entities,
        "relation_candidates": relations,
        "attribute_candidates": [],
        "ontology_update_candidates": [],
        "temporal_requirements": _temporal_requirements(clean_text),
        "temporal_validation": {},
        "validation": {},
        "versioned_delta_preview": {
            "operation": "publish selected candidates",
            "new_document": True,
            "candidate_entities": len(entities),
            "candidate_relations": len(relations),
            "candidate_attributes": 0,
            "candidate_ontology_updates": 0,
            "publication_requires_confirmation": True,
        },
    }
    if not llm_proposal:
        raise ValueError("No ontology-constrained model proposal was returned; semantic draft creation stopped before publication.")
    draft = merge_llm_proposals(data, draft, llm_proposal, llm_provider or "LLM")
    triple_count = len(draft.get("relation_candidates", [])) + len(draft.get("attribute_candidates", []))
    if not triple_count:
        raise ValueError("The model did not return any ontology-aligned fact triple. No semantic draft was created; retry extraction instead of publishing isolated entities.")
    draft["versioned_delta_preview"].update({
        "candidate_entities": len(draft["ontology_candidates"]),
        "candidate_relations": len(draft["relation_candidates"]),
        "candidate_attributes": len(draft.get("attribute_candidates", [])),
        "candidate_ontology_updates": len(draft.get("ontology_update_candidates", [])),
    })
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    (DRAFT_DIR / f"{draft_id}.json").write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    return draft


def load_draft(draft_id: str) -> dict:
    path = DRAFT_DIR / f"{draft_id}.json"
    if not path.exists():
        raise FileNotFoundError(draft_id)
    return json.loads(path.read_text(encoding="utf-8"))


def save_draft(draft: dict) -> None:
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    (DRAFT_DIR / f"{draft['draft_id']}.json").write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")


def _next_document_id(data: dict) -> str:
    numbers = [int(match.group(1)) for doc in data.get("documents", []) if (match := re.fullmatch(r"D(\d+)", doc.get("id", "")))]
    return f"D{max(numbers, default=0) + 1}"


def _next_node_number(data: dict) -> int:
    return max((int(item["id"].split("_")[1]) for item in data.get("entities", []) if re.fullmatch(r"N_\d+", item.get("id", ""))), default=0) + 1


def _next_triple_number(data: dict) -> int:
    return max((int(str(item["triple_id"])[1:]) for item in data.get("triple_records", []) if re.fullmatch(r"T\d+", str(item.get("triple_id", "")))), default=0) + 1


def _selected(items: list[dict], identifiers: list[str] | None) -> list[dict]:
    return [item for item in items if identifiers is None or item["candidate_id"] in set(identifiers)]


def _publish_ontology_updates(data: dict, updates: list[dict]) -> list[str]:
    """Apply explicit, bounded ontology additions before their facts.

    New instances are not ontology changes.  The published semantic kernel is
    deliberately bounded: classes, typed relations/attributes, vocabulary,
    and executable constraints.  Every caller must have completed the
    fact-backed admission gate before reaching this function.
    """
    catalog = data.setdefault("ontology_catalog", {})
    catalog.setdefault("atomic_classes", [])
    catalog.setdefault("defined_classes", [])
    catalog.setdefault("relations", [])
    catalog.setdefault("attributes", [])
    catalog.setdefault("vocabulary_entries", [])
    catalog.setdefault("constraints", [])
    classes, relations, attributes = _classes(data), _relation_specs(data), _attribute_specs(data)
    published = []
    for candidate in updates:
        identifier, kind = candidate["proposed_id"], candidate["kind"]
        signature = candidate.get("parent_or_signature") or {}
        view_tags = _normalise_view_tags(candidate.get("view_tags", candidate.get("suggested_view_tags")), kind=kind, label=candidate.get("label", ""), signature=signature)
        if isinstance(signature, str):
            try:
                signature = json.loads(signature)
            except json.JSONDecodeError:
                signature = {"parent": signature}
        if kind == "entity_class" and identifier not in classes:
            parent = signature.get("parent", "EnvironmentalEntity") if isinstance(signature, dict) else "EnvironmentalEntity"
            if parent not in classes:
                raise ValueError(f"Ontology update {identifier} has no registered parent class.")
            catalog["atomic_classes"].append({"id": identifier, "label": candidate["label"], "parent": parent, "description": f"Lightweight update from {candidate['candidate_id']}", "view_tags": view_tags})
        elif kind == "defined_class" and identifier not in classes:
            base_class = signature.get("base_class", signature.get("parent", "")) if isinstance(signature, dict) else ""
            definition = signature.get("definition", "") if isinstance(signature, dict) else ""
            if base_class not in classes or not str(definition).strip():
                raise ValueError(f"Defined class {identifier} needs a registered base class and explicit definition.")
            catalog["defined_classes"].append({"id": identifier, "label": candidate["label"], "base_class": base_class,
                                               "definition": str(definition).strip(), "view_tags": view_tags})
        elif kind == "relation" and identifier not in relations:
            domain = signature.get("domain", []) if isinstance(signature, dict) else []
            range_ = signature.get("range", []) if isinstance(signature, dict) else []
            if not domain or not range_ or not all(value in classes for value in domain + range_):
                raise ValueError(f"Ontology update {identifier} needs registered domain and range classes.")
            catalog["relations"].append({"id": identifier, "label": candidate["label"], "domain": domain, "range": range_, "literal": False, "constraint": "lightweight pending proposal published by user", "view_tags": view_tags})
        elif kind == "attribute" and identifier not in attributes:
            domain = signature.get("domain", []) if isinstance(signature, dict) else []
            if not domain or not all(value in classes for value in domain):
                raise ValueError(f"Ontology update {identifier} needs registered subject classes.")
            catalog["attributes"].append({"id": identifier, "label": candidate["label"], "domain": domain, "range": [signature.get("range", "ValueEntity")], "datatype": signature.get("datatype", "string"), "unit": signature.get("unit", ""), "literal": True, "view_tags": view_tags})
        elif kind == "vocabulary_alias":
            canonical = signature.get("canonical", candidate["label"]) if isinstance(signature, dict) else candidate["label"]
            mapped = signature.get("mapped_class") if isinstance(signature, dict) else None
            mapped_attribute = signature.get("mapped_attribute") if isinstance(signature, dict) else None
            if mapped and mapped not in classes or mapped_attribute and mapped_attribute not in attributes:
                raise ValueError(f"Vocabulary alias {identifier} points to an unregistered ontology ID.")
            catalog["vocabulary_entries"].append({"canonical": canonical, "aliases": [candidate["label"]], **({"mapped_class": mapped} if mapped else {}), **({"mapped_attribute": mapped_attribute} if mapped_attribute else {})})
        elif kind == "constraint":
            target_id = signature.get("target_id", signature.get("relation", signature.get("attribute", ""))) if isinstance(signature, dict) else ""
            expression = signature.get("expression", signature.get("rule", "")) if isinstance(signature, dict) else ""
            if target_id not in relations | attributes or not str(expression).strip():
                raise ValueError(f"Constraint {identifier} needs a registered relation or attribute target and an explicit rule.")
            catalog["constraints"].append({"id": identifier, "label": candidate["label"], "target_id": target_id,
                                           "expression": str(expression).strip(), "view_tags": view_tags})
        else:
            continue
        published.append(identifier)
        classes, relations, attributes = _classes(data), _relation_specs(data), _attribute_specs(data)
    if published:
        catalog["version"] = f"{catalog.get('version', 'ontology')}-ingestion-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    return published


def publish_draft(data_path: Path, draft_id: str, *, entity_ids: list[str] | None = None,
                  relation_ids: list[str] | None = None, attribute_ids: list[str] | None = None,
                  ontology_update_ids: list[str] | None = None,
                  ontology_update_view_tags: dict[str, list[str]] | None = None) -> dict:
    draft = load_draft(draft_id)
    if draft.get("status") == "published":
        return draft["publication"]
    data = json.loads(data_path.read_text(encoding="utf-8"))
    base_ontology_version = data.get("ontology_catalog", {}).get("version", data.get("version", "unknown"))
    if refresh_draft_against_ontology(data, draft):
        save_draft(draft)
    selected_entities = _selected(draft["ontology_candidates"], entity_ids)
    selected_relations = _selected(draft["relation_candidates"], relation_ids)
    selected_attributes = _selected(draft.get("attribute_candidates", []), attribute_ids)
    selected_updates = _selected(draft.get("ontology_update_candidates", []), ontology_update_ids)
    selected_updates = [
        {
            **item,
            "view_tags": _normalise_view_tags(
                (ontology_update_view_tags or {}).get(item["candidate_id"], item.get("suggested_view_tags", [])),
                kind=item.get("kind", ""), label=item.get("label", ""), signature=item.get("parent_or_signature"),
            ),
        }
        for item in selected_updates
    ]
    selected_time_bindings = {
        (str(item.get("subject", "")).casefold(), str(item.get("time_anchor", "")))
        for item in selected_attributes
        if item.get("validation", {}).get("status") == "validated" and item.get("time_anchor")
    }
    missing_time_bindings = [
        item for item in draft.get("temporal_requirements", [])
        if (item["entity"].casefold(), item["time_anchor"]) not in selected_time_bindings
    ]
    if missing_time_bindings:
        details = "; ".join(f"{item['entity']} at {item['time_anchor']}" for item in missing_time_bindings[:4])
        raise ValueError(f"Publish requires an ontology-aligned, time-bound attribute for each explicit operation record: {details}.")
    published_updates = _publish_ontology_updates(data, selected_updates)
    published_classes = _classes(data)
    for candidate in selected_entities:
        if candidate["suggested_class"] not in published_classes:
            raise ValueError(f"{candidate['label']} is not aligned to the published ontology version; select a compatible ontology update first.")
    labels_to_nodes = {item["label"]: item for item in data["entities"]}
    node_number = _next_node_number(data)
    accepted_nodes: dict[str, str] = {}
    new_nodes = []
    for candidate in selected_entities:
        label = candidate["label"]
        existing = labels_to_nodes.get(label)
        if existing:
            accepted_nodes[label] = existing["id"]
            continue
        node_id = f"N_{node_number:04d}"; node_number += 1
        node = {"id": node_id, "label": label, "kind": "Entity", "source": "", "description": f"Published from ingestion draft {draft_id[:8]}", "properties": [{"class": candidate["suggested_class"], "ontology_version": data["ontology_catalog"]["version"]}], "in_degree": 0, "out_degree": 0, "degree": 0}
        data["entities"].append(node); labels_to_nodes[label] = node; accepted_nodes[label] = node_id; new_nodes.append(node_id)
    for candidate in draft["ontology_candidates"]:
        if candidate["label"] in labels_to_nodes:
            accepted_nodes.setdefault(candidate["label"], labels_to_nodes[candidate["label"]]["id"])

    doc_id = _next_document_id(data)
    filename = draft["document"]["source_filename"]
    if not filename.endswith((".md", ".txt")):
        filename += ".md"
    triple_number, relation_number = _next_triple_number(data), max((int(x["id"]) for x in data.get("relations", []) if isinstance(x.get("id"), int)), default=0) + 1
    existing_relation_keys = {(x["source"], x["property"], x["target"]) for x in data.get("relations", [])}
    chunk_relations, new_relations, duplicate_relations = [], [], []
    for candidate in selected_relations:
        source, target = accepted_nodes.get(candidate["subject"]), accepted_nodes.get(candidate["object"])
        if not source or not target:
            continue
        spec = _relation_specs(data).get(candidate["predicate"])
        source_node, target_node = labels_to_nodes.get(candidate["subject"]), labels_to_nodes.get(candidate["object"])
        if not spec or not source_node or not target_node or not _is_instance_of(data, _class_of_entity(source_node), spec.get("domain", [])) or not _is_instance_of(data, _class_of_entity(target_node), spec.get("range", [])):
            raise ValueError(f"Relation {candidate['candidate_id']} does not match the current published ontology signature.")
        key = (source, candidate["predicate"], target)
        if key in existing_relation_keys:
            duplicate_relations.append(candidate["candidate_id"])
            continue
        triple_id = f"T{triple_number:04d}"; triple_number += 1
        edge = {"id": relation_number, "triple_id": triple_id, "source": source, "target": target, "property": candidate["predicate"], "label": candidate["predicate_label"], "source_title": filename, "chunk_index": 1, "confidence": 0.9, "evidence_text": candidate["source_excerpt"], "evidence": filename, "stage": 0}
        data["relations"].append(edge); chunk_relations.append(relation_number); new_relations.append(edge); relation_number += 1
        data["triple_records"].append({"triple_id": triple_id, "subject": candidate["subject"], "predicate": candidate["predicate"], "object": candidate["object"], "object_type": "entity", "source_document": filename, "evidence": candidate["source_excerpt"], "evidence_locator": f"{doc_id}: uploaded source record", "confidence": 0.9, "extraction_rule": f"ingestion-draft-{draft_id[:8]}"})
    attribute_specs = _attribute_specs(data)
    existing_attribute_keys = {(row.get("subject"), row.get("predicate"), str(row.get("object"))) for row in data.get("triple_records", [])}
    new_attributes, duplicate_attributes = [], []
    for candidate in selected_attributes:
        spec = attribute_specs.get(candidate["attribute"])
        subject = candidate["subject"]
        subject_node = labels_to_nodes.get(subject)
        if not spec or not subject_node or not _is_instance_of(data, _class_of_entity(subject_node), spec.get("domain", [])):
            raise ValueError(f"Attribute {candidate['candidate_id']} does not match the current published ontology signature.")
        key = (subject, candidate["attribute"], str(candidate["value"]))
        if key in existing_attribute_keys:
            duplicate_attributes.append(candidate["candidate_id"])
            continue
        triple_id = f"T{triple_number:04d}"; triple_number += 1
        record = {"triple_id": triple_id, "subject": subject, "predicate": candidate["attribute"], "object": str(candidate["value"]),
                  "object_type": candidate.get("object_type", "literal"), "source_document": filename, "evidence": candidate["source_excerpt"],
                  "evidence_locator": f"{doc_id}: uploaded source record", "confidence": 0.9, "extraction_rule": f"ingestion-draft-{draft_id[:8]}",
                  "unit": candidate.get("unit", spec.get("unit", "")), "time_anchor": candidate.get("time_anchor", ""),
                  "time_binding": candidate.get("time_binding", "not_applicable"), "ontology_version": data["ontology_catalog"]["version"]}
        data["triple_records"].append(record); new_attributes.append(record); existing_attribute_keys.add(key)
    mention_nodes = list(dict.fromkeys(accepted_nodes[x["label"]] for x in draft["ontology_candidates"] if x["label"] in accepted_nodes))
    data["documents"].append({"id": doc_id, "title": draft["document"]["title"], "type": draft["document"]["type"], "date": datetime.now().date().isoformat(), "source_filename": filename, "revision": "ingestion-v2", "ontology_version": data["ontology_catalog"]["version"], "chunks": [{"id": f"{doc_id}-C1", "text": draft["document"]["text"], "entities": mention_nodes, "relations": chunk_relations}]})
    # Update only affected degree counts.
    for edge in new_relations:
        for node_id, direction in ((edge["source"], "out_degree"), (edge["target"], "in_degree")):
            node = next(item for item in data["entities"] if item["id"] == node_id)
            node[direction] = int(node.get(direction, 0)) + 1
            node["degree"] = int(node.get("in_degree", 0)) + int(node.get("out_degree", 0))
    backup_dir = data_path.parent / "backups"; backup_dir.mkdir(exist_ok=True)
    backup_path = backup_dir / f"demo10-before-ingestion-{draft_id[:8]}.json"
    if not backup_path.exists():
        backup_path.write_text(data_path.read_text(encoding="utf-8"), encoding="utf-8")
    data_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    DELTA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        backup_reference = str(backup_path.relative_to(ROOT))
    except ValueError:
        backup_reference = str(backup_path)
    delta = {
        "version": f"ingestion-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        "draft_id": draft_id,
        "published_at": _now(),
        "document_id": doc_id,
        "source_filename": filename,
        "ontology_version": data["ontology_catalog"]["version"],
        "published_ontology_update_ids": published_updates,
        "new_entity_ids": new_nodes,
        "new_relation_ids": [x["id"] for x in new_relations],
        "new_attribute_triple_ids": [x["triple_id"] for x in new_attributes],
        "duplicate_relation_candidates": duplicate_relations,
        "duplicate_attribute_candidates": duplicate_attributes,
        "backup": backup_reference,
        "ontology_evolution": {
            "protocol": "quarantined proposal -> signature validation -> reviewer selection -> publication revalidation -> versioned delta",
            "base_ontology_version": base_ontology_version,
            "published_ontology_version": data["ontology_catalog"]["version"],
            "published_schema_delta": [
                {
                    "id": item["proposed_id"],
                    "kind": item["kind"],
                    "label": item["label"],
                    "signature": item.get("parent_or_signature"),
                    "view_tags": item.get("view_tags", []),
                    "evidence": item.get("evidence", ""),
                }
                for item in selected_updates
                if item["proposed_id"] in published_updates
            ],
        },
    }
    delta_path = DELTA_DIR / f"{delta['version']}-{draft_id[:8]}.json"
    delta_path.write_text(json.dumps(delta, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        delta_reference = str(delta_path.relative_to(ROOT))
    except ValueError:
        delta_reference = str(delta_path)
    publication = {**delta, "delta_path": delta_reference, "published_entity_mentions": len(mention_nodes), "published_relation_count": len(new_relations), "published_attribute_count": len(new_attributes)}
    draft["status"] = "published"; draft["publication"] = publication
    (DRAFT_DIR / f"{draft_id}.json").write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    return publication


# ---------------------------------------------------------------------------
# Corpus-global ontology bootstrap
# ---------------------------------------------------------------------------

def _bootstrap_identifier(label: str, *, prefix: str) -> str:
    """Create a stable, conservative identifier from a proposed label."""
    compact = re.sub(r"[^A-Za-z0-9]+", " ", str(label)).strip()
    parts = [part[:1].upper() + part[1:] for part in compact.split() if part]
    value = "".join(parts) or prefix.title()
    if value[0].isdigit():
        value = prefix.title() + value
    return value[:72]


def _bootstrap_documents(data: dict, document_ids: list[str] | None) -> tuple[list[dict], dict[str, str]]:
    allowed = set(document_ids or [row.get("id") for row in data.get("documents", [])])
    rows, text_by_id = [], {}
    for document in data.get("documents", []):
        document_id = document.get("id")
        if document_id not in allowed:
            continue
        text = "\n".join(str(chunk.get("text", "")) for chunk in document.get("chunks", []))
        if not text.strip():
            continue
        text_by_id[document_id] = text
        rows.append({
            "id": document_id,
            "title": document.get("title", document_id),
            "type": document.get("type", ""),
            "text": text,
            "fingerprint": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        })
    if not rows:
        raise ValueError("Select at least one source document containing text for ontology bootstrap.")
    return rows, text_by_id


def _normalise_evidence_text(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip()).casefold()


def _bootstrap_evidence(raw: Any, text_by_id: dict[str, str]) -> tuple[list[dict], list[str]]:
    """Keep only source-grounded evidence snippets for a schema candidate."""
    evidence, errors, seen = [], [], set()
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            errors.append("evidence entry is not an object")
            continue
        document_id = str(item.get("document_id", "")).strip()
        excerpt = str(item.get("excerpt", item.get("evidence", ""))).strip()
        normalised = _normalise_evidence_text(excerpt)
        source = _normalise_evidence_text(text_by_id.get(document_id, ""))
        if document_id not in text_by_id:
            errors.append(f"unknown document {document_id}")
            continue
        if len(normalised) < 12 or normalised not in source:
            errors.append(f"unverifiable excerpt in {document_id}")
            continue
        key = (document_id, normalised)
        if key not in seen:
            seen.add(key)
            evidence.append({"document_id": document_id, "excerpt": excerpt})
    return evidence, errors


def _bootstrap_validation(status: str, reason: str) -> dict:
    return {"status": status, "reason": reason}


def _bootstrap_candidate(candidate_id: str, kind: str, label: str, signature: dict, evidence: list[dict], errors: list[str], view_tags: Any) -> dict:
    label = str(label or "").strip()
    candidate = {
        "candidate_id": candidate_id,
        "kind": kind,
        "label": label,
        "proposed_id": _bootstrap_identifier(label, prefix=kind),
        "parent_or_signature": signature,
        "evidence": evidence,
        "suggested_view_tags": _normalise_view_tags(view_tags, kind=kind, label=label, signature=signature),
    }
    if not label:
        candidate["validation"] = _bootstrap_validation("review_required", "A label is required.")
    elif not evidence:
        candidate["validation"] = _bootstrap_validation("review_required", "At least one exact source excerpt is required.")
    elif errors:
        candidate["validation"] = _bootstrap_validation("review_required", "; ".join(errors[:3]))
    else:
        candidate["validation"] = _bootstrap_validation("validated", f"{len(evidence)} grounded excerpt(s) from {len({item['document_id'] for item in evidence})} document(s).")
    return candidate


def _deduplicate_bootstrap_candidates(items: list[dict]) -> list[dict]:
    merged: dict[tuple[str, str], dict] = {}
    for item in items:
        key = (item["kind"], item["proposed_id"].casefold())
        if key not in merged:
            merged[key] = item
            continue
        target = merged[key]
        seen = {(row["document_id"], _normalise_evidence_text(row["excerpt"])) for row in target.get("evidence", [])}
        for row in item.get("evidence", []):
            row_key = (row["document_id"], _normalise_evidence_text(row["excerpt"]))
            if row_key not in seen:
                target["evidence"].append(row)
                seen.add(row_key)
        if target["validation"]["status"] != "validated" and item["validation"]["status"] == "validated":
            target["validation"] = item["validation"]
    return sorted(merged.values(), key=lambda row: (row["kind"], row["label"].casefold()))


def _revalidate_bootstrap_draft(data: dict, draft: dict) -> None:
    _, source_text = _bootstrap_documents(data, draft["source_document_ids"])
    candidates = draft.get("candidates", [])
    reference_schema = draft.get("protocol", {}).get("reference_schema", [])
    reference_classes = {str(row.get("proposed_id", row.get("id", ""))).strip() for row in reference_schema if row.get("kind") in {"entity_class", "atomic_class", "defined_class"}}
    reference_relations = {str(row.get("proposed_id", row.get("id", ""))).strip() for row in reference_schema if row.get("kind") == "relation"}
    reference_attributes = {str(row.get("proposed_id", row.get("id", ""))).strip() for row in reference_schema if row.get("kind") == "attribute"}
    reference_relation_specs = {str(row.get("proposed_id", row.get("id", ""))).strip(): (row.get("parent_or_signature") or row.get("signature") or {}) for row in reference_schema if row.get("kind") == "relation"}
    reference_attribute_specs = {str(row.get("proposed_id", row.get("id", ""))).strip(): (row.get("parent_or_signature") or row.get("signature") or {}) for row in reference_schema if row.get("kind") == "attribute"}
    class_ids = BOOTSTRAP_META_IDS | reference_classes | {row["proposed_id"] for row in candidates if row.get("kind") in {"entity_class", "defined_class"} and row.get("label")}
    relation_ids = reference_relations | {row["proposed_id"] for row in candidates if row.get("kind") == "relation" and row.get("label")}
    attribute_ids = reference_attributes | {row["proposed_id"] for row in candidates if row.get("kind") == "attribute" and row.get("label")}
    initial_bootstrap = draft.get("protocol", {}).get("mode", "").endswith("bootstrap")
    for candidate in candidates:
        signature = candidate.get("parent_or_signature") or {}
        evidence, evidence_errors = _bootstrap_evidence(candidate.get("evidence", []), source_text)
        candidate["evidence"] = evidence
        errors = list(evidence_errors)
        kind = candidate.get("kind")
        if kind == "entity_class":
            parent = str(signature.get("parent", "")) if isinstance(signature, dict) else ""
            if initial_bootstrap and parent not in BOOTSTRAP_META_IDS:
                errors.append("Initial classes must attach to a domain-neutral meta class.")
            elif not initial_bootstrap and parent not in class_ids:
                errors.append("An evolution class must attach to an existing or proposed class.")
        elif kind == "defined_class":
            base_class = str(signature.get("base_class", signature.get("parent", ""))) if isinstance(signature, dict) else ""
            definition = str(signature.get("definition", "")) if isinstance(signature, dict) else ""
            if base_class not in class_ids:
                errors.append("A defined class must name a registered or proposed base class.")
            if not definition:
                errors.append("A defined class requires an explicit definition.")
        elif kind == "relation":
            domains = signature.get("domain", []) if isinstance(signature, dict) else []
            ranges = signature.get("range", []) if isinstance(signature, dict) else []
            if not domains or not ranges or not all(value in class_ids for value in domains + ranges):
                errors.append("Relation domain and range must resolve to bootstrap or meta classes.")
        elif kind == "attribute":
            domains = signature.get("domain", []) if isinstance(signature, dict) else []
            datatype = signature.get("datatype", "") if isinstance(signature, dict) else ""
            if not domains or not all(value in class_ids for value in domains) or datatype not in {"string", "decimal", "integer", "dateTime", "boolean"}:
                errors.append("Attribute domain and datatype must be valid.")
        elif kind == "vocabulary_alias":
            canonical = str(signature.get("canonical", "")) if isinstance(signature, dict) else ""
            mapped_class = str(signature.get("mapped_class", "")) if isinstance(signature, dict) else ""
            mapped_attribute = str(signature.get("mapped_attribute", "")) if isinstance(signature, dict) else ""
            if not canonical or not (mapped_class or mapped_attribute):
                errors.append("An alias must name a canonical concept.")
        elif kind == "constraint":
            expression = str(signature.get("expression", signature.get("rule", ""))) if isinstance(signature, dict) else ""
            target_id = str(signature.get("target_id", signature.get("relation", signature.get("attribute", "")))) if isinstance(signature, dict) else ""
            if not expression or not target_id:
                errors.append("A constraint requires a target relation or attribute and an explicit rule.")
            elif target_id not in relation_ids | attribute_ids:
                errors.append("A constraint target must resolve to a proposed or registered relation or attribute.")
        elif kind == "instance_triple":
            subject = str(signature.get("subject", "")).strip() if isinstance(signature, dict) else ""
            obj = str(signature.get("object", "")).strip() if isinstance(signature, dict) else ""
            predicate = str(signature.get("predicate", "")).strip() if isinstance(signature, dict) else ""
            subject_class = str(signature.get("subject_class", "")).strip() if isinstance(signature, dict) else ""
            object_class = str(signature.get("object_class", "")).strip() if isinstance(signature, dict) else ""
            if not subject or not obj:
                errors.append("An instance triple requires stated subject and object entities.")
            if predicate not in relation_ids:
                errors.append("An instance triple predicate must resolve to a proposed relation.")
            if subject_class not in class_ids or object_class not in class_ids:
                errors.append("Instance entity classes must resolve to bootstrap or meta classes.")
            relation = next((row for row in candidates if row.get("kind") == "relation" and row.get("proposed_id") == predicate), None)
            relation_signature = (relation.get("parent_or_signature") or {}) if relation else reference_relation_specs.get(predicate, {})
            if relation_signature:
                if subject_class not in relation_signature.get("domain", []) or object_class not in relation_signature.get("range", []):
                    errors.append("Instance triple classes do not match the relation signature.")
        elif kind == "attribute_fact":
            subject = str(signature.get("subject", "")).strip() if isinstance(signature, dict) else ""
            value = str(signature.get("value", "")).strip() if isinstance(signature, dict) else ""
            attribute = str(signature.get("attribute", "")).strip() if isinstance(signature, dict) else ""
            subject_class = str(signature.get("subject_class", "")).strip() if isinstance(signature, dict) else ""
            if not subject or not value:
                errors.append("An attribute fact requires a stated subject and literal value.")
            if attribute not in attribute_ids:
                errors.append("An attribute fact must resolve to a proposed attribute.")
            if subject_class not in class_ids:
                errors.append("Attribute-fact subject class must resolve to bootstrap or meta classes.")
            attribute_spec = next((row for row in candidates if row.get("kind") == "attribute" and row.get("proposed_id") == attribute), None)
            attribute_signature = (attribute_spec.get("parent_or_signature") or {}) if attribute_spec else reference_attribute_specs.get(attribute, {})
            if attribute_signature and subject_class not in attribute_signature.get("domain", []):
                errors.append("Attribute-fact class does not match the attribute signature.")
        else:
            errors.append("Unsupported bootstrap candidate kind.")
        candidate["validation"] = _bootstrap_validation(
            "validated" if candidate.get("label") and evidence and not errors else "review_required",
            f"{len(evidence)} grounded excerpt(s) from {len({item['document_id'] for item in evidence})} document(s)." if candidate.get("label") and evidence and not errors else "; ".join(errors[:3]) or "A label and evidence are required.",
        )

    # Fact-backed admission: a schema declaration is never a free-standing
    # LLM suggestion.  It must be needed by an evidence-validated fact from
    # the same source document.  This single rule applies equally to initial
    # construction and later evolution, including vocabulary and constraints.
    facts = [row for row in candidates if row.get("kind") in {"instance_triple", "attribute_fact"}
             and row.get("validation", {}).get("status") == "validated"]
    label_to_id = {str(row.get("label", "")).casefold(): str(row.get("proposed_id", ""))
                   for row in [*reference_schema, *candidates] if row.get("label") and row.get("proposed_id", row.get("id"))}

    def fact_signature(row: dict) -> dict:
        return row.get("parent_or_signature") or row.get("signature") or {}

    def fact_documents(row: dict) -> set[str]:
        return {str(item.get("document_id", "")) for item in row.get("evidence", []) if item.get("document_id")}

    def target_identifier(value: Any) -> str:
        raw = str(value or "").strip()
        return label_to_id.get(raw.casefold(), raw)

    for candidate in candidates:
        kind = candidate.get("kind")
        if kind not in {"entity_class", "defined_class", "relation", "attribute", "vocabulary_alias", "constraint"}:
            continue
        signature = candidate.get("parent_or_signature") or {}
        identifier = str(candidate.get("proposed_id", ""))
        supporting: list[dict] = []
        if kind in {"entity_class", "defined_class"}:
            supporting = [fact for fact in facts if identifier in {
                str(fact_signature(fact).get("subject_class", "")),
                str(fact_signature(fact).get("object_class", "")),
            }]
        elif kind == "relation":
            supporting = [fact for fact in facts if fact.get("kind") == "instance_triple"
                          and str(fact_signature(fact).get("predicate", "")) == identifier]
        elif kind == "attribute":
            supporting = [fact for fact in facts if fact.get("kind") == "attribute_fact"
                          and str(fact_signature(fact).get("attribute", "")) == identifier]
        elif kind == "vocabulary_alias":
            mapped = target_identifier(signature.get("mapped_class") or signature.get("mapped_attribute") or signature.get("canonical"))
            alias = str(candidate.get("label", "")).casefold()
            for fact in facts:
                fact_sig = fact_signature(fact)
                uses_target = mapped in {
                    str(fact_sig.get("subject_class", "")), str(fact_sig.get("object_class", "")),
                    str(fact_sig.get("predicate", "")), str(fact_sig.get("attribute", "")),
                }
                fact_text = " ".join([str(fact.get("label", "")), json.dumps(fact_sig, ensure_ascii=False),
                                      " ".join(str(item.get("excerpt", "")) for item in fact.get("evidence", []))]).casefold()
                if uses_target and alias and alias in fact_text:
                    supporting.append(fact)
        elif kind == "constraint":
            target = target_identifier(signature.get("target_id") or signature.get("relation") or signature.get("attribute"))
            supporting = [fact for fact in facts if target in {
                str(fact_signature(fact).get("predicate", "")), str(fact_signature(fact).get("attribute", "")),
            }]
        candidate["supported_fact_ids"] = [row.get("candidate_id") for row in supporting]
        candidate_docs = fact_documents(candidate)
        shared = [fact for fact in supporting if candidate_docs & fact_documents(fact)]
        if not supporting:
            candidate["validation"] = _bootstrap_validation("review_required", "No validated extracted fact requires this ontology candidate.")
        elif not shared:
            candidate["validation"] = _bootstrap_validation("review_required", "No supporting extracted fact shares this candidate's source evidence.")
        elif candidate.get("validation", {}).get("status") == "validated":
            candidate["validation"] = _bootstrap_validation("validated", f"Fact-backed by {len(shared)} evidence-aligned extracted fact(s).")
    draft["summary"] = {
        "candidate_count": len(candidates),
        "validated_count": sum(1 for row in candidates if row.get("validation", {}).get("status") == "validated"),
        "review_required_count": sum(1 for row in candidates if row.get("validation", {}).get("status") != "validated"),
    }


def _require_fact_backed_selection(selected: list[dict]) -> None:
    """Reject publishing a schema-only slice of a reviewed construction run."""
    selected_ids = {str(row.get("candidate_id", "")) for row in selected}
    schema_kinds = {"entity_class", "defined_class", "relation", "attribute", "vocabulary_alias", "constraint"}
    unsupported = [row.get("candidate_id", "") for row in selected if row.get("kind") in schema_kinds
                   and not (set(row.get("supported_fact_ids", [])) & selected_ids)]
    if unsupported:
        raise ValueError("Select the extracted fact(s) supporting every ontology update: " + ", ".join(unsupported[:8]))


def create_bootstrap_draft(data: dict, *, document_ids: list[str] | None, llm_proposal: str,
                           proposal_engine: str = "LLM", scope_mode: str = "corpus_global_bootstrap",
                           reference_schema: list[dict] | None = None) -> dict:
    """Build a cold-start ontology draft without consulting a domain catalogue.

    The published catalogue is intentionally not used to suggest classes or
    predicates here.  It is consulted only at publication time to calculate a
    safe schema delta, so cold-start construction and later evolution share
    the same validation and versioning protocol.
    """
    documents, text_by_id = _bootstrap_documents(data, document_ids)
    try:
        parsed = json.loads(re.sub(r"^\s*```(?:json)?|```\s*$", "", llm_proposal.strip(), flags=re.I | re.M))
    except (AttributeError, json.JSONDecodeError) as exc:
        raise ValueError("Bootstrap proposal must be valid JSON.") from exc
    if not isinstance(parsed, dict):
        raise ValueError("Bootstrap proposal must be a JSON object.")
    candidates: list[dict] = []
    reference_schema = [row for row in (reference_schema or []) if isinstance(row, dict)]
    class_by_label: dict[str, str] = {
        str(row.get("label", "")).casefold(): str(row.get("proposed_id", row.get("id", ""))).strip()
        for row in reference_schema if row.get("kind") in {"entity_class", "atomic_class", "defined_class"} and row.get("label")
    }
    for index, item in enumerate(parsed.get("classes", [])):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label", "")).strip()
        proposed_id = _bootstrap_identifier(label, prefix="class")
        class_by_label[label.casefold()] = proposed_id
        evidence, errors = _bootstrap_evidence(item.get("evidence", []), text_by_id)
        candidate = _bootstrap_candidate(f"bootstrap-class-{index + 1}", "entity_class", label,
            {"parent": str(item.get("parent", "Entity")).strip() or "Entity"}, evidence, errors, item.get("view_tags", []))
        candidate["proposed_id"] = proposed_id
        candidates.append(candidate)

    for index, item in enumerate(parsed.get("defined_classes", [])):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label", "")).strip()
        proposed_id = _bootstrap_identifier(label, prefix="defined")
        class_by_label[label.casefold()] = proposed_id
        evidence, errors = _bootstrap_evidence(item.get("evidence", []), text_by_id)
        signature = {
            "base_class": str(item.get("base_class", item.get("parent", ""))).strip(),
            "definition": str(item.get("definition", "")).strip(),
        }
        candidate = _bootstrap_candidate(f"bootstrap-defined-class-{index + 1}", "defined_class", label,
            signature, evidence, errors, item.get("view_tags", []))
        candidate["proposed_id"] = proposed_id
        candidates.append(candidate)

    def resolve_class(value: Any) -> str:
        text = str(value or "").strip()
        return class_by_label.get(text.casefold(), text)

    relation_by_label: dict[str, str] = {
        str(row.get("label", "")).casefold(): str(row.get("proposed_id", row.get("id", ""))).strip()
        for row in reference_schema if row.get("kind") == "relation" and row.get("label")
    }
    for index, item in enumerate(parsed.get("relations", [])):
        if not isinstance(item, dict):
            continue
        evidence, errors = _bootstrap_evidence(item.get("evidence", []), text_by_id)
        signature = {
            "domain": [resolve_class(value) for value in item.get("domain", []) if str(value).strip()],
            "range": [resolve_class(value) for value in item.get("range", []) if str(value).strip()],
        }
        candidate = _bootstrap_candidate(f"bootstrap-relation-{index + 1}", "relation", item.get("label", ""), signature, evidence, errors, item.get("view_tags", []))
        candidates.append(candidate)
        if candidate["label"]:
            relation_by_label[candidate["label"].casefold()] = candidate["proposed_id"]
    attribute_by_label: dict[str, str] = {
        str(row.get("label", "")).casefold(): str(row.get("proposed_id", row.get("id", ""))).strip()
        for row in reference_schema if row.get("kind") == "attribute" and row.get("label")
    }
    for index, item in enumerate(parsed.get("attributes", [])):
        if not isinstance(item, dict):
            continue
        evidence, errors = _bootstrap_evidence(item.get("evidence", []), text_by_id)
        signature = {
            "domain": [resolve_class(value) for value in item.get("domain", []) if str(value).strip()],
            "datatype": str(item.get("datatype", "string")),
            "unit": str(item.get("unit", "")),
        }
        candidate = _bootstrap_candidate(f"bootstrap-attribute-{index + 1}", "attribute", item.get("label", ""), signature, evidence, errors, item.get("view_tags", []))
        candidates.append(candidate)
        if candidate["label"]:
            attribute_by_label[candidate["label"].casefold()] = candidate["proposed_id"]
    for index, item in enumerate(parsed.get("aliases", [])):
        if not isinstance(item, dict):
            continue
        evidence, errors = _bootstrap_evidence(item.get("evidence", []), text_by_id)
        canonical = str(item.get("canonical", "")).strip()
        mapped_class = resolve_class(item.get("mapped_class", canonical))
        mapped_attribute = str(item.get("mapped_attribute", "")).strip()
        signature = {"canonical": canonical, **({"mapped_class": mapped_class} if mapped_class else {}), **({"mapped_attribute": mapped_attribute} if mapped_attribute else {})}
        candidates.append(_bootstrap_candidate(f"bootstrap-alias-{index + 1}", "vocabulary_alias", item.get("alias", item.get("label", "")), signature, evidence, errors, item.get("view_tags", [])))

    def resolve_relation(value: Any) -> str:
        text = str(value or "").strip()
        return relation_by_label.get(text.casefold(), text)

    def resolve_attribute(value: Any) -> str:
        text = str(value or "").strip()
        return attribute_by_label.get(text.casefold(), text)

    for index, item in enumerate(parsed.get("triples", [])):
        if not isinstance(item, dict):
            continue
        subject, predicate, obj = (str(item.get(key, "")).strip() for key in ("subject", "predicate", "object"))
        evidence, errors = _bootstrap_evidence(item.get("evidence", []), text_by_id)
        signature = {
            "subject": subject,
            "subject_class": resolve_class(item.get("subject_class", "")),
            "predicate": resolve_relation(predicate),
            "predicate_label": predicate,
            "object": obj,
            "object_class": resolve_class(item.get("object_class", "")),
        }
        candidates.append(_bootstrap_candidate(
            f"bootstrap-triple-{index + 1}", "instance_triple", f"{subject} — {predicate} → {obj}",
            signature, evidence, errors, item.get("view_tags", ["evidence"])
        ))
    for index, item in enumerate(parsed.get("attribute_facts", [])):
        if not isinstance(item, dict):
            continue
        subject, attribute, value = (str(item.get(key, "")).strip() for key in ("subject", "attribute", "value"))
        evidence, errors = _bootstrap_evidence(item.get("evidence", []), text_by_id)
        signature = {
            "subject": subject,
            "subject_class": resolve_class(item.get("subject_class", "")),
            "attribute": resolve_attribute(attribute),
            "attribute_label": attribute,
            "value": value,
        }
        candidates.append(_bootstrap_candidate(
            f"bootstrap-attribute-fact-{index + 1}", "attribute_fact", f"{subject} — {attribute} → {value}",
            signature, evidence, errors, item.get("view_tags", ["evidence"])
        ))
    for index, item in enumerate(parsed.get("constraints", [])):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label", "")).strip()
        raw_target = str(item.get("relation", item.get("attribute", item.get("target_id", "")))).strip()
        target = relation_by_label.get(raw_target.casefold()) or attribute_by_label.get(raw_target.casefold()) or raw_target
        evidence, errors = _bootstrap_evidence(item.get("evidence", []), text_by_id)
        signature = {
            "target_id": target,
            "expression": str(item.get("expression", item.get("rule", ""))).strip(),
        }
        candidates.append(_bootstrap_candidate(f"bootstrap-constraint-{index + 1}", "constraint", label,
            signature, evidence, errors, item.get("view_tags", [])))
    draft = {
        "draft_id": uuid.uuid4().hex,
        "created_at": _now(),
        "status": "awaiting_confirmation",
        "proposal_engine": proposal_engine,
        "protocol": {
            "name": "evidence-gated ontology change protocol",
            "mode": scope_mode,
            "principle": "Bootstrap and evolution use identical evidence, signature validation, reviewer selection, versioned-delta, and invalidation steps.",
            "meta_ontology": BOOTSTRAP_META_CLASSES,
            "reference_schema": reference_schema,
        },
        "source_document_ids": [row["id"] for row in documents],
        "source_fingerprints": {row["id"]: row["fingerprint"] for row in documents},
        "candidates": _deduplicate_bootstrap_candidates(candidates),
        "publication_preview": {"requires_explicit_selection": True, "published_schema_delta": []},
    }
    _revalidate_bootstrap_draft(data, draft)
    BOOTSTRAP_DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    (BOOTSTRAP_DRAFT_DIR / f"{draft['draft_id']}.json").write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    return draft


def load_bootstrap_draft(draft_id: str) -> dict:
    path = BOOTSTRAP_DRAFT_DIR / f"{draft_id}.json"
    if not path.exists():
        raise FileNotFoundError(draft_id)
    return json.loads(path.read_text(encoding="utf-8"))


def save_bootstrap_draft(draft: dict) -> None:
    BOOTSTRAP_DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    (BOOTSTRAP_DRAFT_DIR / f"{draft['draft_id']}.json").write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")


def edit_bootstrap_candidate(data: dict, draft_id: str, candidate_id: str, changes: dict) -> dict:
    draft = load_bootstrap_draft(draft_id)
    if draft.get("status") == "published":
        raise ValueError("Published bootstrap drafts are immutable.")
    candidate = next((row for row in draft.get("candidates", []) if row.get("candidate_id") == candidate_id), None)
    if candidate is None:
        raise ValueError("Bootstrap candidate was not found.")
    allowed = {"label", "parent_or_signature", "suggested_view_tags"}
    for key, value in changes.items():
        if key not in allowed:
            raise ValueError(f"Bootstrap candidate field {key} is not editable.")
        candidate[key] = value
    if "label" in changes:
        candidate["proposed_id"] = _bootstrap_identifier(candidate["label"], prefix=candidate["kind"])
    _revalidate_bootstrap_draft(data, draft)
    save_bootstrap_draft(draft)
    return draft


def _ensure_bootstrap_meta_classes(data: dict) -> list[str]:
    catalog = data.setdefault("ontology_catalog", {})
    catalog.setdefault("atomic_classes", [])
    existing = _classes(data)
    added = []
    if not existing:
        for row in BOOTSTRAP_META_CLASSES:
            catalog["atomic_classes"].append({**row, "view_tags": ["evidence"]})
            added.append(row["id"])
    return added


def _bootstrap_publication_class(data: dict, identifier: str) -> str:
    """Resolve a cold-start meta root into an existing catalogue anchor."""
    classes = _classes(data)
    if identifier in classes:
        return identifier
    preferred = {
        "Entity": "EnvironmentalEntity",
        "Event": "ResponseAction",
        "Location": "SpatialEntity",
        "Organization": "OperatingOrganization",
        "Observation": "Observation",
        "Document": "SourceDocument",
    }
    mapped = preferred.get(identifier)
    if mapped in classes:
        return mapped
    if "EnvironmentalEntity" in classes:
        return "EnvironmentalEntity"
    raise ValueError(f"Bootstrap class reference {identifier} has no published anchor.")


def _bootstrap_publication_updates(data: dict, selected: list[dict]) -> list[dict]:
    """Map only meta roots; preserve discovered IDs and reviewer edits."""
    updates = []
    for candidate in selected:
        update = json.loads(json.dumps(candidate, ensure_ascii=False))
        signature = update.get("parent_or_signature") or {}
        if update.get("kind") == "entity_class":
            signature["parent"] = _bootstrap_publication_class(data, str(signature.get("parent", "Entity")))
        elif update.get("kind") == "defined_class":
            signature["base_class"] = _bootstrap_publication_class(data, str(signature.get("base_class", signature.get("parent", "Entity"))))
        elif update.get("kind") == "relation":
            signature["domain"] = [_bootstrap_publication_class(data, str(value)) for value in signature.get("domain", [])]
            signature["range"] = [_bootstrap_publication_class(data, str(value)) for value in signature.get("range", [])]
        elif update.get("kind") == "attribute":
            signature["domain"] = [_bootstrap_publication_class(data, str(value)) for value in signature.get("domain", [])]
        elif update.get("kind") == "vocabulary_alias" and signature.get("mapped_class"):
            signature["mapped_class"] = _bootstrap_publication_class(data, str(signature["mapped_class"]))
        update["parent_or_signature"] = signature
        updates.append(update)
    return updates


def publish_bootstrap_draft(data_path: Path, draft_id: str, *, candidate_ids: list[str]) -> dict:
    if not candidate_ids:
        raise ValueError("Select at least one validated bootstrap candidate to publish.")
    draft = load_bootstrap_draft(draft_id)
    if draft.get("status") == "published":
        return draft["publication"]
    data = json.loads(data_path.read_text(encoding="utf-8"))
    _revalidate_bootstrap_draft(data, draft)
    selected = [row for row in draft.get("candidates", []) if row.get("candidate_id") in set(candidate_ids)]
    if len(selected) != len(set(candidate_ids)):
        raise ValueError("One or more selected bootstrap candidates no longer exist.")
    invalid = [row["candidate_id"] for row in selected if row.get("validation", {}).get("status") != "validated"]
    if invalid:
        raise ValueError("Only validated bootstrap candidates can be published: " + ", ".join(invalid[:8]))
    _require_fact_backed_selection(selected)
    base_version = data.get("ontology_catalog", {}).get("version", data.get("version", "unknown"))
    seeded_meta = _ensure_bootstrap_meta_classes(data)
    # Publish classes first so relation and attribute signatures resolve under
    # the same validation routine used for ordinary ontology evolution.
    order = {"entity_class": 0, "defined_class": 1, "relation": 2, "attribute": 3, "vocabulary_alias": 4, "constraint": 5}
    selected.sort(key=lambda row: order.get(row.get("kind"), 99))
    published = _publish_ontology_updates(data, _bootstrap_publication_updates(data, selected))
    if not published and not seeded_meta:
        raise ValueError("Selected candidates do not add a new schema declaration.")
    backup_dir = data_path.parent / "backups"; backup_dir.mkdir(exist_ok=True)
    backup_path = backup_dir / f"demo10-before-bootstrap-{draft_id[:8]}.json"
    if not backup_path.exists():
        backup_path.write_text(data_path.read_text(encoding="utf-8"), encoding="utf-8")
    data_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        backup_reference = str(backup_path.relative_to(ROOT))
    except ValueError:
        backup_reference = str(backup_path)
    DELTA_DIR.mkdir(parents=True, exist_ok=True)
    delta = {
        "version": f"ontology-bootstrap-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        "draft_id": draft_id,
        "published_at": _now(),
        "mode": "corpus_global_bootstrap",
        "base_ontology_version": base_version,
        "ontology_version": data["ontology_catalog"].get("version", base_version),
        "seeded_meta_classes": seeded_meta,
        "published_ontology_update_ids": published,
        "source_document_ids": draft.get("source_document_ids", []),
        "source_fingerprints": draft.get("source_fingerprints", {}),
        "backup": backup_reference,
    }
    delta_path = DELTA_DIR / f"{delta['version']}-{draft_id[:8]}.json"
    delta_path.write_text(json.dumps(delta, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        delta_reference = str(delta_path.relative_to(ROOT))
    except ValueError:
        delta_reference = str(delta_path)
    publication = {**delta, "delta_path": delta_reference}
    draft["status"] = "published"
    draft["publication"] = publication
    draft["publication_preview"] = {"requires_explicit_selection": True, "published_schema_delta": published}
    save_bootstrap_draft(draft)
    return publication
