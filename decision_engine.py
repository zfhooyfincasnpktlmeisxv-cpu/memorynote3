"""
MemoryNote3 通用决策引擎

不绑定任何领域：基于 derived_rule 条件匹配、可选 candidates 评分、反馈归纳。
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Optional

from memory_engine import MemoryEngine, SOURCE_DERIVED_RULE

RESERVED_STATE_KEYS = frozenset({
    'candidates', 'context', 'actions', '_meta',
})


def state_cluster_key(state: dict, max_keys: int = 8) -> str:
    """将状态压缩为聚类签名（规则归纳用）。"""
    if not isinstance(state, dict) or not state:
        return 'unknown'
    items = sorted(
        (k, str(v))
        for k, v in state.items()
        if k not in RESERVED_STATE_KEYS and not str(k).startswith('_')
    )
    return ','.join(f'{k}:{v}' for k, v in items[:max_keys]) or 'unknown'


def _rule_structured(rule: dict) -> dict:
    content = rule.get('content', {})
    if isinstance(content, dict):
        structured = content.get('structured', {})
        return structured if isinstance(structured, dict) else {}
    return {}


def _conditions_match(conditions: dict, state: dict) -> tuple[bool, int, float]:
    """返回 (是否匹配, 命中条件数, 置信度)。"""
    if not conditions:
        return False, 0, 0.0

    if 'cluster' in conditions:
        if state_cluster_key(state) != str(conditions['cluster']):
            return False, 0, 0.0
        conf = float(conditions.get('confidence', 0.7))
        return True, 1, conf

    matched = 0
    for key, expected in conditions.items():
        if key in ('confidence', 'sample_count'):
            continue
        if key not in state:
            return False, 0, 0.0
        if str(state[key]) != str(expected):
            return False, 0, 0.0
        matched += 1

    if matched == 0:
        return False, 0, 0.0

    conf = float(conditions.get('confidence', min(0.5 + matched * 0.1, 0.95)))
    return True, matched, conf


def match_derived_rules(engine: MemoryEngine, state: dict) -> list[dict]:
    """按匹配度排序的规则列表。"""
    state = state if isinstance(state, dict) else {}
    hits: list[dict] = []

    for rule in engine._memories.values():
        if rule.get('source') != SOURCE_DERIVED_RULE:
            continue
        if rule.get('type') != '决策规则':
            continue

        structured = _rule_structured(rule)
        conditions = structured.get('conditions', {})
        if not isinstance(conditions, dict):
            continue

        ok, matched, conf = _conditions_match(conditions, state)
        if not ok:
            continue

        action = structured.get('recommended_action', '无推荐')
        hits.append({
            'action': action,
            'confidence': conf,
            'matched': matched,
            'rule_id': rule.get('id', ''),
            'reason': rule.get('content', {}).get('description', '') if isinstance(rule.get('content'), dict) else '',
        })

    hits.sort(key=lambda x: (-x['confidence'], -x['matched']))
    return hits


def _score_candidates(state: dict) -> Optional[dict]:
    """state.candidates: [{id, label, score?, enabled?}]"""
    candidates = state.get('candidates')
    if not isinstance(candidates, list) or not candidates:
        return None

    ranked: list[dict] = []
    for item in candidates:
        if not isinstance(item, dict):
            continue
        if item.get('enabled') is False:
            continue
        label = str(item.get('label') or item.get('id') or '')
        if not label:
            continue
        score = float(item.get('score', 0))
        ranked.append({
            'action': label,
            'command_id': item.get('id', label),
            'score': score,
            'reason': item.get('reason', f'score={score}'),
        })

    if not ranked:
        return None

    ranked.sort(key=lambda x: -x['score'])
    best = ranked[0]
    alts = [
        {'action': x['action'], 'score': x['score'], 'reason': x['reason']}
        for x in ranked[1:4]
    ]
    return {
        'action': best['action'],
        'command_id': best.get('command_id', best['action']),
        'confidence': min(0.99, 0.5 + best['score'] / 100.0) if best['score'] else 0.6,
        'reason': best['reason'],
        'rule': 'candidate_score',
        'alternatives': alts,
    }


@dataclass
class DecisionResult:
    action: str
    action_label: str
    command_id: Any
    confidence: float
    reason: str
    decision_id: str
    rule: str
    turn: int = -1
    alternatives: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            'action': self.action,
            'action_label': self.action_label,
            'command_id': self.command_id,
            'confidence': round(self.confidence, 3),
            'reason': self.reason,
            'decision_id': self.decision_id,
            'rule': self.rule,
            'turn': self.turn,
            'alternatives': self.alternatives,
        }


def decide(engine: MemoryEngine, state: dict) -> DecisionResult:
    """通用决策入口。"""
    state = state if isinstance(state, dict) else {}
    decision_id = str(uuid.uuid4())
    turn = int(state.get('turn', -1)) if str(state.get('turn', -1)).lstrip('-').isdigit() else -1

    cand = _score_candidates(state)
    if cand:
        return DecisionResult(
            action=str(cand['action']),
            action_label=str(cand['action']),
            command_id=cand.get('command_id', cand['action']),
            confidence=float(cand['confidence']),
            reason=str(cand['reason']),
            decision_id=decision_id,
            rule='candidate_score',
            turn=turn,
            alternatives=cand.get('alternatives', []),
        )

    matches = match_derived_rules(engine, state)
    if matches:
        best = matches[0]
        alts = [
            {'action': m['action'], 'confidence': m['confidence'], 'reason': m.get('reason', '')}
            for m in matches[1:4]
        ]
        return DecisionResult(
            action=best['action'],
            action_label=best['action'],
            command_id=best['action'],
            confidence=float(best['confidence']),
            reason=best.get('reason') or f"规则匹配 ({best['matched']} 条件)",
            decision_id=decision_id,
            rule='derived_rule',
            turn=turn,
            alternatives=alts,
        )

    return DecisionResult(
        action='无匹配规则',
        action_label='无匹配规则',
        command_id='',
        confidence=0.2,
        reason='无匹配规则；可提交反馈后使用「归纳规则」',
        decision_id=decision_id,
        rule='none',
        turn=turn,
        alternatives=[],
    )
