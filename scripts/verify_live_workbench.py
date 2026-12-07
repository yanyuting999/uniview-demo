"""Exercise the deployed API through the SSH tunnel with an isolated session."""
import json
import sys
from urllib.request import Request, urlopen


BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:18081'
sys.stdout.reconfigure(encoding='utf-8')


def request(path, body=None):
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
    req = Request(BASE + '/api/demo/uniview/' + path, data=data,
                  headers={'Content-Type': 'application/json; charset=utf-8'})
    with urlopen(req, timeout=180) as response:
        return json.load(response)


def report(label, value):
    print(json.dumps({label: value}, ensure_ascii=False), flush=True)


bootstrap = request('bootstrap')
state = request('session', {'question': '2026 年 8 月 14 日 S-BEC 的氨氮异常是否与上游排口排放有关？请检查河网路径、排放与监测时间，并比较相关指标。'})
sid = state['session_id']
report('session_id', sid)


def action(name, payload):
    return request('action', {'session_id': sid, 'action': name, 'payload': payload})


recommended=state['recommended_scope']
assert set(recommended['stations']) == {'S-BEC','S-UP1','S-HHXG'}
assert not set(recommended['selected_documents']) & {'D11','D12','D13','D14','D15'}
action('configure',{'selected_documents':recommended['selected_documents'],'stations':recommended['stations']})
automatic=request('execute',{'session_id':sid,'view':'spatial'})['state']
assert next(c for c in automatic['diagnosis']['assessment']['candidates'] if c['source']=='E-17')['support_count']==4
coverage={c['station']:c for c in recommended['station_coverage']}
assert coverage['S-WEST']['sample_times']==5
assert coverage['S-WEST']['documents']==['D16']
report('automatic_scope',recommended)

action('configure', {'selected_documents': [d['id'] for d in bootstrap['sources']],
                     'stations': ['S-BEC', 'S-UP1', 'S-HHXG', 'S-BEI', 'S-BAY', 'S-WEST']})
execution = request('execute', {'session_id': sid, 'view': 'spatial'})
state = execution['state']
assessment = state['diagnosis']['assessment']
assert not assessment['conflicts'], assessment['conflicts']
candidates = {c['source']: c for c in assessment['candidates']}
assert candidates['E-17']['support_count'] == 4
assert candidates['A-03']['status'] == 'downgraded'
assert candidates['O-09']['status'] == 'excluded'
assert candidates['A-03']['support_dimensions']['travel_time'] is None
assert candidates['A-03']['comparison']
assert not any('缺少可用混合参数' in r['text'] for r in candidates['A-03']['supporting'] + candidates['A-03']['opposing'])
report('candidate_comparison', [{k: c[k] for k in ('source', 'status', 'support_count', 'verdict')} for c in assessment['candidates']])
report('load_check', assessment['load_checks'])


def visible(s):
    return {n['label'] for n in s['spatial_exploration']['nodes']}


initial = visible(state)
assert 'R-BEC' in initial and 'E-17' not in initial
diagnosis = state['diagnosis']
joined = state['shared_results']['join']
state = action('explore', {'expand': 'R-BEC'})
assert 'E-17' in visible(state)
assert state['diagnosis'] == diagnosis and state['shared_results']['join'] == joined
state = action('explore', {'expand': 'E-17'})
report('expanded_graph', sorted(visible(state)))
state = action('explore', {'collapse': 'R-BEC'})
assert 'E-17' not in visible(state)
assert 'E-17' not in state['exploration']['expanded']
state = action('explore', {'seeds': ['E-17'], 'direction': 'outgoing'})
assert 'E-17' in visible(state) and 'R-BEC' in visible(state)
assert state['filters'] == execution['state']['filters']
report('spatial_checks', 'one hop, explicit expansion, collapse pruning, arbitrary entity seed, direction and evidence independence passed')
action('explore', {'seeds': ['S-BEC'], 'direction': 'both'})
metric = request('execute', {'session_id': sid, 'view': 'metric'})
assert 'join' in metric['result']['reused_nodes']
report('metric_projection', {'rows': len(metric['result']['rows']), 'reused': metric['result']['reused_nodes']})

answer = request(f'session/{sid}/answer')
assert answer['mode'] == 'llm', answer
assert all(s in answer['text'] for s in ('E-17', 'A-03', 'O-09'))
report('deepseek_answer', answer)
before = request(f'session/{sid}')['decision_policy']
draft = request('policy/propose', {'session_id': sid, 'view': 'spatial'})
assert draft['applied'] is False
assert request(f'session/{sid}')['decision_policy'] == before
report('deepseek_policy_draft', {'provider': draft['provider'], 'applied': draft['applied'], 'policy': draft['policy']})
for station,doc,metric in [('S-BEI','D11','氨氮'),('S-BAY','D15','溶解氧'),('S-WEST','D16','总氮')]:
    monitor=request('session',{'question':f'2026 年 8 月 14 日 {station} 的{metric}变化如何？'})
    monitor_id=monitor['session_id']
    scope=monitor['recommended_scope']
    assert scope['stations']==[station],scope
    assert doc in scope['selected_documents'] and 'D1' not in scope['selected_documents']
    request('action',{'session_id':monitor_id,'action':'configure','payload':{'selected_documents':scope['selected_documents'],'stations':scope['stations']}})
    result=request('execute',{'session_id':monitor_id,'view':'time'})['state']
    assert result['diagnosis']['conclusion']['status']=='observed'
    assert not result['diagnosis']['gaps']
    assert len({row['time'] for row in result['shared_results']['join']['observations']})==5
    report('question_driven_monitoring',{'station':station,'documents':scope['selected_documents'],'conclusion':result['diagnosis']['conclusion']['statement']})
report('result', 'PASS')
