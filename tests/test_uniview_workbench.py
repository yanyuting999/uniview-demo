"""Behavioral checks: scope changes, true operator reuse and cumulative travel."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from src.services import uniview as u


class InvestigationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.save = patch.object(u, 'RUN_DIR', Path(self.tmp.name))
        self.save.start()
        self.state = u.create_session('2026 年 8 月 14 日 S-BEC 的氨氮异常是否与上游排口有关？')
        self.sid = self.state['session_id']
        u.apply_action(self.sid, 'configure', {'selected_documents':['D1','D2','D5','D6','D8'], 'stations':['S-BEC','S-HHXG']})

    def tearDown(self):
        self.save.stop()
        self.tmp.cleanup()

    def test_multisegment_time_and_source_gap(self):
        r = u.execute(self.sid, 'time')['result']
        window = next(w for w in r['temporal_links'] if w['target']=='S-HHXG')
        self.assertEqual(window['expected_window'], ['09:35','10:15'])
        self.assertEqual(len(window['segments']), 2)
        u.apply_action(self.sid, 'configure', {'selected_documents':['D1','D2','D6','D8']})
        r = u.execute(self.sid,'spatial')
        self.assertEqual(r['result']['paths'], [])
        self.assertIn('D5', r['state']['diagnosis']['gaps'][0]['documents'])
        self.assertEqual(r['state']['shared_results']['join']['temporal_links'], [])

    def test_relation_switch_and_undo(self):
        r = u.execute(self.sid,'spatial')
        self.assertTrue(r['result']['paths'])
        relations=[x for x in self.state['query_plan']['active_relations'] if x!='upstreamOf']
        u.apply_action(self.sid,'configure',{'active_relations':relations})
        r = u.execute(self.sid,'spatial')
        self.assertEqual(r['result']['paths'], [])
        u.apply_action(self.sid,'undo',{})
        self.assertTrue(u.execute(self.sid,'spatial')['result']['paths'])

    def test_real_shared_reuse_and_view_reuse(self):
        u.execute(self.sid, 'time')
        with patch.object(u,'_join_evidence',side_effect=AssertionError('join must be reused')):
            r = u.execute(self.sid,'metric')['result']
            self.assertEqual(r['reused_nodes'], ['scan','semantic-map','valid-filter','join'])
        with patch.object(u,'_run_view',side_effect=AssertionError('view must be reused')):
            r=u.execute(self.sid,'metric')['result']
            self.assertIn('metric',r['reused_nodes'])
            self.assertEqual(r['computed_nodes'],[])

    def test_time_filter_invalidates_only_dependents(self):
        before=u.execute(self.sid,'time')['result']
        u.apply_action(self.sid,'configure',{'time_start':'2026-08-14T10:00','time_end':'2026-08-14T12:00'})
        after=u.execute(self.sid,'time')['result']
        self.assertLess(len(after['rows']),len(before['rows']))
        self.assertEqual(after['reused_nodes'],['scan','semantic-map'])
        self.assertTrue(all('10:00' <= r['time'][11:] <= '12:00' for r in after['rows']))
        self.assertEqual(set(self.state['views']),{'time'})

    def test_data_change_invalidates_scan(self):
        u.execute(self.sid,'spatial')
        data,schema=u._load()
        data['triple_records'][0]['object']='changed'
        with patch.object(u,'_load',return_value=(data,schema)):
            r=u.execute(self.sid,'spatial')['result']
        self.assertIn('scan',r['computed_nodes'])
        self.assertIn('join',r['computed_nodes'])

    def test_published_evidence_epoch_quarantines_old_views_and_answers(self):
        u.execute(self.sid, 'time')
        before = self.state['last_executed_evidence']['fingerprint']
        data, schema = u._load()
        data['documents'][0]['revision'] = 'published-revision-for-epoch-test'
        with patch.object(u, '_load', return_value=(data, schema)):
            invalidation = u.clear_cache('test publication')
            stale = u.get_session(self.sid)
            self.assertGreaterEqual(invalidation['invalidated_sessions'], 1)
            self.assertEqual(stale['status'], 'evidence_stale')
            self.assertTrue(stale['staleness']['requires_reexecution'])
            self.assertNotEqual(stale['staleness']['current_fingerprint'], before)
            self.assertEqual(stale['views'], {})
            self.assertEqual(stale['shared_results'], {})
            with self.assertRaisesRegex(ValueError, 'published ontology changed'):
                u.answer_question(self.sid)
            rerun = u.execute(self.sid, 'time')
        self.assertIsNone(rerun['state']['staleness'])
        self.assertEqual(rerun['result']['evidence_epoch']['fingerprint'], rerun['state']['last_executed_evidence']['fingerprint'])

    def test_question_does_not_inject_expected_entity(self):
        data,schema=u._load()
        p=u._ontology_plan('S-HHXG 的总氮变化',data,schema)
        self.assertEqual(p['end_terms'],['S-HHXG'])
        self.assertEqual(p['target_entities'],['S-HHXG'])
        self.assertIn('E-99',p['start_terms'])

    def test_default_retrieval_closes_spatiotemporal_evidence_chain(self):
        state=u.create_session('2026 年 8 月 14 日 S-BEC 的氨氮异常是否与上游排口排放有关？请检查河网路径、排放与监测时间，并比较相关指标。')
        self.assertLessEqual(len(state['selected_documents']),5)
        self.assertIn('D5',state['selected_documents'])
        self.assertTrue({'D1','D2','D5','D6'}.issubset(state['selected_documents']))
        self.assertTrue(any('D5' in note for note in state['selection_notes']))
        result=u.execute(state['session_id'],'time')
        diagnosis=result['state']['diagnosis']
        self.assertEqual(diagnosis['conclusion']['status'],'supported')
        self.assertIn('05:55–06:05',diagnosis['conclusion']['statement'])
        self.assertTrue({'D1','D2','D5','D6'}.issubset(diagnosis['conclusion']['evidence']))
        self.assertEqual(diagnosis['gaps'],[])

    def test_execution_history_exposes_stage_results_and_conclusion_summary(self):
        result=u.execute(self.sid,'spatial')
        outputs=result['state']['history'][-1]['stage_outputs']
        self.assertEqual(set(outputs),{'scan','semantic-map','valid-filter','join','spatial'})
        self.assertGreater(outputs['scan']['count'],0)
        self.assertIn('observations',outputs['join'])
        summary=u.summarize_conclusion(self.sid)
        self.assertIn(summary['mode'],{'llm','diagnostic_summary'})
        self.assertTrue(summary['text'])
        self.assertEqual(result['state']['diagnosis']['conclusion']['llm_summary'],summary)

    def test_question_answer_uses_evidence_citations_and_persists(self):
        u.execute(self.sid, 'time')
        generated = ('E-17 与 S-BEC 存在可复核的关联线索，但当前证据不能证明排放导致异常。[D1]', 'test-llm')
        with patch.object(u, '_generate_answer_text', return_value=generated) as generate:
            answer = u.answer_question(self.sid)
        self.assertEqual(answer['mode'], 'llm')
        self.assertEqual(answer['citations'], ['D1'])
        self.assertIn(self.state['question'], generate.call_args.args[0])
        self.assertIn('E-17', generate.call_args.args[0])
        saved = (Path(self.tmp.name) / f'{self.sid}.json').read_text(encoding='utf-8')
        self.assertIn('llm_answer', saved)
        with patch.object(u, '_generate_answer_text', side_effect=AssertionError('answer should use cache')):
            self.assertEqual(u.answer_question(self.sid), answer)

    def test_question_answer_rejects_unknown_citations_and_falls_back(self):
        u.execute(self.sid, 'spatial')
        with patch.object(u, '_generate_answer_text', return_value=('有证据支持该判断。[D99]', 'test-llm')):
            answer = u.answer_question(self.sid)
        self.assertEqual(answer['mode'], 'rule_fallback')
        self.assertIn('不能据此证明排放导致异常', answer['text'])
        self.assertTrue(set(answer['citations']).issubset(set(self.state['diagnosis']['conclusion']['evidence'])))

    def test_answer_number_validation_allows_rounding_but_rejects_new_values(self):
        evidence={'fraction':0.119048,'concentration':19.954,'sample':2.86}
        self.assertEqual(u._unverified_answer_numbers('约 0.119，浓度 19.95 和 2.860。',evidence),set())
        self.assertEqual(u._unverified_answer_numbers('浓度 19.96，比例 11.9，值 999。',evidence),{'19.96','11.9','999'})

    def test_composite_station_label_is_not_a_station_match(self):
        data,_=u._load()
        paths=u._graph_paths(data,{'O-09'},{'S-BEC'},allowed_relations={x['id'] for x in data['ontology_catalog']['relations']})
        self.assertFalse(any(path['nodes'][-1]=='S-BEC|S-HHXG' for path in paths))

    def test_invalid_time_is_atomic(self):
        original=self.state['filters'].copy()
        with self.assertRaises(ValueError):
            u.apply_action(self.sid,'configure',{'time_start':'2026-08-15T00:00'})
        self.assertEqual(self.state['filters'],original)

    def select_everything(self):
        data, _ = u._load()
        stations = [e['label'] for e in data['entities'] if u._entity_type(data, e['id']) == 'MonitoringStation']
        u.apply_action(self.sid, 'configure', {'selected_documents': [d['id'] for d in data['documents']], 'stations': stations})
        return u.execute(self.sid, 'time')['state']['diagnosis']

    def test_all_selected_compares_alternatives_and_keeps_original_target(self):
        diagnosis = self.select_everything()
        assessment = diagnosis['assessment']
        self.assertEqual(assessment['target_stations'], ['S-BEC'])
        self.assertIn('2.86 mg/L', diagnosis['conclusion']['statement'])
        self.assertNotIn('3.08 mg/L', diagnosis['conclusion']['statement'])
        candidates = {c['source']: c for c in assessment['candidates']}
        self.assertEqual(candidates['E-17']['status'], 'supported')
        self.assertEqual(candidates['E-17']['support_count'], 4)
        self.assertEqual(candidates['O-09']['status'], 'excluded')
        self.assertEqual(candidates['A-03']['status'], 'downgraded')
        self.assertIsNone(candidates['A-03']['support_dimensions']['travel_time'])
        self.assertIsNone(candidates['A-03']['support_dimensions']['conductivity'])
        self.assertTrue(candidates['A-03']['comparison'])
        self.assertFalse(any('缺少可用混合参数' in r['text'] for r in candidates['A-03']['supporting'] + candidates['A-03']['opposing']))
        self.assertIn('同步对照已经纳入', str(candidates['A-03']))
        self.assertIn('<90', str(candidates['O-09']))
        self.assertTrue({'D11','D12','D13','D14','D15','D16'}.issubset({d['id'] for d in assessment['excluded_documents']}))

    def test_conflicts_are_calculated_not_hidden_by_fingerprint_match(self):
        self.select_everything()
        data,schema=u._load()
        for row in data['triple_records']:
            if row['predicate']=='NH3N_TN_Ratio' and row['subject'].startswith('S-BEC:2026-08-14T06'):
                row['object']='0.61'
            elif row['predicate']=='NH3N_TN_Ratio' and row['subject'].startswith('S-HHXG:'):
                row['object']='0.60'
            elif row['predicate']=='dischargeFlow':
                row['object']='42'
            elif row['predicate']=='dischargeNH3N':
                row['object']='18.4'
        with patch.object(u,'_load',return_value=(data,schema)):
            diagnosis=u.execute(self.sid,'time')['state']['diagnosis']
        conflicts = diagnosis['assessment']['conflicts']
        self.assertGreaterEqual(len([c for c in conflicts if c['kind'] == 'ratio']), 2)
        self.assertIn('0.427', str(conflicts))
        self.assertIn('0.493', str(conflicts))
        self.assertIn('0.022 mg/L', str(conflicts))
        self.assertIn('2.31 mg/L', str(conflicts))
        self.assertIn('全断面均匀混合', str(conflicts))
        self.assertEqual(diagnosis['gaps'], [])

    def test_all_event_documents_and_control_observations_reach_model(self):
        self.select_everything()
        with patch.object(u, '_generate_answer_text', return_value=('范围内的证据已比较。[D1]', 'test')) as generate:
            u.answer_question(self.sid)
        import json
        evidence = json.loads(generate.call_args.args[0].split('\n', 1)[1])
        self.assertTrue({'D3','D4','D7','D8','D10'}.issubset(evidence['evidence_documents']))
        self.assertFalse({'D11','D12','D13','D14','D15'} & set(evidence['evidence_documents']))
        self.assertTrue(any(o['station']=='S-UP1' and o['time'].endswith('06:00') for o in evidence['observations']))
        self.assertTrue(any(o['metric']=='followupDO' for o in evidence['observations']))

    def test_exclusion_requires_documented_direction_and_no_backflow(self):
        self.select_everything()
        u.apply_action(self.sid, 'configure', {'selected_documents': ['D1','D2','D3','D4','D5','D7','D8']})
        diagnosis = u.execute(self.sid, 'time')['state']['diagnosis']
        pump = next(c for c in diagnosis['assessment']['candidates'] if c['source']=='O-09')
        self.assertNotEqual(pump['status'], 'excluded')
        self.assertFalse(any(c['kind']=='load' for c in diagnosis['assessment']['conflicts']))

    def test_revised_synthetic_scenario_is_consistent_and_dilution_is_explicit(self):
        diagnosis=self.select_everything()
        self.assertEqual(diagnosis['assessment']['conflicts'],[])
        check=diagnosis['assessment']['load_checks'][0]
        self.assertEqual(check['status'],'no_order_gap')
        self.assertAlmostEqual(check['estimate'],2.375,places=3)
        source=diagnosis['assessment']['candidates'][0]
        self.assertIn('预测 2.000',str(source))
        self.assertIn('预测 176.000',str(source))
        self.assertIn('0.119048',str(source))

    def test_explicit_source_question_still_compares_alternative_hypotheses(self):
        self.select_everything()
        self.state['question']='2026 年 8 月 14 日 E-17 是否导致 S-BEC 氨氮异常？'
        self.state['query_plan']['start_terms']=['E-17']
        self.state.pop('diagnosis', None)
        diagnosis=u.execute(self.sid, 'time')['state']['diagnosis']
        candidates={c['source']:c for c in diagnosis['assessment']['candidates']}
        self.assertEqual(candidates['O-09']['status'],'excluded')
        self.assertEqual(candidates['A-03']['support_count'],1)

    def test_fingerprint_excerpt_is_reanchored_to_actual_target_paragraph(self):
        self.select_everything()
        claim=next(c for c in self.state['claims'] if c['triple_id']=='T0090')
        self.assertIn('S-BEC 06:00',claim['evidence'])
        self.assertIn('0.427',claim['evidence'])

    def test_policy_changes_classification_reuses_query_and_undo_restores(self):
        from copy import deepcopy
        self.select_everything()
        original=deepcopy(self.state['decision_policy'])
        edited=deepcopy(original)
        edited['candidate_rules'][1]['all'][-1]['value']=5
        edited['conclusion_rules'][0]['enabled']=False
        u.apply_action(self.sid,'configure',{'decision_policy':edited})
        with patch.object(u,'_join_evidence',side_effect=AssertionError('policy does not invalidate query')):
            result=u.execute(self.sid,'time')
        self.assertEqual(result['state']['diagnosis']['conclusion']['status'],'qualified')
        candidate=result['state']['diagnosis']['assessment']['candidates'][0]
        self.assertNotEqual(candidate['status'],'supported')
        self.assertEqual(candidate['decision']['trace'][1]['conditions'][-1]['result'],'failed')
        u.apply_action(self.sid,'undo',{})
        self.assertEqual(self.state['decision_policy'],original)
        self.assertEqual(u.execute(self.sid,'time')['state']['diagnosis']['conclusion']['status'],'supported')

    def test_policy_unknown_and_invalid_edits_do_not_create_exclusion(self):
        from src.services import investigation_policy as p
        from copy import deepcopy
        result=p.evaluate(p.load(),'candidate_rules',{'downstream_no_backflow':None})
        self.assertEqual(result['status'],'unresolved')
        self.assertEqual(result['trace'][0]['result'],'unknown')
        original=deepcopy(self.state['decision_policy'])
        invalid=deepcopy(original);invalid['parameters']['ratio_tolerance']=-1
        with self.assertRaises(ValueError):
            u.apply_action(self.sid,'configure',{'decision_policy':invalid,'stations':['S-UP1']})
        self.assertEqual(self.state['decision_policy'],original)
        self.assertNotEqual(self.state['filters']['stations'],['S-UP1'])

    def test_deepseek_policy_is_validated_draft_and_not_auto_applied(self):
        import json
        from copy import deepcopy
        original=deepcopy(self.state['decision_policy'])
        proposal=deepcopy(original);proposal['parameters']['load_gap_factor']=20
        with patch.object(u,'_generate_answer_text',return_value=(json.dumps(proposal),'test-deepseek')):
            result=u.propose_policy(self.sid)
        self.assertFalse(result['applied'])
        self.assertEqual(result['policy']['parameters']['load_gap_factor'],20)
        self.assertEqual(self.state['decision_policy'],original)

    def test_policy_boolean_error_is_repaired_without_weakening_validation(self):
        import json
        from copy import deepcopy
        original=deepcopy(self.state['decision_policy'])
        invalid=deepcopy(original)
        invalid['candidate_rules'][0]['all']=[{'fact':'downstream_no_backflow','op':'gte','value':1}]
        with patch.object(u,'_generate_answer_text',side_effect=[(json.dumps(invalid),'deepseek'),(json.dumps(original),'deepseek')]) as generate:
            result=u.propose_policy(self.sid)
        self.assertEqual(result['generation_attempts'],2)
        self.assertEqual(result['validation_repairs'],1)
        self.assertFalse(result['applied'])
        self.assertEqual(self.state['decision_policy'],original)
        first,repair=[call.args[0] for call in generate.call_args_list]
        self.assertIn('fact_contract',first)
        self.assertIn('downstream_no_backflow',repair)
        self.assertIn('布尔事实只支持 eq true/false',repair)

    def test_policy_invalid_replies_stop_after_bounded_repairs(self):
        from copy import deepcopy
        original=deepcopy(self.state['decision_policy'])
        with patch.object(u,'_generate_answer_text',return_value=('not JSON','deepseek')) as generate:
            with self.assertRaisesRegex(ValueError,'3 次生成与校验'):
                u.propose_policy(self.sid)
        self.assertEqual(generate.call_count,3)
        self.assertEqual(self.state['decision_policy'],original)

    def test_unrelated_question_never_falls_back_to_event_even_if_all_sources_selected(self):
        self.select_everything()
        old_answer=u.get_session(self.sid)['diagnosis']['conclusion']['statement']
        state=u.create_session('如何制作巧克力蛋糕？')
        self.assertEqual(state['query_plan']['scope_status'],'unmatched')
        self.assertEqual(state['selected_documents'],[])
        self.assertEqual(state['recommended_scope']['stations'],[])
        self.assertEqual(state['exploration']['seeds'],[])
        data,_=u._load()
        u.apply_action(state['session_id'],'configure',{'selected_documents':[d['id'] for d in data['documents']],'stations':['S-BEC']})
        for view in ('spatial','time','metric','relation'):
            returned=u.execute(state['session_id'],view)['state']
            self.assertEqual(returned['shared_results']['join']['observations'],[])
            self.assertEqual(returned['shared_results']['join']['paths'],[])
            self.assertEqual(returned['spatial_exploration']['nodes'],[])
            self.assertEqual(returned['diagnosis']['assessment']['candidates'],[])
        with patch.object(u,'_generate_answer_text',side_effect=AssertionError('no unrelated model answer')):
            answer=u.answer_question(state['session_id'])
        self.assertEqual(answer['mode'],'scope_response')
        self.assertEqual(answer['citations'],[])
        self.assertNotIn('S-BEC',answer['text'])
        self.assertNotIn(old_answer,answer['text'])

    def test_scope_requires_target_but_allows_explicit_aggregate(self):
        for question,status in [('氨氮的监测变化如何？','needs_target'),('S-UNKNOWN 的氨氮变化如何？','unmatched')]:
            state=u.create_session(question)
            self.assertEqual(state['query_plan']['scope_status'],status)
            self.assertEqual(state['selected_documents'],[])
        state=u.create_session('所有断面的氨氮变化如何？')
        self.assertEqual(state['query_plan']['scope_status'],'ready')
        self.assertTrue({'S-BEC','S-BAY','S-WEST'}.issubset(state['query_plan']['end_terms']))
        self.assertTrue(state['recommended_scope']['selected_documents'])

    def test_two_named_stations_are_parsed_and_keep_every_two_hop_spatial_link(self):
        question = ('On 14 August 2026, was the NH3-N anomaly at S-BEC and '
                    'S-HHXGrelated to an upstream discharge outlet? Check the river-network path, '
                    'discharge timing, monitoring observations, and related indicators.')
        state = u.create_session(question)
        self.assertTrue({'S-BEC', 'S-HHXG'}.issubset(state['query_plan']['target_entities']))
        self.assertEqual(set(state['query_plan']['end_terms']), {'S-BEC', 'S-HHXG'})
        self.assertEqual(set(state['recommended_scope']['stations']), {'S-BEC', 'S-HHXG'})
        u.execute(state['session_id'], 'spatial')
        graph = state['spatial_exploration']
        nodes = {node['id']: node for node in graph['nodes']}
        self.assertTrue({'S-BEC', 'S-HHXG'}.issubset({node['label'] for node in nodes.values()}))
        self.assertTrue(all(link['property'] in u.RIVER_GRAPH_RELATIONS for link in graph['links']))
        data, _ = u._load()
        expected = {edge['id'] for edge in data['relations']
            if edge['property'] in u.RIVER_GRAPH_RELATIONS
            and edge['source'] in nodes and edge['target'] in nodes}
        self.assertEqual({link['id'] for link in graph['links']}, expected)
        self.assertTrue(all(node['spatial_hops'] <= 2 for node in nodes.values()))

    def test_spatial_overlay_includes_excluded_candidate_with_registered_interval_context(self):
        scope=self.state['recommended_scope']
        u.apply_action(self.sid,'configure',{'selected_documents':scope['selected_documents'],'stations':scope['stations']})
        u.apply_action(self.sid,'explore',{'include_evidence_paths':True})
        state=u.execute(self.sid,'spatial')['state']
        graph=state['spatial_exploration']
        nodes={n['label']:n for n in graph['nodes']}
        self.assertTrue({'A-03','O-09','E-17'}.issubset(nodes))
        self.assertNotIn('S-BEC|S-HHXG',nodes)
        self.assertNotIn('精细化工车间末端调节池',nodes)
        self.assertEqual(nodes['O-09']['investigation']['status'],'excluded')
        self.assertTrue(nodes['O-09']['investigation']['opposing'])
        context=[edge for edge in graph['links'] if edge.get('context_only') and edge['source']==nodes['O-09']['id']]
        self.assertTrue(context)
        self.assertTrue(all(edge['property']=='entersBetween' for edge in context))
        self.assertTrue(any(edge['target']==nodes['S-BEC']['id'] for edge in context))
        self.assertFalse(any(p['nodes'][0]=='O-09' and p['nodes'][-1]=='S-BEC' for p in state['shared_results']['join']['paths']))
        u.apply_action(self.sid,'explore',{'expand':'O-09'})
        self.assertEqual(state['diagnosis']['assessment']['candidates'],u.get_session(self.sid)['diagnosis']['assessment']['candidates'])

    def test_fixture_graph_links_and_source_anchors_agree(self):
        data,_=u._load()
        nodes={n['id']:n['label'] for n in data['entities']}
        edges={e['triple_id']:e for e in data['relations']}
        for row in data['triple_records']:
            self.assertEqual(nodes[edges[row['triple_id']]['target']],row['object'])
            if row['source_document'].startswith(('D2_','D7_')) and row.get('object_type')=='number':
                self.assertIn(row['object'].lstrip('<'),row['evidence'])

    def test_spatial_exploration_expands_only_explicit_frontier_and_collapses(self):
        self.select_everything()
        labels=lambda:{n['label'] for n in self.state['spatial_exploration']['nodes']}
        self.assertTrue({'S-BEC','R-BEC','S-UP1','S-HHXG'}.issubset(labels()))
        self.assertNotIn('E-17',labels())
        filters=self.state['filters'].copy()
        diagnosis=self.state['diagnosis']
        u.apply_action(self.sid,'explore',{'expand':'R-BEC'})
        self.assertIn('E-17',labels())
        node=next(n for n in self.state['spatial_exploration']['nodes'] if n['label']=='E-17')
        self.assertEqual(node['visibility_reasons'][0]['from'],'R-BEC')
        u.apply_action(self.sid,'explore',{'expand':'E-17'})
        self.assertIn('精细化工车间末端调节池',labels())
        u.apply_action(self.sid,'explore',{'collapse':'R-BEC'})
        self.assertNotIn('E-17',labels())
        self.assertNotIn('E-17',self.state['exploration']['expanded'])
        self.assertEqual(self.state['filters'],filters)
        self.assertIs(self.state['diagnosis'],diagnosis)

    def test_spatial_direction_any_entity_seed_overlay_and_hidden_expansion(self):
        self.select_everything()
        labels=lambda:{n['label'] for n in self.state['spatial_exploration']['nodes']}
        u.apply_action(self.sid,'explore',{'direction':'outgoing'})
        self.assertIn('S-HHXG',labels())
        self.assertNotIn('R-BEC',labels())
        with self.assertRaises(ValueError):
            u.apply_action(self.sid,'explore',{'expand':'E-99'})
        u.apply_action(self.sid,'explore',{'seeds':['E-17'],'direction':'both'})
        self.assertIn('R-BEC',labels())
        self.assertNotIn('S-BEC',labels())
        u.apply_action(self.sid,'explore',{'seeds':['S-BEC'],'include_evidence_paths':True})
        self.assertIn('E-17',labels())
        self.assertEqual(self.state['exploration']['expanded'],[])

    def test_observation_scope_uses_fields_without_timestamp_identifier(self):
        self.select_everything()
        data,schema=u._load()
        original='S-BEC:2026-08-14T06:00:00'
        for row in data['triple_records']:
            if row['subject']==original:
                row['subject']='OBS-001'
        data['entities'].append({'id':'OBS-001','label':'OBS-001','kind':'Entity','properties':[{'class':'Observation'}]})
        with patch.object(u,'_load',return_value=(data,schema)):
            diagnosis=u.execute(self.sid,'time')['state']['diagnosis']
            observations=self.state['shared_results']['join']['observations']
            self.assertTrue(any(o['station']=='S-BEC' and o['value']==2.86 for o in observations))
            claim=next(c for c in self.state['claims'] if c['subject']=='OBS-001' and c['predicate']=='observedNH3N')
            self.assertEqual(claim['scope_context']['basis'],'observedAt / observedAtStation 字段')
            window=next(w for w in self.state['shared_results']['join']['temporal_links'] if w['target']=='S-BEC')
            self.assertEqual(window['status'],'matched')
            self.assertTrue(any(o['timestamp']=='2026-08-14T06:00' for o in window['matched_observations']))
            candidate=next(c for c in diagnosis['assessment']['candidates'] if c['source']=='E-17')
            self.assertEqual(candidate['support_count'],4)
            u.apply_action(self.sid,'configure',{'stations':['S-UP1']})
            observations=u.execute(self.sid,'time')['state']['shared_results']['join']['observations']
            self.assertFalse(any(o['station']=='S-BEC' for o in observations))

    def test_typed_values_cannot_be_exploration_roots_but_observations_can(self):
        self.select_everything()
        data,schema=u._load()
        value={'id':'legacy-state','label':'状态字面量','kind':'Entity','properties':[{'class':'BooleanValue'}]}
        data['entities'].append(value)
        with patch.object(u,'_load',return_value=(data,schema)):
            with self.assertRaises(ValueError):
                u.apply_action(self.sid,'explore',{'seeds':[value['label']]})
            u.apply_action(self.sid,'explore',{'seeds':['S-BEC:2026-08-14T06:00:00']})
            labels={n['label'] for n in self.state['spatial_exploration']['nodes']}
            self.assertIn('S-BEC',labels)
            self.assertNotIn(value['label'],labels)

    def test_spatial_exploration_is_independent_of_observation_scope(self):
        self.select_everything()
        graph=self.state['spatial_exploration']
        u.apply_action(self.sid,'configure',{'stations':['S-UP1'],'time_start':'2026-08-14T10:00','time_end':'2026-08-14T12:00'})
        u.execute(self.sid,'spatial')
        self.assertEqual(self.state['spatial_exploration'],graph)
        self.assertTrue(all(o['station']=='S-UP1' and '10:00'<=o['time'][11:16]<='12:00'
            for o in self.state['shared_results']['join']['observations']))

    def test_recommended_scope_uses_connected_event_and_reports_coverage(self):
        scope=self.state['recommended_scope']
        self.assertEqual(set(scope['stations']),{'S-UP1','S-BEC','S-HHXG'})
        self.assertTrue({'D1','D2','D3','D4','D5','D6','D7','D8','D10'}.issubset(scope['selected_documents']))
        self.assertFalse({'D11','D12','D13','D14','D15'} & set(scope['selected_documents']))
        coverage={c['station']:c for c in scope['station_coverage']}
        self.assertEqual(coverage['S-BEI']['status'],'other_series')
        self.assertEqual(coverage['S-BAY']['sample_times'],5)
        self.assertEqual(coverage['S-WEST']['sample_times'],5)
        self.assertEqual(coverage['S-WEST']['documents'],['D16'])

    def test_fingerprint_comparison_exposes_paired_predictions_without_peak_bars(self):
        diagnosis=self.select_everything()
        candidates={c['source']:c for c in diagnosis['assessment']['candidates']}
        checks={c['metric']:c for c in candidates['E-17']['fingerprint_comparisons']}
        self.assertEqual(checks['conductivity']['predicted'],2.0)
        self.assertEqual(checks['chloride']['predicted'],176.0)
        self.assertTrue(all(c['predicted'] is None and c['status']=='unknown'
            for c in candidates['A-03']['fingerprint_comparisons']))

    def test_evidence_path_nodes_can_expand_by_click_without_becoming_roots(self):
        self.select_everything()
        u.apply_action(self.sid,'explore',{'include_evidence_paths':True})
        u.apply_action(self.sid,'explore',{'expand':'E-17'})
        self.assertIn('精细化工车间末端调节池',{n['label'] for n in self.state['spatial_exploration']['nodes']})
        self.assertEqual(self.state['exploration']['seeds'],['S-BEC'])

    def test_scope_follows_question_instead_of_fixed_three_stations(self):
        for station,doc,metric in [('S-BEI','D11','氨氮'),('S-BAY','D15','溶解氧'),('S-WEST','D16','总氮')]:
            with self.subTest(station=station):
                state=u.create_session(f'2026 年 8 月 14 日 {station} 的{metric}变化如何？')
                scope=state['recommended_scope']
                self.assertEqual(scope['stations'],[station])
                self.assertIn(doc,scope['selected_documents'])
                self.assertNotIn('D1',scope['selected_documents'])
                u.apply_action(state['session_id'],'configure',{'selected_documents':scope['selected_documents'],'stations':scope['stations']})
                diagnosis=u.execute(state['session_id'],'time')['state']['diagnosis']
                self.assertEqual(diagnosis['conclusion']['status'],'observed')
                self.assertEqual(diagnosis['gaps'],[])
                self.assertIn('5 个采样时刻',diagnosis['conclusion']['statement'])
                self.assertFalse(any('传播时间' in item['label'] for item in state['advisor']))
                with patch.object(u,'_generate_answer_text',return_value=(f'已有目标观测。[{doc}]','test')) as model:
                    u.answer_question(state['session_id'])
                prompt=model.call_args.args[0]
                self.assertIn(f'"document_id": "{doc}"',prompt)
                self.assertIn('先说变化方向、实测范围和极值时刻',prompt)
                self.assertNotIn('必须交代每个替代源',prompt)
                self.assertNotIn('revision_history',prompt)
                self.assertNotIn('candidate_comparison',prompt)

    def test_extended_monitoring_is_grounded_and_migration_is_idempotent(self):
        from scripts.extend_monitoring_coverage import migrate
        data,_=u._load()
        counts=(len(data['entities']),len(data['relations']),len(data['triple_records']))
        migrate(data)
        self.assertEqual(counts,(len(data['entities']),len(data['relations']),len(data['triple_records'])))
        for doc in ('D11','D15','D16'):
            filenames={r['source_document'] for r in data['triple_records'] if r['source_document'].split('_',1)[0]==doc}
            self.assertEqual(len(filenames),1)
        for station,doc in [('S-BEI','D11'),('S-BAY','D15'),('S-WEST','D16')]:
            rows=[r for r in data['triple_records'] if r['subject'].startswith(station+':') and r['predicate']=='observedNH3N']
            self.assertEqual(len(rows),5)
            self.assertTrue(all(r['source_document'].startswith(doc+'_') and r['object'] in r['evidence'] for r in rows))

    def test_directional_question_returns_topology_without_source_investigation(self):
        state=u.create_session('S-BEC 下游有什么？')
        sid=state['session_id']
        self.assertEqual(state['query_plan']['analysis_kind'],'spatial')
        self.assertEqual(state['query_plan']['spatial_direction'],'downstream')
        scope=state['recommended_scope']
        self.assertEqual(scope['stations'],[])
        u.apply_action(sid,'configure',{'selected_documents':scope['selected_documents'],'stations':scope['stations']})
        u.execute(sid,'spatial')
        spatial=state['shared_results']['join']['spatial_query']
        found={r['entity'] for r in spatial['matches']}
        self.assertTrue({'S-HHXG','O-09','R-HHXG'}.issubset(found))
        self.assertFalse(found & {'S-UP1','E-17','A-03'})
        graph_labels={n['label'] for n in state['spatial_exploration']['nodes']}
        self.assertNotIn('S-UP1',graph_labels)
        self.assertEqual(state['diagnosis']['conclusion']['status'],'spatial')
        self.assertEqual(state['diagnosis']['gaps'],[])
        self.assertEqual(state['diagnosis']['assessment']['candidates'],[])
        self.assertEqual(state['shared_results']['join']['temporal_links'],[])
        with patch.object(u,'_generate_answer_text',return_value=('S-HHXG 位于 S-BEC 下游，O-09 汇入口位于两断面之间。[D5]','test')) as model:
            answer=u.answer_question(sid)
        self.assertEqual(answer['mode'],'llm')
        prompt=model.call_args.args[0]
        self.assertIn('spatial_results',prompt)
        self.assertNotIn('candidate_comparison',prompt)
        self.assertNotIn('"observations":',prompt)
        self.assertNotIn('必须交代每个替代源',prompt)

    def test_upstream_query_keeps_flow_direction_and_missing_registration_is_not_absence(self):
        state=u.create_session('S-BEC 上游有什么？')
        sid=state['session_id']
        u.execute(sid,'spatial')
        matches=state['shared_results']['join']['spatial_query']['matches']
        self.assertTrue({'E-17','A-03','S-UP1','R-BEC'}.issubset({r['entity'] for r in matches}))
        self.assertFalse(any(r['entity']=='S-HHXG' for r in matches))
        self.assertTrue(all(' ← ' in r['description'] for r in matches if r['kind']=='directed'))
        u.apply_action(sid,'configure',{'active_relations':[]})
        u.execute(sid,'spatial')
        self.assertEqual(state['shared_results']['join']['spatial_query']['matches'],[])
        self.assertIn('不能据此断言实际不存在',state['diagnosis']['conclusion']['statement'])

    def test_registered_station_positions_and_unique_path_reasons(self):
        self.select_everything()
        u.apply_action(self.sid,'explore',{'include_evidence_paths':True})
        nodes={n['label']:n for n in self.state['spatial_exploration']['nodes']}
        for station,river,position in [('S-UP1','R-BEC','上游'),('S-BEC','R-BEC','下游'),('S-HHXG','R-HHXG','下游')]:
            self.assertIn({'river':river,'position':position,'document_id':'D5'},nodes[station]['river_positions'])
        for node in nodes.values():
            reasons=[r['text'] for r in node['visibility_reasons'] if r['kind']=='evidence_path']
            self.assertEqual(len(reasons),len(set(reasons)))
            self.assertTrue(all(' → ' in text for text in reasons))

    def test_spatial_backfill_is_grounded_and_idempotent(self):
        from scripts.repair_spatial_registration import migrate
        data,_=u._load()
        counts=(len(data['entities']),len(data['relations']),len(data['triple_records']))
        migrate(data)
        self.assertEqual(counts,(len(data['entities']),len(data['relations']),len(data['triple_records'])))
        original=next(d for d in data['documents'] if d['id']=='D5')['chunks'][0]['text']
        repaired=[r for r in data['triple_records'] if r.get('extraction_rule')=='existing-document-spatial-repair']
        self.assertEqual(len(repaired),3)
        self.assertTrue(all(r['evidence'] in original for r in repaired))

    def test_document_concepts_answer_without_station_and_ignore_unrelated_query(self):
        state=u.create_session('什么情况记为藻类暴发风险？')
        self.assertEqual(state['query_plan']['analysis_kind'],'knowledge')
        self.assertEqual(state['query_plan']['scope_status'],'ready')
        u.execute(state['session_id'],'metric')
        self.assertEqual(state['diagnosis']['conclusion']['status'],'documented')
        self.assertEqual(state['diagnosis']['gaps'],[])
        self.assertIn('30 μg/L',state['diagnosis']['conclusion']['statement'])
        self.assertIn('72 小时',state['diagnosis']['conclusion']['statement'])
        unrelated=u.create_session('北京今天的天气怎么样？')
        self.assertEqual(unrelated['query_plan']['scope_status'],'unmatched')
        self.assertEqual(unrelated['selected_documents'],[])

    def test_chlorophyll_observation_and_period_maximum_are_distinct(self):
        state=u.create_session('S-BAY 的叶绿素 a 浓度是多少？')
        self.assertEqual(state['query_plan']['analysis_kind'],'knowledge')
        self.assertTrue(all('4.1 μg/L' in p['text'] for p in state['query_plan']['document_passages']))
        scope=state['recommended_scope']
        u.apply_action(state['session_id'],'configure',{'selected_documents':scope['selected_documents'],'stations':scope['stations']})
        u.execute(state['session_id'],'time')
        rows=[r for r in state['shared_results']['join']['observations'] if r['metric']=='observedChlorophyllA']
        self.assertEqual([(r['station'],r['time'],r['value'],r['unit']) for r in rows],[('S-BAY','2026-08-14T06:00',4.1,'μg/L')])
        state=u.create_session('S-HHXG 的叶绿素 a 浓度是多少？')
        self.assertEqual(state['query_plan']['analysis_kind'],'knowledge')
        u.execute(state['session_id'],'metric')
        self.assertIn('12.4',state['diagnosis']['conclusion']['statement'])
        self.assertTrue(all(p['document_id']=='D10' for p in state['query_plan']['document_passages']))
        self.assertFalse(any(r['metric']=='observedChlorophyllA' for r in state['shared_results']['join']['observations']))

    def test_document_audit_is_idempotent_and_all_assertions_are_grounded(self):
        from scripts.audit_document_graph import migrate
        from copy import deepcopy
        data,schema=u._load()
        updated,_,_=migrate(deepcopy(data),deepcopy(schema))
        self.assertEqual([(r['triple_id'],r['subject'],r['predicate'],r['object']) for r in updated['triple_records']],[(r['triple_id'],r['subject'],r['predicate'],r['object']) for r in data['triple_records']])
        docs={d['id']:d['chunks'][0]['text'] for d in data['documents']}
        for row in data['triple_records']:
            self.assertIn(row['evidence'],docs[row['source_document'].split('_')[0]])
            self.assertEqual(u._claim_validation(row,data,set(docs))['status'],'validated')
        claims=u._claims(data,set(docs),{})
        for row in claims:
            if row['subject'].startswith('SAMPLE:'):
                self.assertEqual(row['scope_context']['kind'],'source_sample')
            if row['subject']=='E-99:2026-08-14T14:00:00':
                self.assertEqual(row['scope_context']['kind'],'process_sample')
        samples={r['subject'] for r in claims if r['predicate']=='sampleOf' and r['document_id'] in {'D3','D4'}}
        self.assertEqual(len(samples),4)
        for row in claims:
            if row['subject'].startswith('SAMPLE:') and row['predicate']=='sampleNH3N':
                self.assertIn(row['object'],row['evidence'])

    def test_downstream_outlet_is_counterevidence_for_upstream_target(self):
        state=u.create_session('2026 年 8 月 14日 S-UP1 的氨氮异常是否与上游排口排放有关？请检查河网路径、排放与监测时间，并比较相关指标。')
        scope=state['recommended_scope']
        u.apply_action(state['session_id'],'configure',{'selected_documents':scope['selected_documents'],'stations':scope['stations']})
        u.execute(state['session_id'],'spatial')
        source=next(c for c in state['diagnosis']['assessment']['candidates'] if c['source']=='E-17')
        self.assertEqual(source['status'],'excluded')
        self.assertIn('不支持作为主要来源',source['verdict'])
        self.assertTrue(any('没有倒灌' in r['text'] and {'D5','D6'}.issubset(r['documents']) for r in source['opposing']))
        self.assertEqual(source['supporting'],[])
        self.assertIn('0.41–0.44',state['diagnosis']['conclusion']['target_observation_summary'])

    def test_old_cached_answer_is_replaced_after_evidence_version_changes(self):
        u.execute(self.sid, 'time')
        self.state['diagnosis']['evidence_version']='old'
        self.state['diagnosis']['conclusion']['llm_answer']={'text':'stale'}
        self.state['operator_cache'].clear()
        with patch.object(u, '_generate_answer_text', side_effect=RuntimeError('offline')):
            answer=u.answer_question(self.sid)
        self.assertNotEqual(answer['text'], 'stale')
        self.assertEqual(self.state['diagnosis']['evidence_version'],u.EVIDENCE_VERSION)


if __name__=='__main__':
    unittest.main()
