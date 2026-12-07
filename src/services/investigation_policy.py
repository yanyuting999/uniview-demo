"""Small declarative decision interpreter. No eval, source IDs or answer texts.

Evidence adapters compute typed facts; this module interprets task-owned rules.
Missing facts propagate unknown and cannot satisfy an exclusion rule.
"""
import json
import math
from copy import deepcopy
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / 'data/investigation_policy.json'
PARAMETERS = {'ratio_tolerance': (0, .2), 'fingerprint_relative_tolerance': (0, .5), 'load_gap_factor': (2, 100)}
FACTS = {
    'candidate_rules': {'downstream_no_backflow','operational_no_discharge','river_path','travel_time','support_count','opposing_count','conductivity','chloride'},
    'conclusion_rules': {'path_count','matched_window_count','observation_count','conflict_count'},
}
STATUSES = {'candidate_rules': {'excluded','supported','downgraded'}, 'conclusion_rules': {'supported','qualified'}}
BOOLEAN_FACTS = {'downstream_no_backflow','operational_no_discharge','river_path','travel_time','conductivity','chloride'}


def fact_contract():
    """The generator and interpreter share the same field types and operators."""
    return {group: {fact: {'type':'boolean' if fact in BOOLEAN_FACTS else 'number',
        'operators':['eq'] if fact in BOOLEAN_FACTS else ['eq','gte','lte'],
        'values':[True,False] if fact in BOOLEAN_FACTS else 'finite nonnegative number'}
        for fact in sorted(facts)} for group,facts in FACTS.items()}


def load():
    return validate(json.loads(PATH.read_text(encoding='utf-8')))


def validate(policy):
    if not isinstance(policy, dict) or len(json.dumps(policy, ensure_ascii=False)) > 18000:
        raise ValueError('判定策略格式错误或内容过长')
    result = deepcopy(policy)
    for field in ['version','name','provenance']:
        if not isinstance(result.get(field), str) or not 1 <= len(result[field]) <= 1000:
            raise ValueError('策略必须包含版本、名称和来源说明')
    params = result.get('parameters', {})
    if set(params) != set(PARAMETERS):
        raise ValueError('策略参数集合不受支持')
    for name, (lo, hi) in PARAMETERS.items():
        value = params[name]
        if type(value) not in {int,float} or not math.isfinite(value) or not lo <= value <= hi:
            raise ValueError(f'{name} 必须在 {lo}–{hi} 范围')
    for group, facts in FACTS.items():
        rules = result.get(group)
        if not isinstance(rules, list) or not 1 <= len(rules) <= 12:
            raise ValueError('每组策略需要 1–12 条规则')
        ids = set()
        for rule in rules:
            if not isinstance(rule, dict) or not isinstance(rule.get('id'), str) or rule['id'] in ids:
                raise ValueError('规则 ID 必须唯一')
            ids.add(rule['id'])
            if rule.get('status') not in STATUSES[group] or type(rule.get('enabled')) is not bool:
                raise ValueError('规则结论或启用状态不受支持')
            if not isinstance(rule.get('label'), str) or not 1 <= len(rule['label']) <= 120:
                raise ValueError('规则需要简短的结论说明')
            conditions = rule.get('all')
            if not isinstance(conditions, list) or not 1 <= len(conditions) <= 10:
                raise ValueError('规则必须包含条件')
            for condition in conditions:
                if not isinstance(condition,dict) or condition.get('fact') not in facts or condition.get('op') not in {'eq','gte','lte'}:
                    raise ValueError('只能使用登记的事实字段及 eq/gte/lte 比较')
                value = condition.get('value')
                if type(value) not in {bool,int,float} or (type(value) is not bool and not math.isfinite(value)):
                    raise ValueError('条件仅支持布尔值或有限数值')
                is_boolean = condition['fact'] in BOOLEAN_FACTS
                if is_boolean and (type(value) is not bool or condition['op'] != 'eq'):
                    raise ValueError(f"{group}.{rule['id']}.{condition['fact']}：布尔事实只支持 eq true/false（JSON 布尔值，不是数字或字符串）")
                if not is_boolean and (type(value) is bool or value < 0):
                    raise ValueError('计数条件必须是非负数值')
    return result


def evaluate(policy, group, facts):
    trace, selected = [], None
    for rule in policy[group]:
        checks = []
        for condition in rule['all']:
            actual, expected = facts.get(condition['fact']), condition['value']
            outcome = None if actual is None else {'eq': lambda: actual == expected,
                'gte': lambda: actual >= expected, 'lte': lambda: actual <= expected}[condition['op']]()
            checks.append({**condition, 'actual': actual, 'result': 'unknown' if outcome is None else 'passed' if outcome else 'failed'})
        outcomes = [c['result'] for c in checks]
        result = 'disabled' if not rule['enabled'] else 'failed' if 'failed' in outcomes else 'unknown' if 'unknown' in outcomes else 'passed'
        matched = selected is None and result == 'passed'
        if matched:
            selected = rule
        trace.append({'id':rule['id'], 'label':rule['label'], 'result':result, 'selected':matched, 'conditions':checks})
    return {'status': selected['status'] if selected else ('unresolved' if group == 'candidate_rules' else 'insufficient'),
        'label': selected['label'] if selected else ('Not yet determined' if group == 'candidate_rules' else 'Current evidence is insufficient for a conclusion'),
        'rule_id': selected['id'] if selected else None, 'trace':trace}
