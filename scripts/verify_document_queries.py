"""Verify deployed document queries and source counterevidence with live answers."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

BASE=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:18081'
sys.stdout.reconfigure(encoding='utf-8')

def call(path,body=None):
    req=Request(BASE+'/api/demo/uniview/'+path,
        data=json.dumps(body,ensure_ascii=False).encode() if body is not None else None,
        headers={'Content-Type':'application/json'})
    with urlopen(req,timeout=180) as response: return json.load(response)

CASES=[
    ('algae','什么情况记为藻类暴发风险？','metric'),
    ('bay','S-BAY 的叶绿素 a 浓度是多少？','metric'),
    ('hhxg','S-HHXG 的叶绿素 a 浓度是多少？','metric'),
    ('up1','2026 年 8 月 14日 S-UP1 的氨氮异常是否与上游排口排放有关？请检查河网路径、排放与监测时间，并比较相关指标。','spatial'),
    ('bec','2026 年 8 月 14 日 S-BEC 的氨氮异常是否与上游排口排放有关？请检查河网路径、排放与监测时间，并比较相关指标。','spatial'),
    ('unknown','火星地铁的票价是多少？','metric'),
]

def check(case):
    name,question,view=case
    state=call('session',{'question':question});sid=state['session_id'];scope=state['recommended_scope']
    if scope.get('selected_documents'):
        call('action',{'session_id':sid,'action':'configure','payload':{'selected_documents':scope['selected_documents'],'stations':scope['stations']}})
    call('action',{'session_id':sid,'action':'explore','payload':{'include_evidence_paths':True}})
    state=call('execute',{'session_id':sid,'view':view})['state']
    answer=call(f'session/{sid}/answer')
    candidates={c['source']:c for c in state['diagnosis']['assessment']['candidates']}
    if name=='up1':
        assert candidates['E-17']['status']=='excluded',candidates
        assert not candidates['E-17']['supporting']
        assert {'D5','D6'}.issubset({d for r in candidates['E-17']['opposing'] for d in r['documents']})
        assert state['diagnosis']['conclusion']['status']=='compared'
    if name=='bec':
        assert candidates['E-17']['status']=='supported'
        assert not state['diagnosis']['assessment']['conflicts']
    if name=='unknown':
        assert state['query_plan']['scope_status']!='ready'
        assert not state['shared_results']['join']['observations']
        assert answer['mode']=='scope_response'
    else:
        assert answer['mode']=='llm',answer
        assert answer['provider']=='deepseek',answer
    if name in {'algae','bay','hhxg'}:
        assert state['query_plan']['analysis_kind']=='knowledge'
        assert not state['diagnosis']['gaps']
        assert not candidates
    if name=='algae': assert all(v in answer['text'] for v in ['30','72'])
    if name=='bay': assert '4.1' in answer['text'] and '06:00' in answer['text']
    if name=='hhxg': assert '12.4' in answer['text'] and '最高' in answer['text']
    result={'case':name,'question':question,'session_id':sid,'kind':state['query_plan']['analysis_kind'],
        'documents':state['selected_documents'],'status':state['diagnosis']['conclusion']['status'],
        'candidates':{k:v['status'] for k,v in candidates.items()},'answer':answer}
    print(json.dumps(result,ensure_ascii=False),flush=True)
    return result

if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=3) as pool: results=list(pool.map(check,CASES))
    target=Path(__file__).resolve().parents[1]/'data/live_document_verification_v12.json'
    target.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASS: live document answers, source comparisons and unmatched query isolation.')
