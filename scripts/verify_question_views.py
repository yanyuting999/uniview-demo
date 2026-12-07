"""Verify deployed question routing and an actual evidence-grounded DS answer."""
import json
import sys
from urllib.request import Request, urlopen

BASE=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:18081'
sys.stdout.reconfigure(encoding='utf-8')


def call(path,body=None):
    req=Request(BASE+'/api/demo/uniview/'+path,data=json.dumps(body,ensure_ascii=False).encode() if body is not None else None,
        headers={'Content-Type':'application/json'})
    with urlopen(req,timeout=150) as response:
        return json.load(response)


def investigate(question,view):
    state=call('session',{'question':question})
    sid=state['session_id']; scope=state['recommended_scope']
    call('action',{'session_id':sid,'action':'configure','payload':{'selected_documents':scope['selected_documents'],'stations':scope['stations']}})
    call('action',{'session_id':sid,'action':'explore','payload':{'include_evidence_paths':True}})
    return call('execute',{'session_id':sid,'view':view})['state']


state=investigate('S-BEC 下游有什么？','spatial')
assert state['query_plan']['analysis_kind']=='spatial'
matches={m['entity'] for m in state['shared_results']['join']['spatial_query']['matches']}
assert {'S-HHXG','O-09','R-HHXG'}.issubset(matches),matches
assert not matches & {'E-17','A-03','S-UP1'}
assert not state['diagnosis']['assessment']['candidates']
assert not state['diagnosis']['gaps']
assert not state['shared_results']['join']['temporal_links']
answer=call('session/'+state['session_id']+'/answer')
assert answer['mode']=='llm',answer
assert answer['provider']=='deepseek',answer
assert 'S-HHXG' in answer['text'] and 'O-09' in answer['text']
assert 'D5' in answer['citations']
assert not any(word in answer['text'] for word in ['氨氮峰值','优先核查源项','支持覆盖'])
print(json.dumps({'spatial_documents':state['selected_documents'],'spatial_matches':sorted(matches),'answer':answer},ensure_ascii=False),flush=True)

source=investigate('2026 年 8 月 14 日 S-BEC 的氨氮异常是否与上游排口有关？','spatial')
candidate={c['source']:c for c in source['diagnosis']['assessment']['candidates']}
assert candidate['E-17']['status']=='supported'
assert candidate['A-03']['status']=='downgraded'
assert candidate['O-09']['status']=='excluded'
nodes={n['label']:n for n in source['spatial_exploration']['nodes']}
assert {'river':'R-BEC','position':'下游','document_id':'D5'} in nodes['S-BEC']['river_positions']
assert {'river':'R-HHXG','position':'下游','document_id':'D5'} in nodes['S-HHXG']['river_positions']
print(json.dumps({'source_candidates':{k:v['status'] for k,v in candidate.items()},'visible_nodes':sorted(nodes)},ensure_ascii=False),flush=True)

monitor=investigate('2026 年 8 月 14 日 S-BAY 的溶解氧变化如何？','time')
assert monitor['query_plan']['analysis_kind']=='monitoring'
assert monitor['selected_documents']==['D15']
assert monitor['diagnosis']['conclusion']['status']=='observed'
assert not monitor['diagnosis']['gaps']
assert {o['station'] for o in monitor['shared_results']['join']['observations']}=={'S-BAY'}
print('PASS: deployed spatial/source/monitoring flows and real DeepSeek spatial answer.',flush=True)
