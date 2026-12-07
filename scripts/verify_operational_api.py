"""Smoke-test the deployed UniView API without relying on generative text."""
import json
import sys
from urllib.request import Request, urlopen


BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:18081'
sys.stdout.reconfigure(encoding='utf-8')


def call(path, body=None):
    request = Request(
        BASE + '/api/demo/uniview/' + path,
        data=None if body is None else json.dumps(body, ensure_ascii=False).encode(),
        headers={'Content-Type': 'application/json; charset=utf-8'},
    )
    with urlopen(request, timeout=120) as response:
        return json.load(response)


def get(path):
    with urlopen(BASE + path, timeout=120) as response:
        return json.load(response)


def run(question):
    state = call('session', {'question': question})
    scope = state['recommended_scope']
    state = call('action', {'session_id': state['session_id'], 'action': 'configure', 'payload': {
        'selected_documents': scope['selected_documents'], 'stations': scope['stations'],
    }})
    return call('execute', {'session_id': state['session_id'], 'view': 'time'})['state']


graph = get('/api/demo/graph/full')
summary = graph['summary']
assert summary['entity_count'] >= 249
assert summary['relation_count'] >= 225
assert summary['source_triples'] > 1100
assert summary['scope'] == '16-document synthetic ecology demo corpus'

aug14 = run('E-17 于 2026 年 8 月 14 日 05:20 开始排放后，污染羽流经过哪些控制点、何时到达 S-HHXG？')
w14 = next(item for item in aug14['shared_results']['join']['temporal_links'] if item['target'] == 'S-HHXG')
assert w14['expected_window'] == ['09:35', '10:15'] and len(w14['segments']) == 3

aug13 = run('E-17 于 2026 年 8 月 13 日 04:50 开始排放后，何时到达 S-HHXG？')
w13 = next(item for item in aug13['shared_results']['join']['temporal_links'] if item['target'] == 'S-HHXG')
assert w13['expected_window'] == ['09:10', '09:57'] and w13['duration_minutes'] == [260, 307]

monitoring = run('2026 年 8 月 14 日 S-BEC 与 S-HHXG 的 NH3-N、TN 和 DO 变化如何？两个断面的峰值分别在何时，时间上相差多久？')
join = monitoring['shared_results']['join']
assert monitoring['selected_documents'] == ['D1', 'D10']
assert not join['paths'] and not join['temporal_links'] and join['observations']

equipment = run('E-17 的阀门设备编号和流量计编号是什么？')
assert equipment['query_plan']['analysis_kind'] == 'knowledge'
assert equipment['selected_documents'] == ['D2']
equipment_answer = get(f"/api/demo/uniview/session/{equipment['session_id']}/answer")
assert 'FT-17' in equipment_answer['text'] and 'XV-17' in equipment_answer['text']

missing_field = run('P-1 的额定扬程是多少？')
assert missing_field['query_plan']['analysis_kind'] == 'knowledge'
assert missing_field['selected_documents'] == ['D3']
missing_answer = get(f"/api/demo/uniview/session/{missing_field['session_id']}/answer")
assert '未登记 P-1 的额定扬程' in missing_answer['text']

print(json.dumps({
    'result': 'PASS', 'graph': graph['summary'],
    'august_14_window': w14['expected_window'], 'august_13_window': w13['expected_window'],
    'monitoring_documents': monitoring['selected_documents'],
    'equipment_documents': equipment['selected_documents'],
    'record_lookup': 'PASS',
}, ensure_ascii=False))
