"""Regression checks for the operational corpus and UniView repair plan."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.audit_document_graph import audit_current
from src.services import uniview as u


class OperationalCorpusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.save = patch.object(u, 'RUN_DIR', Path(self.tmp.name))
        self.save.start()

    def tearDown(self):
        self.save.stop()
        self.tmp.cleanup()

    def run_question(self, question):
        state = u.create_session(question)
        scope = state['recommended_scope']
        state = u.apply_action(state['session_id'], 'configure', {
            'selected_documents': scope['selected_documents'],
            'stations': scope['stations'],
        })
        return u.execute(state['session_id'], 'time')['state']

    def test_corpus_integrity_and_spatial_registration(self):
        data, schema = u._load()
        report = audit_current(data, schema)
        self.assertEqual(report['issues'], [])
        self.assertEqual(report['documents'], 16)
        self.assertGreaterEqual(report['entities'], 249)
        self.assertGreaterEqual(report['relations'], 225)
        self.assertGreater(report['facts'], 1100)
        self.assertTrue(all(not item['missing_lines'] for item in report['coverage'].values()))

    def test_every_document_line_has_a_retrievable_record_triple(self):
        data, _ = u._load()
        record_text = {
            row['subject']: row['object']
            for row in data['triple_records'] if row['predicate'] == 'recordText'
        }
        for document in data['documents']:
            doc_id = document['id']
            for line_number, line in enumerate(document['chunks'][0]['text'].splitlines(), start=1):
                line = line.strip()
                if not line or line.startswith('#') or line.startswith('| 日期') or set(line) <= {'|', '-', ' ', ':'}:
                    continue
                self.assertEqual(record_text.get(f'REC:{doc_id}:L{line_number}'), line)

    def test_record_lookup_uses_exact_line_and_never_substitutes_a_missing_field(self):
        state = self.run_question('P-1 的额定扬程是多少？')
        answer = u.answer_question(state['session_id'])
        self.assertEqual(state['query_plan']['analysis_kind'], 'knowledge')
        self.assertEqual(state['selected_documents'], ['D3'])
        self.assertIn('未登记 P-1 的额定扬程', answer['text'])
        self.assertIn('55 kW 潜水泵 P-1 和 P-2', answer['text'])

    def test_equipment_lookup_uses_the_document_record_not_monitoring_workflow(self):
        state = self.run_question('E-17 的阀门设备编号和流量计编号是什么？')
        answer = u.answer_question(state['session_id'])
        self.assertEqual(state['query_plan']['analysis_kind'], 'knowledge')
        self.assertEqual(state['selected_documents'], ['D2'])
        self.assertIn('流量计 FT-17', answer['text'])
        self.assertIn('切断阀 XV-17', answer['text'])

    def test_august_14_source_window_uses_three_segments(self):
        state = self.run_question(
            'E-17 于 2026 年 8 月 14 日 05:20 开始排放后，污染羽流经过哪些控制点、何时到达 S-HHXG？'
        )
        windows = state['shared_results']['join']['temporal_links']
        target = next(item for item in windows if item['target'] == 'S-HHXG')
        self.assertEqual(target['expected_window'], ['09:35', '10:15'])
        self.assertEqual(target['duration_minutes'], [255, 295])
        self.assertEqual(len(target['segments']), 3)

    def test_august_13_window_never_reuses_august_14_hydrology(self):
        state = self.run_question(
            'E-17 于 2026 年 8 月 13 日 04:50 开始排放后，何时到达 S-HHXG？'
        )
        target = next(item for item in state['shared_results']['join']['temporal_links']
                      if item['target'] == 'S-HHXG')
        self.assertEqual(target['expected_window'], ['09:10', '09:57'])
        self.assertEqual(target['duration_minutes'], [260, 307])

    def test_august_13_process_window_includes_the_1000_observation(self):
        state = self.run_question(
            '2026 年 8 月 13 日 S-HHXG 的氨氮异常是否与上游排口排放有关？'
        )
        target = next(item for item in state['shared_results']['join']['temporal_links']
                      if item['source'] == 'E-17' and item['target'] == 'S-HHXG')
        self.assertEqual(target['expected_window'], ['09:10', '09:57'])
        self.assertEqual(target['process_window'], ['09:10', '10:37'])
        self.assertEqual(target['status'], 'matched')
        self.assertEqual(target['match_basis'], 'discharge_process')
        self.assertEqual(target['matched_sampling_times'], ['10:00'])
        self.assertEqual(target['leading_nearest_observation'], {
            'time': '10:00',
            'timestamp': '2026-08-13T10:00:00',
            'position': 'after',
            'gap_minutes': 3,
        })
        self.assertEqual(target['sampling_interval_minutes'], 120)

    def test_process_facilities_have_explicit_enterprise_ownership_and_flow_links(self):
        data, _ = u._load()
        triples = {(row['subject'], row['predicate'], row['object']) for row in data['triple_records']}
        enterprise = '滨河精细化工有限公司'
        self.assertIn(('厂内处理系统', 'belongsToEnterprise', enterprise), triples)
        self.assertIn(('末端调节池', 'belongsToEnterprise', enterprise), triples)
        self.assertIn(('E-17', 'belongsToEnterprise', enterprise), triples)
        self.assertIn(('末端调节池', 'routesTo', '厂内处理系统'), triples)
        self.assertIn(('厂内处理系统', 'routesTo', '生化单元'), triples)

    def test_all_named_operational_assets_have_an_operator_or_owner_chain(self):
        data, _ = u._load()
        triples = {(row['subject'], row['predicate'], row['object']) for row in data['triple_records']}
        self.assertIn(('O-09', 'operatedBy', '老城区排水管理所'), triples)
        self.assertIn(('O-09', 'hasFacility', 'P-1'), triples)
        self.assertIn(('O-09', 'hasFacility', 'P-2'), triples)
        self.assertIn(('A-03', 'operatedBy', '农田水务站'), triples)
        self.assertIn(('A-03', 'hasFacility', 'Q-A03'), triples)
        self.assertIn(('P-01', 'operatedBy', '园区综合监控平台'), triples)
        self.assertIn(('P-01', 'hasFacility', 'MET-P01-02'), triples)
        self.assertIn(('P-02', 'operatedBy', '滨河工业园运行管理中心'), triples)
        self.assertIn(('P-02', 'hasFacility', 'P-02 雨水提升井'), triples)
        self.assertIn(('E-99', 'belongsToEnterprise', '西部园区污水处理厂'), triples)
        self.assertIn(('西部园区污水处理厂', 'hasFacility', 'E-99'), triples)

    def test_source_investigation_shows_complete_path_and_explicit_station_roles(self):
        state = self.run_question(
            '2026 年 8 月 14 日 S-BEC 的氨氮异常是否与上游排口排放有关？请检查河网路径、排放与监测时间，并比较相关指标。'
        )
        self.assertTrue(state['exploration']['include_evidence_paths'])
        labels = {node['label'] for node in state['spatial_exploration']['nodes']}
        self.assertTrue({'E-17', 'A-03', 'R-BEC', 'S-BEC'}.issubset(labels))
        coverage = {item['station']: item for item in state['recommended_scope']['station_coverage']}
        self.assertEqual(coverage['S-UP1']['role'], 'upstream_control')
        self.assertEqual(coverage['S-BEC']['role'], 'target')
        self.assertEqual(coverage['S-HHXG']['role'], 'downstream_validation')
        self.assertEqual(coverage['S-HHXG']['metric_sample_times']['observedNH3N'], 10)

    def test_candidate_source_selection_recomputes_comparison(self):
        state = self.run_question(
            '2026 年 8 月 14 日 S-BEC 的氨氮异常是否与上游排口排放有关？请检查河网路径、排放与监测时间，并比较相关指标。'
        )
        self.assertIn('P-02', state['filters']['candidate_sources'])
        state = u.apply_action(state['session_id'], 'configure', {
            'candidate_sources': ['E-17', 'P-02'],
        })
        state = u.execute(state['session_id'], 'spatial')['state']
        self.assertEqual(state['filters']['candidate_sources'], ['E-17', 'P-02'])
        candidates = state['diagnosis']['assessment']['candidates']
        self.assertEqual({item['source'] for item in candidates}, {'E-17', 'P-02'})

    def test_added_comparison_stations_remain_visible_in_river_graph(self):
        state = self.run_question(
            '2026 年 8 月 14 日 S-BEC 的氨氮异常是否与上游排口排放有关？请检查河网路径、排放与监测时间，并比较相关指标。'
        )
        state = u.apply_action(state['session_id'], 'add_stations', {
            'stations': ['S-UP1', 'S-HHXG'],
        })
        state = u.execute(state['session_id'], 'spatial')['state']
        labels = {node['label'] for node in state['spatial_exploration']['nodes']}
        self.assertTrue({'S-UP1', 'S-HHXG'}.issubset(labels))
        self.assertEqual(state['exploration']['comparison_stations'], ['S-HHXG', 'S-UP1'])

    def test_monitoring_question_does_not_run_source_attribution(self):
        state = self.run_question(
            '2026 年 8 月 14 日 S-BEC 与 S-HHXG 的 NH3-N、TN 和 DO 变化如何？两个断面的峰值分别在何时，时间上相差多久？'
        )
        join = state['shared_results']['join']
        self.assertEqual(state['query_plan']['analysis_kind'], 'monitoring')
        self.assertEqual(state['selected_documents'], ['D1', 'D10'])
        self.assertEqual(join['paths'], [])
        self.assertEqual(join['temporal_links'], [])
        self.assertTrue(join['observations'])

    def test_downstream_pump_station_is_excluded_with_same_day_no_backflow_record(self):
        state = self.run_question(
            '2026 年 8 月 14 日 S-BEC 的氨氮异常是否与上游排口排放有关？请检查河网路径、排放与监测时间，并比较相关指标。'
        )
        o09 = next(item for item in state['diagnosis']['assessment']['candidates'] if item['source'] == 'O-09')
        self.assertEqual(o09['status'], 'excluded')
        self.assertTrue(any('水文记录明确没有倒灌' in item['text'] for item in o09['opposing']))

    def test_session_starts_with_the_recommended_scope(self):
        state = u.create_session('2026 年 8 月 14 日 S-BEC 与 S-HHXG 的 NH3-N、TN 和 DO 变化如何？')
        self.assertEqual(state['selected_documents'], state['recommended_scope']['selected_documents'])
        self.assertEqual(state['selected_documents'], ['D1', 'D10'])

    def test_scope_change_requires_fresh_ontology_confirmation(self):
        state = u.create_session('2026 年 8 月 14 日 S-BEC 的氨氮异常是否与上游排口有关？')
        scope = state['recommended_scope']
        state = u.apply_action(state['session_id'], 'configure', {
            'selected_documents': scope['selected_documents'], 'stations': scope['stations'],
        })
        state = u.apply_action(state['session_id'], 'configure', {
            'time_start': '2026-08-14T00:00', 'time_end': '2026-08-14T23:59',
        })
        self.assertIsNone(state['ontology_confirmation'])

    def test_answer_rejects_hallucinated_identifier(self):
        evidence = {'paths': [{'nodes': ['E-17', 'S-BEC']}], 'evidence_documents': ['D1']}
        self.assertEqual(u._unverified_answer_entities('E-17 与 S-BEC 的关系', evidence), set())
        self.assertEqual(u._unverified_answer_entities('XV-17 与 S-BEC 的关系', evidence), {'XV-17'})

    def test_answer_rejects_equipment_as_discharge_subject(self):
        evidence = {
            'entity_registry': {
                'E-17': {'type': 'DischargeOutlet', 'role': '排放主体'},
                'XV-17': {'type': 'Valve', 'role': '阀门设备'},
            },
        }
        invalid = 'XV-17 于 05:20 开启并以 4200 m³/h 排放。'
        valid = 'E-17 排口在 XV-17 阀门开启后于 05:20 开始排放，时段流量为 4200 m³/h。'
        self.assertEqual(u._invalid_answer_entity_roles(invalid, evidence), {'XV-17 被写为排放主体'})
        self.assertEqual(u._invalid_answer_entity_roles(valid, evidence), set())


if __name__ == '__main__':
    unittest.main()
