"""Versioned mechanical migration of synthetic fixtures; never edits uploads.

The graph JSON is the demo adapter's source of truth. Authored replacements
live in data/corpus_demo10; this migration updates its records and graph links
without changing unrelated entities or record identifiers.
"""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def migrate(data):
    docs = {d['id']: d for d in data['documents']}
    replacements = {
        ('E-17', 'dischargeFlow'): '4200',
        ('E-17', 'dischargeNH3N'): '19.954',
        ('E-17', 'dischargeTN'): '42.812',
        ('E-17', 'NH3N_TN_Ratio'): '0.466',
        ('E-17', 'conductivity'): '13.84',
        ('E-17', 'chloride'): '1108.4',
        ('S-BEC:2026-08-14T06:00:00', 'NH3N_TN_Ratio'): '0.427',
        ('S-HHXG:2026-08-14T10:00:00', 'NH3N_TN_Ratio'): '0.493',
    }
    for doc_id, filename in [('D2', 'D2_industrial_outlet.md'), ('D7', 'D7_lab_fingerprint.md')]:
        docs[doc_id]['chunks'][0]['text'] = (ROOT / 'data/corpus_demo10' / filename).read_text(encoding='utf-8')
        docs[doc_id]['revision'] = 'synthetic-balanced-v2'
    records = data['triple_records']
    existing = {(r['subject'], r['predicate']) for r in records}
    for predicate, value in [('conductivity', '0.4'), ('chloride', '50')]:
        subject = 'S-BEC:2026-08-14T02:00:00'
        if (subject, predicate) not in existing:
            records.append({'triple_id': f"T{max(int(r['triple_id'][1:]) for r in records)+1:04d}",
                'subject': subject, 'predicate': predicate, 'object': value,
                'source_document': 'D7_lab_fingerprint.md', 'object_type': 'number',
                'confidence': 0.99, 'extraction_rule': 'synthetic-v2-record-extraction'})
    labels = {e['label']: e['id'] for e in data['entities']}
    def node(label, kind='Value'):
        if label not in labels:
            identifier = f"V2_{len(labels)+1:04d}"
            labels[label] = identifier
            data['entities'].append({'id': identifier, 'label': label, 'kind': kind,
                'source': 'D7', 'description': '合成情景 v2', 'properties': []})
        return labels[label]
    edges = {e['triple_id']: e for e in data['relations']}
    for r in records:
        key = (r['subject'], r['predicate'])
        if key in replacements:
            r['object'] = replacements[key]
        doc_id = r['source_document'].split('_')[0]
        if doc_id not in {'D2', 'D7'}:
            continue
        paragraphs = docs[doc_id]['chunks'][0]['text'].split('\n\n')
        if doc_id == 'D2':
            excerpt = next(p for p in paragraphs if '05:20 开始排放' in p)
        elif r['subject'].endswith('02:00:00'):
            excerpt = next(p for p in paragraphs if p.startswith('S-BEC 02:00'))
        else:
            station = r['subject'].split(':')[0]
            excerpt = next(p for p in paragraphs if station in p and ('样品' in p) and not p.startswith('以下'))
        r.update(evidence=excerpt, evidence_locator=f"{doc_id} {r['subject']} {r['predicate']}（v2）")
        edge = edges.get(r['triple_id'])
        if not edge:
            edge = {'id': int(r['triple_id'][1:]), 'triple_id': r['triple_id'],
                'source': node(r['subject'], 'Entity'), 'property': r['predicate'],
                'label': r['predicate'], 'source_title': r['source_document'],
                'chunk_index': 1, 'confidence': .99, 'stage': 0}
            data['relations'].append(edge)
        edge.update(target=node(r['object']), evidence_text=excerpt, evidence=r['source_document'])
    incoming, outgoing = Counter(e['target'] for e in data['relations']), Counter(e['source'] for e in data['relations'])
    for entity in data['entities']:
        entity.update(in_degree=incoming[entity['id']], out_degree=outgoing[entity['id']], degree=incoming[entity['id']]+outgoing[entity['id']])
    for doc in data['documents']:
        links = [e for e in data['relations'] if e['source_title'].split('_')[0] == doc['id']]
        doc['chunks'][0].update(relations=[e['id'] for e in links], entities=sorted({e[k] for e in links for k in ['source','target']}))
    data.update(version='2026-12-05-synthetic-balanced-v2',
        scope=f"{len(data['documents'])} 份合成演示材料 · {len(records)} 条结构化三元组",
        note='合成情景 v2：修正比值并重建局部混合参数；不是对真实记录的纠错。详见 DEMO_DATA_REVISION.md。')
    data['synthetic_revision'] = {'id':'synthetic-balanced-v2', 'mixing_model':'C=(1-f)Cb+fCs; f=q/(Qtotal*3600)',
        'mixing_assumptions':{'R-BEC':{'river_flow_basis':'post_discharge_total'}},
        'scope':'局部稳态量级筛查；不保证完整输运或唯一来源', 'changed_documents':['D2','D7']}
    return data


if __name__ == '__main__':
    path = ROOT / 'data/demo10_graph.json'
    data = migrate(json.loads(path.read_text(encoding='utf-8')))
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'version': data['version'], 'records': len(data['triple_records'])}))
