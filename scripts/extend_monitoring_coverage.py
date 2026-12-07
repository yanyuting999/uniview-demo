"""Idempotent mechanical projection of authored synthetic monitoring tables."""
import json
import re
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SPECS=[('D11','D11_branch_monitoring.md','S-BEI','R-BEI'),
       ('D15','D15_bay_monitoring.md','S-BAY','R-BAY'),
       ('D16','D16_west_field_monitoring.md','S-WEST','R-WEST')]


def migrate(data):
    docs={d['id']:d for d in data['documents']}
    labels={n['label']:n['id'] for n in data['entities']}
    records={(r['subject'],r['predicate'],r['source_document'].split('_')[0]):r for r in data['triple_records']}
    edges={e['triple_id']:e for e in data['relations']}
    next_tid=max(int(r['triple_id'][1:]) for r in data['triple_records'])+1
    next_edge=max(e['id'] for e in data['relations'])+1
    def node(label,kind,doc,entity_type=None):
        if label not in labels:
            labels[label]=f"V3_{len(labels)+1:04d}"
            data['entities'].append({'id':labels[label],'label':label,'kind':kind,'source':doc,
                'description':'补充监测的合成演示记录 v3','properties':[{'class':entity_type}] if entity_type else []})
        elif entity_type:
            n=next(n for n in data['entities'] if n['id']==labels[label])
            n['properties']=[{'class':entity_type}]
        return labels[label]
    def claim(subject,predicate,value,doc,filename,excerpt,object_type='entity'):
        nonlocal next_tid,next_edge
        key=(subject,predicate,doc)
        record=records.get(key)
        if not record:
            record={'triple_id':f'T{next_tid:04d}','subject':subject,'predicate':predicate,'object':value}
            next_tid+=1
            data['triple_records'].append(record)
            records[key]=record
        record.update(object=value,source_document=filename,evidence=excerpt,evidence_locator=f'{doc} 合成监测表 {subject} {predicate}',
            object_type=object_type,confidence=.99,extraction_rule='authored-synthetic-v3-table-projection')
        edge=edges.get(record['triple_id'])
        if not edge:
            edge={'id':next_edge,'triple_id':record['triple_id'],'property':predicate,'label':predicate,'stage':0,'confidence':.99,'chunk_index':1}
            next_edge+=1
            data['relations'].append(edge)
            edges[record['triple_id']]=edge
        edge.update(source=labels[subject],target=node(value,'Entity' if object_type=='entity' else 'Value',doc),
            source_title=filename,evidence=filename,evidence_text=excerpt)
    for doc,filename,station,reach in SPECS:
        text=(ROOT/'data/corpus_demo10'/filename).read_text(encoding='utf-8')
        if doc not in docs:
            docs[doc]={'id':doc,'title':'D16 西部河道断面现场监测','type':'environmental_record','date':'2026-08-14','chunks':[{'id':f'{doc}-C1'}]}
            data['documents'].append(docs[doc])
        docs[doc].update(revision='synthetic-monitoring-v3',synthetic=True,source_filename=filename)
        docs[doc]['chunks'][0]['text']=text
        node(station,'Entity',doc,'MonitoringStation')
        node(reach,'Entity',doc,'RiverReach')
        for time,nitrogen,total,oxygen in re.findall(r'\| (\d{2}:\d{2}) \| '+re.escape(station)+r' \| ([\d.]+) \| ([\d.]+) \| ([\d.]+) \|',text):
            stamp=f'2026-08-14T{time}:00'
            subject=f'{station}:{stamp}'
            node(subject,'Entity',doc,'Observation')
            excerpt=f'合成演示 v3；2026-08-14 {time}，{station}，NH3-N {nitrogen} mg/L、TN {total} mg/L、DO {oxygen} mg/L。'
            for predicate,value,typ in [('observedAtStation',station,'entity'),('observedAt',stamp,'time'),
                ('observedNH3N',nitrogen,'number'),('observedTN',total,'number'),('observedDO',oxygen,'number')]:
                claim(subject,predicate,value,doc,filename,excerpt,typ)
        paragraph=next(p for p in text.split('\n\n') if p.startswith('空间登记'))
        claim(reach,'upstreamOf',station,doc,filename,paragraph)
        docs[doc]['related_entities']=[station,reach]
    incoming,outgoing=Counter(e['target'] for e in data['relations']),Counter(e['source'] for e in data['relations'])
    canonical={doc:filename for doc,filename,station,reach in SPECS}
    for record in data['triple_records']:
        doc=record['source_document'].split('_',1)[0]
        if doc in canonical:
            record['source_document']=canonical[doc]
            edge=edges.get(record['triple_id'])
            if edge:
                edge.update(source_title=canonical[doc],evidence=canonical[doc])
    for n in data['entities']:
        n.update(in_degree=incoming[n['id']],out_degree=outgoing[n['id']],degree=incoming[n['id']]+outgoing[n['id']])
    for doc in data['documents']:
        links=[e for e in data['relations'] if e['source_title'].split('_')[0]==doc['id']]
        doc['chunks'][0].update(relations=[e['id'] for e in links],entities=sorted({e[k] for e in links for k in ['source','target']}))
    data.update(version='2026-12-05-synthetic-monitoring-v3',scope=f"{len(data['documents'])} 份合成演示资料 · {len(data['triple_records'])} 条三元组")
    data['monitoring_extension']={'id':'synthetic-monitoring-v3','documents':['D11','D15','D16'],
        'note':'新增合成时序与空间登记；06:00 原值保留，未构造跨河网联系或排放因果。'}
    return data


if __name__=='__main__':
    path=ROOT/'data/demo10_graph.json'
    data=migrate(json.loads(path.read_text(encoding='utf-8')))
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'documents':len(data['documents']),'claims':len(data['triple_records']),'entities':len(data['entities'])}))
