"""Backfill only relationships stated verbatim in the existing D5 document."""
import json
import sys
import hashlib
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def migrate(data):
    doc = next(d for d in data['documents'] if d['id'] == 'D5')
    chunk = doc['chunks'][0]
    labels = {n['label']: n['id'] for n in data['entities']}
    specifications = [
        ('S-UP1', 'upstreamOf', 'R-BEC', 'S-UP1 位于 R-BEC 上游'),
        ('R-HHXG', 'upstreamOf', 'S-HHXG', 'S-HHXG 位于 R-HHXG 下游'),
        ('R-BEC', 'connectedTo', 'R-HHXG', 'R-BEC 与 R-HHXG 相连'),
    ]
    for subject, predicate, obj, excerpt in specifications:
        assert excerpt in chunk['text']
        if any(r['subject'] == subject and r['predicate'] == predicate and r['object'] == obj
               and r['source_document'].startswith('D5_') for r in data['triple_records']):
            continue
        tid = 'T%04d' % (max(int(r['triple_id'][1:]) for r in data['triple_records']) + 1)
        edge_id = max(e['id'] for e in data['relations']) + 1
        data['triple_records'].append({'triple_id':tid, 'subject':subject, 'predicate':predicate,
            'object':obj, 'source_document':'D5_river_network.md', 'evidence':excerpt,
            'evidence_locator':excerpt, 'extraction_rule':'existing-document-spatial-repair',
            'confidence':.99, 'object_type':'entity'})
        data['relations'].append({'id':edge_id, 'triple_id':tid, 'property':predicate,
            'label':predicate, 'stage':0, 'confidence':.99, 'chunk_index':1,
            'source':labels[subject], 'target':labels[obj], 'source_title':'D5_river_network.md',
            'evidence':'D5_river_network.md', 'evidence_text':excerpt})
        chunk.setdefault('relations', []).append(edge_id)
        chunk['entities'] = sorted(set(chunk.get('entities', [])) | {labels[subject], labels[obj]})
    incoming, outgoing = Counter(e['target'] for e in data['relations']), Counter(e['source'] for e in data['relations'])
    for node in data['entities']:
        node.update(in_degree=incoming[node['id']], out_degree=outgoing[node['id']], degree=incoming[node['id']]+outgoing[node['id']])
    return data


def sync_database(data):
    """Add only the missing D5 assertions; leave all other database rows intact."""
    from src.core.database import SessionLocal
    from src.db_tables import TripleAssertion, FileRecord, Chunk
    from sync_demo10_db import GRAPH_URI, class_for, entity_iri, iri
    session = SessionLocal()
    try:
        template = session.query(TripleAssertion).filter_by(graph_uri=GRAPH_URI,source_id='demo10_D5').first()
        if template is None:
            raise RuntimeError('D5 must already be published before a targeted repair')
        added = 0
        for row in data['triple_records']:
            if row.get('extraction_rule')!='existing-document-spatial-repair':
                continue
            exists = session.query(TripleAssertion).filter_by(graph_uri=GRAPH_URI,subject=row['subject'],predicate=row['predicate'],object=row['object']).first()
            if exists:
                continue
            values = {column.name:getattr(template,column.name) for column in TripleAssertion.__table__.columns if not column.primary_key}
            values.update(subject=row['subject'],predicate=row['predicate'],object=row['object'],confidence=row['confidence'],
                kg_relation_id='demo10_'+row['triple_id'],subject_entity_id='demo10_'+hashlib.sha1(row['subject'].encode()).hexdigest()[:24],
                object_entity_id='demo10_'+hashlib.sha1(row['object'].encode()).hexdigest()[:24],
                subject_uri=entity_iri(row['subject']),object_uri=entity_iri(row['object']),predicate_uri=iri('demo10_'+row['predicate']),
                ontology_relation_id='demo10_'+row['predicate'],subject_class_uris_json=json.dumps([class_for(row['subject'])]),
                object_class_uris_json=json.dumps([class_for(row['object'])]),evidence_text=row['evidence'],
                sources_json=json.dumps([{'file_hash':template.provenance,'document_id':'D5','original_filename':row['source_document'],
                    'chunk_index':1,'evidence_text':row['evidence']}],ensure_ascii=False),
                extraction_payload_json=json.dumps({'triple_id':row['triple_id'],'extraction_rule':row['extraction_rule'],'object_type':'entity'}),
                created_at=datetime.utcnow(),published_at=datetime.utcnow(),model_name='existing-document-spatial-repair')
            session.add(TripleAssertion(**values)); added += 1
        session.flush()
        count = session.query(TripleAssertion).filter_by(graph_uri=GRAPH_URI,source_id='demo10_D5').count()
        for record in session.query(FileRecord).filter_by(graph_uri=GRAPH_URI,task_no='DEMO10-D5'):
            record.triple_count = count
        for chunk in session.query(Chunk).filter_by(file_hash=template.provenance):
            chunk.triple_count = count
        session.commit()
        print('D5 database repair: %s inserted; %s total D5 assertions' % (added,count))
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == '__main__':
    path = ROOT / 'data/demo10_graph.json'
    data = migrate(json.loads(path.read_text(encoding='utf-8')))
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print('D5 spatial registration repaired; %s facts' % len(data['triple_records']))
    if '--database' in sys.argv:
        sync_database(data)
