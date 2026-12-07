"""Isolated multi-database corpus-to-ontology construction laboratories.

The running Uni*View demo has a fixed evidence corpus. Ontology construction
experiments use a registry database plus one PostgreSQL database per lab, so a
batch of new documents can be reviewed without changing the demo corpus.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

from sqlalchemy import Column, DateTime, ForeignKey, String, Text, create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import declarative_base, sessionmaker

from src.core.config import settings
from src.services import document_ingestion


REGISTRY_DATABASE = os.getenv("ONTOLOGY_LAB_REGISTRY_DATABASE", "triple_ontology_lab_registry")
LAB_DATABASE_PREFIX = os.getenv("ONTOLOGY_LAB_DATABASE_PREFIX", "triple_ontology_lab_")
RegistryBase = declarative_base()
LabBase = declarative_base()


class OntologyLab(RegistryBase):
    __tablename__ = "ontology_labs"
    id = Column(String(32), primary_key=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, default="")
    database_name = Column(String(63), unique=True, nullable=False)
    status = Column(String(32), default="ready", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class LabDocument(LabBase):
    __tablename__ = "lab_documents"
    id = Column(String(32), primary_key=True)
    source_label = Column(String(255), nullable=False)
    document_type = Column(String(120), default="Source text", nullable=False)
    content = Column(Text, nullable=False)
    content_sha256 = Column(String(64), index=True, nullable=False)
    observed_at = Column(DateTime, nullable=True)
    valid_from = Column(DateTime, nullable=True)
    valid_to = Column(DateTime, nullable=True)
    ingested_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ConstructionRun(LabBase):
    __tablename__ = "construction_runs"
    id = Column(String(32), primary_key=True)
    draft_id = Column(String(32), unique=True, index=True, nullable=False)
    provider = Column(String(80), default="", nullable=False)
    protocol_version = Column(String(80), nullable=False)
    source_manifest_json = Column(Text, nullable=False)
    raw_proposal_json = Column(Text, nullable=False)
    draft_json = Column(Text, nullable=False)
    status = Column(String(32), default="awaiting_confirmation", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class CandidateRecord(LabBase):
    __tablename__ = "construction_candidates"
    id = Column(String(32), primary_key=True)
    run_id = Column(String(32), ForeignKey("construction_runs.id"), index=True, nullable=False)
    candidate_id = Column(String(120), index=True, nullable=False)
    kind = Column(String(40), nullable=False)
    proposed_id = Column(String(120), nullable=False)
    label = Column(String(255), nullable=False)
    status = Column(String(32), default="proposed", nullable=False)
    candidate_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class CandidateEvidence(LabBase):
    __tablename__ = "construction_evidence"
    id = Column(String(32), primary_key=True)
    candidate_row_id = Column(String(32), ForeignKey("construction_candidates.id"), index=True, nullable=False)
    document_id = Column(String(32), nullable=False)
    excerpt = Column(Text, nullable=False)
    excerpt_sha256 = Column(String(64), index=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ReviewEdit(LabBase):
    __tablename__ = "construction_edits"
    id = Column(String(32), primary_key=True)
    run_id = Column(String(32), ForeignKey("construction_runs.id"), index=True, nullable=False)
    candidate_id = Column(String(120), nullable=False)
    editor = Column(String(120), default="interactive_user", nullable=False)
    before_json = Column(Text, nullable=False)
    after_json = Column(Text, nullable=False)
    note = Column(Text, default="", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ExperimentalPublication(LabBase):
    __tablename__ = "experimental_publications"
    id = Column(String(32), primary_key=True)
    run_id = Column(String(32), ForeignKey("construction_runs.id"), index=True, nullable=False)
    version_tag = Column(String(80), unique=True, nullable=False)
    selected_candidate_ids_json = Column(Text, nullable=False)
    schema_snapshot_json = Column(Text, nullable=False)
    status = Column(String(32), default="experimental_published", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _identifier(value: str, *, field: str) -> str:
    value = (value or "").strip().lower()
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", value):
        raise ValueError(f"{field} must be a lowercase PostgreSQL identifier.")
    return value


def _admin_url() -> URL:
    return make_url(settings.postgres_uri).set(database="postgres")


def _url_for(database_name: str) -> URL:
    return make_url(settings.postgres_uri).set(database=_identifier(database_name, field="database name"))


def _create_database_if_needed(database_name: str) -> None:
    database_name = _identifier(database_name, field="database name")
    admin = create_engine(_admin_url(), isolation_level="AUTOCOMMIT", pool_pre_ping=True)
    try:
        with admin.connect() as connection:
            exists = connection.execute(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": database_name}).scalar()
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{database_name}"'))
    finally:
        admin.dispose()


@lru_cache(maxsize=1)
def registry_engine():
    _create_database_if_needed(REGISTRY_DATABASE)
    engine = create_engine(_url_for(REGISTRY_DATABASE), pool_pre_ping=True)
    RegistryBase.metadata.create_all(bind=engine)
    return engine


@lru_cache(maxsize=1)
def registry_session_factory():
    return sessionmaker(autocommit=False, autoflush=False, bind=registry_engine())


@lru_cache(maxsize=64)
def lab_engine(database_name: str):
    database_name = _identifier(database_name, field="database name")
    _create_database_if_needed(database_name)
    engine = create_engine(_url_for(database_name), pool_pre_ping=True)
    LabBase.metadata.create_all(bind=engine)
    return engine


@lru_cache(maxsize=64)
def lab_session_factory(database_name: str):
    return sessionmaker(autocommit=False, autoflush=False, bind=lab_engine(database_name))


def _lab_database_name(requested_name: str | None, lab_id: str) -> str:
    if requested_name:
        requested_name = _identifier(requested_name, field="database_name")
        if not requested_name.startswith(LAB_DATABASE_PREFIX):
            requested_name = LAB_DATABASE_PREFIX + requested_name
    else:
        requested_name = LAB_DATABASE_PREFIX + lab_id[:12]
    return _identifier(requested_name[:63], field="database_name")


def _get_lab(lab_id: str) -> OntologyLab:
    session = registry_session_factory()()
    try:
        row = session.get(OntologyLab, lab_id)
        if row is None:
            raise FileNotFoundError(lab_id)
        session.expunge(row)
        return row
    finally:
        session.close()


def _lab_summary(row: OntologyLab, *, include_counts: bool = True) -> dict:
    result = {"id": row.id, "name": row.name, "description": row.description, "database_name": row.database_name,
              "status": row.status, "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat()}
    if include_counts:
        session = lab_session_factory(row.database_name)()
        try:
            result.update(document_count=session.query(LabDocument).count(), run_count=session.query(ConstructionRun).count(),
                          publication_count=session.query(ExperimentalPublication).count())
        finally:
            session.close()
    return result


def list_labs() -> list[dict]:
    session = registry_session_factory()()
    try:
        rows = session.query(OntologyLab).order_by(OntologyLab.updated_at.desc()).all()
        for row in rows:
            session.expunge(row)
    finally:
        session.close()
    return [_lab_summary(row) for row in rows]


def delete_lab(lab_id: str) -> dict:
    """Remove one isolated business database and its registry record."""
    lab = _get_lab(lab_id)
    database_name = _identifier(lab.database_name, field="database name")
    if not database_name.startswith(LAB_DATABASE_PREFIX):
        raise ValueError("Only isolated business databases can be deleted.")
    deleted = _lab_summary(lab, include_counts=False)

    # Dispose the application's pool before terminating remaining clients.
    engine = lab_engine(database_name)
    engine.dispose()
    lab_session_factory.cache_clear()
    lab_engine.cache_clear()

    admin = create_engine(_admin_url(), isolation_level="AUTOCOMMIT", pool_pre_ping=True)
    try:
        with admin.connect() as connection:
            connection.execute(text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = :name AND pid <> pg_backend_pid()"
            ), {"name": database_name})
            connection.execute(text(f'DROP DATABASE IF EXISTS "{database_name}"'))
    finally:
        admin.dispose()

    registry = registry_session_factory()()
    try:
        row = registry.get(OntologyLab, lab_id)
        if row is None:
            raise FileNotFoundError(lab_id)
        registry.delete(row)
        registry.commit()
    except Exception:
        registry.rollback()
        raise
    finally:
        registry.close()
    return deleted


def _validate_document(item: dict[str, str], index: int) -> tuple[str, str, str]:
    content = str(item.get("text", "")).strip()
    if len(content) < 12:
        raise ValueError(f"Document {index} must contain at least 12 characters.")
    title = str(item.get("title", f"Source {index}")).strip() or f"Source {index}"
    document_type = str(item.get("document_type", "Source text")).strip() or "Source text"
    return title[:255], document_type[:120], content


def _time_value(value: Any, *, field: str) -> datetime | None:
    if value in {None, ""}:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp.") from exc


def _touch_lab(lab_id: str) -> None:
    session = registry_session_factory()()
    try:
        row = session.get(OntologyLab, lab_id)
        if row:
            row.updated_at = _now()
            session.commit()
    finally:
        session.close()


def create_lab(name: str, description: str = "", documents: list[dict[str, str]] | None = None,
               database_name: str | None = None) -> dict:
    name = (name or "").strip()
    if len(name) < 2:
        raise ValueError("Laboratory name must contain at least 2 characters.")
    lab_id = uuid.uuid4().hex
    physical_name = _lab_database_name(database_name, lab_id)
    registry = registry_session_factory()()
    try:
        if registry.query(OntologyLab).filter(OntologyLab.database_name == physical_name).first():
            raise ValueError("That business database name already exists.")
        _create_database_if_needed(physical_name)
        LabBase.metadata.create_all(bind=lab_engine(physical_name))
        registry.add(OntologyLab(id=lab_id, name=name[:255], description=(description or "").strip(),
                                 database_name=physical_name, status="ready", created_at=_now(), updated_at=_now()))
        registry.commit()
    except Exception:
        registry.rollback()
        raise
    finally:
        registry.close()
    if documents:
        add_documents(lab_id, documents)
    return get_lab(lab_id)


def add_documents(lab_id: str, documents: list[dict[str, str]]) -> list[dict]:
    if not documents:
        raise ValueError("Provide at least one source text.")
    lab = _get_lab(lab_id)
    session = lab_session_factory(lab.database_name)()
    output = []
    try:
        for index, item in enumerate(documents, start=1):
            title, document_type, content = _validate_document(item, index)
            observed_at = _time_value(item.get("observed_at"), field="observed_at")
            valid_from = _time_value(item.get("valid_from"), field="valid_from")
            valid_to = _time_value(item.get("valid_to"), field="valid_to")
            if valid_from and valid_to and valid_to < valid_from:
                raise ValueError("valid_to must not be earlier than valid_from.")
            record = LabDocument(id=uuid.uuid4().hex, source_label=title, document_type=document_type, content=content,
                                 content_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(), observed_at=observed_at,
                                 valid_from=valid_from, valid_to=valid_to, ingested_at=_now(), created_at=_now())
            session.add(record)
            output.append({"id": record.id, "title": title, "document_type": document_type, "content_sha256": record.content_sha256,
                           "observed_at": observed_at.isoformat() if observed_at else None,
                           "valid_from": valid_from.isoformat() if valid_from else None,
                           "valid_to": valid_to.isoformat() if valid_to else None})
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    _touch_lab(lab_id)
    return output


def _documents(lab: OntologyLab) -> list[LabDocument]:
    session = lab_session_factory(lab.database_name)()
    try:
        rows = session.query(LabDocument).order_by(LabDocument.created_at, LabDocument.id).all()
        for row in rows:
            session.expunge(row)
        return rows
    finally:
        session.close()


def corpus_data(lab_id: str, document_ids: list[str] | None = None) -> tuple[dict, list[str]]:
    lab = _get_lab(lab_id)
    selected = set(document_ids or [])
    rows = _documents(lab)
    if selected:
        missing = selected - {row.id for row in rows}
        if missing:
            raise ValueError("One or more selected source documents are not in this business database.")
        rows = [row for row in rows if row.id in selected]
    if not rows:
        raise ValueError("The business database has no source texts selected for construction.")
    return ({"title": lab.name, "scope": "isolated business database for ontology construction", "ontology_catalog": {},
             "documents": [{"id": row.id, "title": row.source_label, "type": row.document_type, "revision": row.content_sha256[:16],
                            "temporal_metadata": {"observed_at": row.observed_at.isoformat() if row.observed_at else None,
                                                  "valid_from": row.valid_from.isoformat() if row.valid_from else None,
                                                  "valid_to": row.valid_to.isoformat() if row.valid_to else None,
                                                  "ingested_at": row.ingested_at.isoformat() if row.ingested_at else None},
                            "chunks": [{"id": f"{row.id}-C1", "text": row.content, "entities": [], "relations": []}]} for row in rows]},
            [row.id for row in rows])


def _candidate_status(candidate: dict) -> str:
    return "validated" if candidate.get("validation", {}).get("status") == "validated" else "review_required"


def _merge_delta(existing: list[dict], additions: list[dict]) -> list[dict]:
    """Preserve one database-local published state across reviewed versions."""
    merged: dict[tuple[str, str], dict] = {}
    for item in [*(existing or []), *(additions or [])]:
        if not isinstance(item, dict):
            continue
        key = (str(item.get("kind", "")), str(item.get("proposed_id", item.get("candidate_id", ""))).casefold())
        if key[1]:
            merged[key] = item
    return list(merged.values())


def _replace_candidate_projection(session, run_id: str, draft: dict) -> None:
    rows = session.query(CandidateRecord).filter(CandidateRecord.run_id == run_id).all()
    ids = [row.id for row in rows]
    if ids:
        session.query(CandidateEvidence).filter(CandidateEvidence.candidate_row_id.in_(ids)).delete(synchronize_session=False)
        session.query(CandidateRecord).filter(CandidateRecord.run_id == run_id).delete(synchronize_session=False)
    for candidate in draft.get("candidates", []):
        row = CandidateRecord(id=uuid.uuid4().hex, run_id=run_id, candidate_id=candidate["candidate_id"], kind=candidate["kind"],
                              proposed_id=candidate["proposed_id"], label=candidate["label"], status=_candidate_status(candidate),
                              candidate_json=_json(candidate), created_at=_now(), updated_at=_now())
        session.add(row)
        # There is no ORM relationship between the audit projection rows, so
        # force the candidate insert before evidence rows reference its id.
        session.flush()
        for evidence in candidate.get("evidence", []):
            excerpt = str(evidence.get("excerpt", "")).strip()
            if excerpt:
                session.add(CandidateEvidence(id=uuid.uuid4().hex, candidate_row_id=row.id,
                    document_id=str(evidence.get("document_id", "")), excerpt=excerpt,
                    excerpt_sha256=hashlib.sha256(excerpt.encode("utf-8")).hexdigest(), created_at=_now()))


def record_run(lab_id: str, draft: dict, raw_proposal: str, provider: str) -> dict:
    lab = _get_lab(lab_id)
    session = lab_session_factory(lab.database_name)()
    run_id = None
    try:
        run = ConstructionRun(id=uuid.uuid4().hex, draft_id=draft["draft_id"], provider=(provider or "LLM")[:80],
            protocol_version="evidence-gated-ontology-change-v2-isolated-lab",
            source_manifest_json=_json({"documents": draft.get("source_document_ids", []), "fingerprints": draft.get("source_fingerprints", {})}),
            raw_proposal_json=raw_proposal, draft_json=_json(draft), status="awaiting_confirmation", created_at=_now(), updated_at=_now())
        session.add(run)
        # The projection tables reference the run by a database foreign key.
        session.flush()
        _replace_candidate_projection(session, run.id, draft)
        session.commit()
        run_id = run.id
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    _touch_lab(lab_id)
    return get_run(lab_id, run_id)


def _run(lab: OntologyLab, run_id: str) -> ConstructionRun:
    session = lab_session_factory(lab.database_name)()
    try:
        row = session.get(ConstructionRun, run_id)
        if row is None:
            raise FileNotFoundError(run_id)
        session.expunge(row)
        return row
    finally:
        session.close()


def get_run(lab_id: str, run_id: str) -> dict:
    lab = _get_lab(lab_id)
    run = _run(lab, run_id)
    draft = json.loads(run.draft_json)
    draft.update(lab_id=lab_id, run_id=run.id, provider=run.provider, status=run.status)
    return draft


def update_run(lab_id: str, run_id: str, draft: dict, *, candidate_id: str, before: dict,
               editor: str = "interactive_user", note: str = "") -> dict:
    lab = _get_lab(lab_id)
    session = lab_session_factory(lab.database_name)()
    try:
        run = session.get(ConstructionRun, run_id)
        if run is None:
            raise FileNotFoundError(run_id)
        if run.status == "experimental_published":
            raise ValueError("Published construction runs are immutable; start a new run to revise the ontology.")
        target = next((item for item in draft["candidates"] if item["candidate_id"] == candidate_id), None)
        if target is None:
            raise ValueError("Construction candidate was not found.")
        run.draft_json = _json(draft)
        run.updated_at = _now()
        _replace_candidate_projection(session, run.id, draft)
        session.add(ReviewEdit(id=uuid.uuid4().hex, run_id=run.id, candidate_id=candidate_id, editor=editor[:120],
            before_json=_json(before), after_json=_json(target), note=note, created_at=_now()))
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    _touch_lab(lab_id)
    return get_run(lab_id, run_id)


def publish_experimental(lab_id: str, run_id: str, candidate_ids: list[str]) -> dict:
    if not candidate_ids:
        raise ValueError("Select at least one validated candidate to publish.")
    lab = _get_lab(lab_id)
    session = lab_session_factory(lab.database_name)()
    output = None
    try:
        run = session.get(ConstructionRun, run_id)
        if run is None:
            raise FileNotFoundError(run_id)
        if run.status == "experimental_published":
            raise ValueError("This construction run has already been published experimentally.")
        draft = json.loads(run.draft_json)
        candidates = {item["candidate_id"]: item for item in draft.get("candidates", [])}
        requested = list(dict.fromkeys(candidate_ids))
        selected = [candidates[item] for item in requested if item in candidates]
        if len(selected) != len(requested):
            raise ValueError("One or more selected candidates are not in this construction run.")
        invalid = [item["candidate_id"] for item in selected if _candidate_status(item) != "validated"]
        if invalid:
            raise ValueError("Only evidence-validated candidates can be published: " + ", ".join(invalid[:8]))
        document_ingestion._require_fact_backed_selection(selected)
        version_tag = "lab-ontology-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        schema_kinds = {"entity_class", "defined_class", "relation", "attribute", "vocabulary_alias", "constraint"}
        triple_kinds = {"instance_triple"}
        attribute_fact_kinds = {"attribute_fact"}
        previous = session.query(ExperimentalPublication).order_by(ExperimentalPublication.created_at.desc()).first()
        previous_snapshot = json.loads(previous.schema_snapshot_json) if previous else {}
        previous_schema = previous_snapshot.get("effective_schema", previous_snapshot.get("schema_delta", []))
        previous_triples = previous_snapshot.get("effective_triples", previous_snapshot.get("triple_delta", []))
        previous_attribute_facts = previous_snapshot.get("effective_attribute_facts", previous_snapshot.get("attribute_fact_delta", []))
        previous_source_ids = previous_snapshot.get("effective_source_document_ids", previous_snapshot.get("source_manifest", {}).get("documents", []))
        schema_delta = [item for item in selected if item.get("kind") in schema_kinds]
        triple_delta = [item for item in selected if item.get("kind") in triple_kinds]
        attribute_fact_delta = [item for item in selected if item.get("kind") in attribute_fact_kinds]
        snapshot = {"version": version_tag, "mode": "isolated_experimental_ontology", "lab_id": lab_id,
                    "lab_database": lab.database_name, "construction_run_id": run_id,
                    "source_manifest": json.loads(run.source_manifest_json),
                    "effective_source_document_ids": list(dict.fromkeys([*(previous_source_ids or []), *draft.get("source_document_ids", [])])),
                    "schema_delta": schema_delta, "triple_delta": triple_delta,
                    "attribute_fact_delta": attribute_fact_delta,
                    "effective_schema": _merge_delta(previous_schema, schema_delta),
                    "effective_triples": _merge_delta(previous_triples, triple_delta),
                    "effective_attribute_facts": _merge_delta(previous_attribute_facts, attribute_fact_delta),
                    "promotion_state": "not_promoted_to_uniview", "published_at": datetime.now(timezone.utc).isoformat()}
        publication = ExperimentalPublication(id=uuid.uuid4().hex, run_id=run_id, version_tag=version_tag,
            selected_candidate_ids_json=_json(requested), schema_snapshot_json=_json(snapshot),
            status="experimental_published", created_at=_now())
        session.add(publication)
        run.status = "experimental_published"
        run.updated_at = _now()
        draft.update(status="experimental_published", experimental_publication_id=publication.id)
        run.draft_json = _json(draft)
        session.commit()
        output = {"id": publication.id, "lab_id": lab_id, "database_name": lab.database_name, "run_id": run_id,
                  "version_tag": version_tag, "status": publication.status, "selected_candidate_count": len(selected),
                  "promotion_state": snapshot["promotion_state"], "schema_snapshot": snapshot}
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    _touch_lab(lab_id)
    return output


def revise_published_schema(lab_id: str, candidate_id: str, changes: dict[str, Any]) -> dict:
    """Create a new published version for one reviewed ontology edit."""
    lab = _get_lab(lab_id)
    session = lab_session_factory(lab.database_name)()
    try:
        previous = session.query(ExperimentalPublication).order_by(
            ExperimentalPublication.created_at.desc()
        ).first()
        if previous is None:
            raise ValueError("Publish an ontology before editing it.")
        previous_snapshot = json.loads(previous.schema_snapshot_json)
        previous_schema = list(previous_snapshot.get("effective_schema", previous_snapshot.get("schema_delta", [])))
        target_index = next((index for index, item in enumerate(previous_schema)
                             if str(item.get("candidate_id") or item.get("proposed_id") or item.get("id")) == candidate_id), None)
        if target_index is None:
            raise FileNotFoundError(candidate_id)

        before = json.loads(_json(previous_schema[target_index]))
        revised = json.loads(_json(before))
        label = changes.get("label")
        if label is not None:
            label = str(label).strip()
            if not label:
                raise ValueError("Ontology label cannot be empty.")
            revised["label"] = label[:160]
        signature = changes.get("parent_or_signature")
        if signature is not None:
            if not isinstance(signature, dict):
                raise ValueError("Ontology signature must be an object.")
            revised["parent_or_signature"] = signature
            revised["signature"] = signature
        previous_schema[target_index] = revised

        previous_triples = list(previous_snapshot.get("effective_triples", previous_snapshot.get("triple_delta", [])))
        previous_attributes = list(previous_snapshot.get("effective_attribute_facts", previous_snapshot.get("attribute_fact_delta", [])))
        source_ids = list(previous_snapshot.get("effective_source_document_ids", previous_snapshot.get("source_manifest", {}).get("documents", [])))
        now = datetime.now(timezone.utc)
        version_tag = "lab-ontology-" + now.strftime("%Y%m%d-%H%M%S-%f")
        revision_run_id = uuid.uuid4().hex
        revision_draft = {
            "draft_id": uuid.uuid4().hex,
            "source_document_ids": source_ids,
            "candidates": [revised],
            "status": "experimental_published",
            "revision_of_publication_id": previous.id,
        }
        run = ConstructionRun(
            id=revision_run_id,
            draft_id=revision_draft["draft_id"],
            provider="interactive_user",
            protocol_version="published-ontology-revision-v1",
            source_manifest_json=_json({"documents": source_ids}),
            raw_proposal_json=_json({"operation": "published_schema_revision", "candidate_id": candidate_id}),
            draft_json=_json(revision_draft),
            status="experimental_published",
            created_at=_now(),
            updated_at=_now(),
        )
        session.add(run)
        session.flush()
        _replace_candidate_projection(session, run.id, revision_draft)
        snapshot = {
            "version": version_tag,
            "mode": "isolated_experimental_ontology",
            "lab_id": lab_id,
            "lab_database": lab.database_name,
            "construction_run_id": revision_run_id,
            "revision_of_publication_id": previous.id,
            "source_manifest": {"documents": source_ids},
            "effective_source_document_ids": source_ids,
            "schema_delta": [revised],
            "triple_delta": [],
            "attribute_fact_delta": [],
            "effective_schema": previous_schema,
            "effective_triples": previous_triples,
            "effective_attribute_facts": previous_attributes,
            "promotion_state": "not_promoted_to_uniview",
            "published_at": now.isoformat(),
        }
        publication = ExperimentalPublication(
            id=uuid.uuid4().hex,
            run_id=run.id,
            version_tag=version_tag,
            selected_candidate_ids_json=_json([candidate_id]),
            schema_snapshot_json=_json(snapshot),
            status="experimental_published",
            created_at=_now(),
        )
        session.add(publication)
        session.add(ReviewEdit(
            id=uuid.uuid4().hex,
            run_id=run.id,
            candidate_id=candidate_id,
            editor="interactive_user",
            before_json=_json(before),
            after_json=_json(revised),
            note="published ontology revision",
            created_at=_now(),
        ))
        session.commit()
        output = {"id": publication.id, "version_tag": version_tag, "candidate": revised}
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    _touch_lab(lab_id)
    return output


def _publication_snapshot(lab: OntologyLab, publication_id: str | None) -> dict | None:
    session = lab_session_factory(lab.database_name)()
    try:
        query = session.query(ExperimentalPublication).order_by(ExperimentalPublication.created_at.desc())
        row = query.filter(ExperimentalPublication.id == publication_id).first() if publication_id else query.first()
        if publication_id and row is None:
            raise FileNotFoundError(publication_id)
        return json.loads(row.schema_snapshot_json) if row else None
    finally:
        session.close()


def get_lab(lab_id: str) -> dict:
    lab = _get_lab(lab_id)
    documents = _documents(lab)
    session = lab_session_factory(lab.database_name)()
    try:
        runs = session.query(ConstructionRun).order_by(ConstructionRun.created_at.desc()).all()
        publications = session.query(ExperimentalPublication).order_by(ExperimentalPublication.created_at.desc()).all()
        result = _lab_summary(lab, include_counts=False)
        result.update(documents=[{"id": row.id, "title": row.source_label, "document_type": row.document_type,
                                  "content_sha256": row.content_sha256, "observed_at": row.observed_at.isoformat() if row.observed_at else None,
                                  "valid_from": row.valid_from.isoformat() if row.valid_from else None,
                                  "valid_to": row.valid_to.isoformat() if row.valid_to else None,
                                  "ingested_at": row.ingested_at.isoformat() if row.ingested_at else None,
                                  "created_at": row.created_at.isoformat()} for row in documents],
                      runs=[{"id": row.id, "draft_id": row.draft_id, "provider": row.provider, "status": row.status,
                             "created_at": row.created_at.isoformat()} for row in runs],
                      publications=[{"id": row.id, "run_id": row.run_id, "version_tag": row.version_tag, "status": row.status,
                                     "created_at": row.created_at.isoformat()} for row in publications])
        return result
    finally:
        session.close()


def workspace_data(lab_id: str) -> dict:
    """Return the isolated source, ontology, and fact-review material for one database.

    This is deliberately separate from ``get_lab``: the latter powers the
    management page and does not return source text, whereas this read-only
    projection powers the Documents / ontology / facts workspace.
    """
    lab = _get_lab(lab_id)
    documents = _documents(lab)
    session = lab_session_factory(lab.database_name)()
    try:
        candidate_rows = session.query(CandidateRecord).order_by(
            CandidateRecord.created_at, CandidateRecord.candidate_id
        ).all()
        runs = session.query(ConstructionRun).order_by(ConstructionRun.created_at.desc()).all()
        publications = session.query(ExperimentalPublication).order_by(
            ExperimentalPublication.created_at.desc()
        ).all()
        candidates = []
        for row in candidate_rows:
            payload = json.loads(row.candidate_json)
            candidates.append({
                "candidate_id": row.candidate_id,
                "kind": row.kind,
                "proposed_id": row.proposed_id,
                "label": row.label,
                "status": row.status,
                "validation": payload.get("validation", {}),
                "evidence": payload.get("evidence", []),
                "signature": payload.get("parent_or_signature", {}),
            })
        latest = publications[0] if publications else None
        latest_run = runs[0] if runs else None
        run_by_id = {row.id: row for row in runs}
        published_source_ids: set[str] = set()
        for publication in publications:
            published_run = run_by_id.get(publication.run_id)
            if published_run is None:
                continue
            manifest = json.loads(published_run.source_manifest_json or "{}")
            published_source_ids.update(str(item) for item in manifest.get("documents", []) if item)
        latest_run_source_ids = []
        if latest_run is not None:
            latest_manifest = json.loads(latest_run.source_manifest_json or "{}")
            latest_run_source_ids = [str(item) for item in latest_manifest.get("documents", []) if item]
        document_ids = [row.id for row in documents]
        draft_source_ids = latest_run_source_ids if latest_run is not None and latest_run.status != "experimental_published" else []
        next_source_ids = [item for item in document_ids if item not in published_source_ids and item not in draft_source_ids]
        latest_snapshot = json.loads(latest.schema_snapshot_json) if latest else {}
        schema_delta = latest_snapshot.get("effective_schema", latest_snapshot.get("schema_delta", []))
        triple_delta = latest_snapshot.get("effective_triples", latest_snapshot.get("triple_delta", []))
        attribute_fact_delta = latest_snapshot.get("effective_attribute_facts", latest_snapshot.get("attribute_fact_delta", []))
        latest_draft = json.loads(latest_run.draft_json) if latest_run else {}
        return {
            "database": {
                **_lab_summary(lab, include_counts=False),
                "kind": "ontology_backed_corpus",
                "lifecycle": "ontology_published" if latest else "construction",
                "capabilities": ["source_query", "ontology_construction", "review", "experimental_version"],
            },
            "documents": [{
                "id": row.id,
                "title": row.source_label,
                "document_type": row.document_type,
                "text": row.content,
                "content_sha256": row.content_sha256,
                "observed_at": row.observed_at.isoformat() if row.observed_at else None,
                "valid_from": row.valid_from.isoformat() if row.valid_from else None,
                "valid_to": row.valid_to.isoformat() if row.valid_to else None,
                "ingested_at": row.ingested_at.isoformat() if row.ingested_at else None,
            } for row in documents],
            "ontology": {
                "publication_id": latest.id if latest else None,
                "version_tag": latest.version_tag if latest else None,
                "publication_state": latest.status if latest else "not_published",
                "latest_run_id": latest_run.id if latest_run else None,
                "latest_run_status": latest_run.status if latest_run else None,
                "published_schema": schema_delta,
                "published_triples": triple_delta,
                "published_attribute_facts": attribute_fact_delta,
                "latest_draft_triples": [item for item in latest_draft.get("candidates", []) if item.get("kind") == "instance_triple"],
                "latest_draft_attribute_facts": [item for item in latest_draft.get("candidates", []) if item.get("kind") == "attribute_fact"],
                "published_source_document_ids": sorted(published_source_ids),
                "draft_source_document_ids": draft_source_ids,
                "next_source_document_ids": next_source_ids,
                "candidate_count": len(candidates),
            },
            "facts": candidates,
        }
    finally:
        session.close()


def _query_terms(question: str) -> list[str]:
    normalized = re.sub(r"\s+", " ", question.lower()).strip()
    latin = re.findall(r"[a-z0-9][a-z0-9_-]{1,}", normalized)
    cjk = "".join(re.findall(r"[\u4e00-\u9fff]", normalized))
    bigrams = [cjk[index:index + 2] for index in range(max(0, len(cjk) - 1))]
    return list(dict.fromkeys([term for term in latin + bigrams if len(term) >= 2]))[:24]


def _excerpt(content: str, term: str) -> str:
    at = content.lower().find(term.lower())
    if at < 0:
        return content[:280].strip()
    start, end = max(0, at - 100), min(len(content), at + len(term) + 180)
    return ("…" if start else "") + content[start:end].strip() + ("…" if end < len(content) else "")


def query_lab(lab_id: str, question: str, publication_id: str | None = None, as_of: str | None = None) -> dict:
    """Query reviewed or evidence-validated extracted facts in one lab only."""
    question = (question or "").strip()
    if len(question) < 4:
        raise ValueError("Question must contain at least 4 characters.")
    lab = _get_lab(lab_id)
    query_time = _time_value(as_of, field="as_of")
    snapshot = _publication_snapshot(lab, publication_id)
    published_candidates = (list(snapshot.get("effective_triples", snapshot.get("triple_delta", []))) + list(snapshot.get("effective_attribute_facts", snapshot.get("attribute_fact_delta", [])))) if snapshot else []
    if published_candidates:
        candidates = published_candidates
        fact_state = "published"
    else:
        session = lab_session_factory(lab.database_name)()
        try:
            run = session.query(ConstructionRun).order_by(ConstructionRun.created_at.desc()).first()
            draft = json.loads(run.draft_json) if run else {}
        finally:
            session.close()
        candidates = [item for item in draft.get("candidates", [])
                      if item.get("kind") in {"instance_triple", "attribute_fact"}
                      and _candidate_status(item) == "validated"]
        fact_state = "draft" if candidates else "empty"
    documents = {row.id: row for row in _documents(lab)}
    terms, facts = _query_terms(question), []
    for item in candidates:
        signature = item.get("parent_or_signature") or item.get("signature") or {}
        evidence = item.get("evidence") or []
        allowed_evidence = [row for row in evidence if not query_time or not (documents.get(row.get("document_id")) and ((documents[row["document_id"]].valid_from and query_time < documents[row["document_id"]].valid_from) or (documents[row["document_id"]].valid_to and query_time > documents[row["document_id"]].valid_to)))]
        if query_time and not allowed_evidence:
            continue
        haystack = " ".join([str(item.get("label", "")), str(signature.get("subject", "")), str(signature.get("predicate_label", signature.get("predicate", ""))), str(signature.get("object", signature.get("value", ""))) ]).lower()
        matched = [term for term in terms if term in haystack]
        if matched or not terms:
            facts.append({"candidate_id": item.get("candidate_id"), "kind": item.get("kind"),
                          "subject": signature.get("subject", ""), "predicate": signature.get("predicate_label", signature.get("attribute_label", signature.get("predicate", signature.get("attribute", "")))),
                          "object": signature.get("object", signature.get("value", "")), "score": sum(len(term) for term in matched),
                          "matched_terms": matched, "evidence_document_ids": [row.get("document_id") for row in allowed_evidence]})
    facts.sort(key=lambda item: (-item["score"], str(item["subject"]).casefold(), str(item["predicate"]).casefold()))
    return {"mode": "business_database_scoped_fact_query", "fact_state": fact_state,
            "lab": {"id": lab.id, "name": lab.name, "database_name": lab.database_name},
            "question": question, "query_terms": terms,
            "temporal_scope": {"as_of": query_time.isoformat() if query_time else None},
            "publication": ({"id": publication_id, "version_tag": snapshot["version"], "promotion_state": snapshot["promotion_state"],
                              "schema_candidate_count": len(snapshot.get("effective_schema", snapshot.get("schema_delta", []))), "triple_count": len(published_candidates)} if snapshot and published_candidates else None),
            "facts": facts[:24]}
