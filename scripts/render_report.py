#!/usr/bin/env python3
"""Render a human-readable Markdown report from an expansion.json session.

The renderer is deterministic and does not invent content: every sentence in
the report comes from the session JSON (plus optional validation.json).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCORE_KEYS = ("evidence", "mapping_specificity", "falsifiability", "novelty", "feasibility")
SCORE_LABELS_ZH = {
    "evidence": "证据",
    "mapping_specificity": "映射具体性",
    "falsifiability": "可证伪性",
    "novelty": "新颖性",
    "feasibility": "可行性",
}
SCORE_LABELS_EN = {
    "evidence": "evidence",
    "mapping_specificity": "mapping",
    "falsifiability": "falsifiability",
    "novelty": "novelty",
    "feasibility": "feasibility",
}

LABELS = {
    "zh": {
        "mode": "模式",
        "language": "语言",
        "question": "问题",
        "decision": "要服务的决策",
        "constraints": "约束",
        "summary": "一句话结论",
        "frame": "1. 当前认知框架",
        "restated": "复述问题",
        "current_frame": "当前框架",
        "disciplines": "涉及学科/范式",
        "assumptions": "假设",
        "assumption_id": "ID",
        "assumption_text": "假设",
        "assumption_status": "状态",
        "assumption_evidence": "证据/引文",
        "scale": "尺度",
        "time": "时间",
        "space": "空间",
        "organization": "组织层级",
        "evidence_standard": "当前证据标准",
        "success_criterion": "成功标准",
        "known_unknowns": "已知未知",
        "boundaries": "2. 边界诊断",
        "boundary_id": "ID",
        "boundary_type": "类型",
        "boundary_severity": "严重度",
        "boundary_evidence": "输入中的证据",
        "boundary_why": "为什么构成边界",
        "boundary_gain": "跨界收益",
        "boundary_risk": "跨界风险",
        "bridges": "3. 跨域桥接卡",
        "operator": "操作符",
        "priority": "优先级",
        "evidence_status": "证据状态",
        "weighted": "加权分",
        "domains": "源领域 → 目标领域",
        "source_claim": "源机制/主张",
        "refs": "证据引用",
        "mapping": "映射",
        "mapping_source": "源领域元素",
        "mapping_target": "目标领域元素",
        "mapping_relation": "关系",
        "disanalogies": "失配（disanalogies）",
        "prediction": "可检验预测",
        "native": "本土概念检查",
        "scores": "评分",
        "kill": "证伪/放弃条件",
        "stress": "4. 压力测试",
        "stress_bridge": "桥",
        "stress_verdict": "裁决",
        "stress_rivals": "竞争解释",
        "stress_negative": "负迁移检查",
        "stress_questions": "红队问题",
        "stress_reason": "理由",
        "verification": "5. 最小判别验证",
        "discriminating": "判别问题",
        "hypotheses": "假设",
        "hypothesis_id": "ID",
        "hypothesis_statement": "假设",
        "hypothesis_observation": "预期观察",
        "hypothesis_action": "若为真则",
        "minimal_test": "最小测试",
        "data_sources": "数据/来源",
        "decision_rule": "决策规则",
        "cost": "成本估计",
        "stop": "停止条件",
        "update": "6. 认知更新",
        "before_after": "之前 → 之后",
        "before": "之前",
        "after": "之后",
        "discarded": "已放弃",
        "idea": "想法",
        "reason": "原因",
        "new_questions": "新问题",
        "next_review": "下次复核触发条件",
        "evidence_ledger": "7. 证据台账",
        "ev_id": "ID",
        "ev_claim": "主张",
        "ev_citation": "来源",
        "ev_identifier": "标识符",
        "ev_locator": "定位",
        "ev_access": "访问级别",
        "ev_verified": "已核验",
        "ev_date": "检索日期",
        "quotes": "引文摘录",
        "search_log": "8. 检索记录",
        "search_query": "查询",
        "search_tool": "工具",
        "search_date": "日期",
        "search_result": "结果/备注",
        "limitations": "9. 局限",
        "validation": "10. 自检摘要",
        "validation_none": "未提供 validation.json；请运行 validate_expansion.py 生成。",
        "validation_cmd": "命令",
        "findings": "主要发现",
        "rule": "规则",
        "severity": "级别",
        "path": "位置",
        "message": "问题",
        "suggestion": "建议",
        "none": "—",
        "yes": "是",
        "no": "否",
    },
    "en": {
        "mode": "Mode",
        "language": "Language",
        "question": "Question",
        "decision": "Decision informed",
        "constraints": "Constraints",
        "summary": "Summary",
        "frame": "1. Current Frame",
        "restated": "Restated question",
        "current_frame": "Current frame",
        "disciplines": "Disciplines/paradigms",
        "assumptions": "Assumptions",
        "assumption_id": "ID",
        "assumption_text": "Assumption",
        "assumption_status": "Status",
        "assumption_evidence": "Evidence/quote",
        "scale": "Scale",
        "time": "Time",
        "space": "Space",
        "organization": "Organization",
        "evidence_standard": "Current evidence standard",
        "success_criterion": "Success criterion",
        "known_unknowns": "Known unknowns",
        "boundaries": "2. Boundary Scan",
        "boundary_id": "ID",
        "boundary_type": "Type",
        "boundary_severity": "Severity",
        "boundary_evidence": "Evidence in input",
        "boundary_why": "Why it bounds",
        "boundary_gain": "Gain from crossing",
        "boundary_risk": "Risk of crossing",
        "bridges": "3. Cross-domain Bridge Cards",
        "operator": "Operator",
        "priority": "Priority",
        "evidence_status": "Evidence status",
        "weighted": "Weighted score",
        "domains": "Source domain → target domain",
        "source_claim": "Source mechanism/claim",
        "refs": "Evidence refs",
        "mapping": "Mapping",
        "mapping_source": "Source element",
        "mapping_target": "Target element",
        "mapping_relation": "Relation",
        "disanalogies": "Disanalogies",
        "prediction": "Testable prediction",
        "native": "Native-concept check",
        "scores": "Scores",
        "kill": "Kill criterion",
        "stress": "4. Stress Tests",
        "stress_bridge": "Bridge",
        "stress_verdict": "Verdict",
        "stress_rivals": "Rival explanations",
        "stress_negative": "Negative-transfer check",
        "stress_questions": "Red-team questions",
        "stress_reason": "Reason",
        "verification": "5. Minimal Discriminating Test",
        "discriminating": "Discriminating question",
        "hypotheses": "Hypotheses",
        "hypothesis_id": "ID",
        "hypothesis_statement": "Hypothesis",
        "hypothesis_observation": "Predicted observation",
        "hypothesis_action": "If true, do",
        "minimal_test": "Minimal test",
        "data_sources": "Data/sources",
        "decision_rule": "Decision rule",
        "cost": "Cost estimate",
        "stop": "Stop condition",
        "update": "6. Cognitive Update",
        "before_after": "Before → After",
        "before": "Before",
        "after": "After",
        "discarded": "Discarded",
        "idea": "Idea",
        "reason": "Reason",
        "new_questions": "New questions",
        "next_review": "Next review trigger",
        "evidence_ledger": "7. Evidence Ledger",
        "ev_id": "ID",
        "ev_claim": "Claim",
        "ev_citation": "Source",
        "ev_identifier": "Identifier",
        "ev_locator": "Locator",
        "ev_access": "Access",
        "ev_verified": "Verified",
        "ev_date": "Retrieved",
        "quotes": "Quotes",
        "search_log": "8. Search Log",
        "search_query": "Query",
        "search_tool": "Tool",
        "search_date": "Date",
        "search_result": "Result/notes",
        "limitations": "9. Limitations",
        "validation": "10. Validation Summary",
        "validation_none": "No validation.json supplied; run validate_expansion.py.",
        "validation_cmd": "Command",
        "findings": "Top findings",
        "rule": "Rule",
        "severity": "Severity",
        "path": "Path",
        "message": "Message",
        "suggestion": "Suggestion",
        "none": "—",
        "yes": "yes",
        "no": "no",
    },
}


def _cell(value: Any, max_len: int | None = None) -> str:
    if value is None:
        return "—"
    if isinstance(value, list):
        text = "; ".join(str(x) for x in value if str(x).strip()) or "—"
    elif isinstance(value, bool):
        text = "是" if value else "否"
    else:
        text = str(value).strip() or "—"
    if max_len and len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text.replace("|", "\\|").replace("\n", "<br>")


def _bullets(items: Any) -> list[str]:
    if not isinstance(items, list) or not items:
        return ["- —"]
    return [f"- {str(x).strip()}" for x in items if str(x).strip()] or ["- —"]


def _get(d: Any, *keys: str, default: Any = None) -> Any:
    cur = d
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


def _weighted(scores: Any) -> str:
    if not isinstance(scores, dict):
        return "—"
    weights = {
        "evidence": 0.25,
        "mapping_specificity": 0.25,
        "falsifiability": 0.20,
        "novelty": 0.15,
        "feasibility": 0.15,
    }
    total = 0.0
    for key, weight in weights.items():
        value = scores.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            total += float(value) * weight
    return f"{total:.2f}"


def render(data: dict, validation: dict | None = None, language: str | None = None) -> str:
    lang = language or data.get("language") or "zh"
    if lang not in LABELS:
        lang = "zh"
    L = LABELS[lang]

    title = str(data.get("title") or ("博学者的边界漫步" if lang == "zh" else "Polymath Edgewalk")).strip()
    lines: list[str] = [f"# {title}", ""]

    meta = [
        f"{L['mode']}: `{data.get('mode', 'standard')}`",
        f"{L['language']}: `{lang}`",
    ]
    if data.get("date"):
        meta.append(f"date: `{data['date']}`")
    lines.append("> " + " · ".join(meta))
    lines.append("")
    lines.append(f"**{L['question']}**: {_cell(data.get('question'))}")
    lines.append("")
    lines.append(f"**{L['decision']}**: {_cell(data.get('decision'))}")
    lines.append("")
    constraints = data.get("constraints")
    if isinstance(constraints, list) and constraints:
        lines.append(f"**{L['constraints']}**: " + "; ".join(str(x) for x in constraints if str(x).strip()))
        lines.append("")

    lines.append(f"## {L['summary']}")
    lines.append("")
    lines.append(str(data.get("summary") or "—").strip())
    lines.append("")

    # ------------------------------------------------------------------
    # frame
    # ------------------------------------------------------------------
    frame = data.get("frame") if isinstance(data.get("frame"), dict) else {}
    lines.append(f"## {L['frame']}")
    lines.append("")
    lines.append(f"**{L['restated']}**: {_cell(frame.get('restated_question'))}")
    lines.append("")
    lines.append(f"**{L['current_frame']}**: {_cell(frame.get('current_frame'))}")
    lines.append("")
    disciplines = frame.get("disciplines")
    lines.append(f"**{L['disciplines']}**: {_cell(disciplines)}")
    lines.append("")
    lines.append(f"### {L['assumptions']}")
    lines.append("")
    lines.append(f"| {L['assumption_id']} | {L['assumption_text']} | {L['assumption_status']} | {L['assumption_evidence']} |")
    lines.append("|---|---|---|---|")
    for item in frame.get("assumptions") or []:
        if not isinstance(item, dict):
            continue
        lines.append(
            f"| {_cell(item.get('id'))} | {_cell(item.get('text'))} | {_cell(item.get('status'))} | {_cell(item.get('evidence'))} |"
        )
    lines.append("")
    scale = frame.get("scale") if isinstance(frame.get("scale"), dict) else {}
    lines.append(
        f"**{L['scale']}**: {L['time']} {_cell(scale.get('time'))} · "
        f"{L['space']} {_cell(scale.get('space'))} · {L['organization']} {_cell(scale.get('organization'))}"
    )
    lines.append("")
    lines.append(f"**{L['evidence_standard']}**: {_cell(frame.get('evidence_standard'))}")
    lines.append("")
    lines.append(f"**{L['success_criterion']}**: {_cell(frame.get('success_criterion'))}")
    lines.append("")
    unknowns = frame.get("known_unknowns")
    if isinstance(unknowns, list) and unknowns:
        lines.append(f"**{L['known_unknowns']}**:")
        lines.extend(_bullets(unknowns))
        lines.append("")

    # ------------------------------------------------------------------
    # boundaries
    # ------------------------------------------------------------------
    lines.append(f"## {L['boundaries']}")
    lines.append("")
    lines.append(
        f"| {L['boundary_id']} | {L['boundary_type']} | {L['boundary_severity']} | {L['boundary_evidence']} | "
        f"{L['boundary_why']} | {L['boundary_gain']} | {L['boundary_risk']} |"
    )
    lines.append("|---|---|---|---|---|---|---|")
    for item in data.get("boundaries") or []:
        if not isinstance(item, dict):
            continue
        lines.append(
            f"| {_cell(item.get('id'))} | {_cell(item.get('type'))} | {_cell(item.get('severity'))} | "
            f"{_cell(item.get('evidence'))} | {_cell(item.get('why_it_bounds'))} | "
            f"{_cell(item.get('crossing_gain'))} | {_cell(item.get('crossing_risk'))} |"
        )
    lines.append("")

    # ------------------------------------------------------------------
    # bridges
    # ------------------------------------------------------------------
    lines.append(f"## {L['bridges']}")
    lines.append("")
    bridges = [b for b in (data.get("bridges") or []) if isinstance(b, dict)]
    if not bridges:
        lines.append("—")
        lines.append("")
    for b in bridges:
        lines.append(f"### {b.get('id', 'BR?')} · {b.get('title', '—')}")
        lines.append("")
        lines.append(
            f"- {L['operator']}: `{b.get('operator', '—')}` · {L['priority']}: **{b.get('priority', '—')}** · "
            f"{L['evidence_status']}: `{b.get('evidence_status', '—')}` · {L['weighted']}: **{_weighted(b.get('scores'))}**"
        )
        lines.append(
            f"- {L['domains']}: {_cell(b.get('source_domain'))} → {_cell(b.get('target_domain'))}"
        )
        refs = b.get("source_refs")
        ref_text = ", ".join(str(x) for x in refs) if isinstance(refs, list) and refs else "—"
        lines.append(f"- {L['source_claim']}: {_cell(b.get('source_claim'))} ({L['refs']}: {ref_text})")
        lines.append("")
        lines.append(f"**{L['mapping']}**")
        lines.append("")
        lines.append(f"| {L['mapping_source']} | {L['mapping_target']} | {L['mapping_relation']} |")
        lines.append("|---|---|---|")
        for pair in b.get("mapping") or []:
            if not isinstance(pair, dict):
                continue
            lines.append(
                f"| {_cell(pair.get('source'))} | {_cell(pair.get('target'))} | {_cell(pair.get('relation'))} |"
            )
        lines.append("")
        lines.append(f"**{L['disanalogies']}**")
        lines.extend(_bullets(b.get("disanalogies")))
        lines.append("")
        lines.append(f"**{L['prediction']}**: {_cell(b.get('transferable_prediction'))}")
        lines.append("")
        lines.append(f"**{L['native']}**: {_cell(b.get('native_concept_check'))}")
        lines.append("")
        scores = b.get("scores") if isinstance(b.get("scores"), dict) else {}
        score_labels = SCORE_LABELS_ZH if lang == "zh" else SCORE_LABELS_EN
        score_text = " · ".join(
            f"{score_labels[k]} {scores.get(k, '—')}" for k in SCORE_KEYS
        )
        lines.append(f"**{L['scores']}**: {score_text}")
        lines.append("")
        lines.append(f"**{L['kill']}**: {_cell(b.get('kill_criterion'))}")
        lines.append("")

    # ------------------------------------------------------------------
    # stress tests
    # ------------------------------------------------------------------
    lines.append(f"## {L['stress']}")
    lines.append("")
    lines.append(
        f"| {L['stress_bridge']} | {L['stress_verdict']} | {L['stress_rivals']} | "
        f"{L['stress_negative']} | {L['stress_questions']} | {L['stress_reason']} |"
    )
    lines.append("|---|---|---|---|---|---|")
    for item in data.get("stress_tests") or []:
        if not isinstance(item, dict):
            continue
        lines.append(
            f"| {_cell(item.get('bridge_id'))} | {_cell(item.get('verdict'))} | "
            f"{_cell(item.get('rival_explanations'))} | {_cell(item.get('negative_transfer_check'))} | "
            f"{_cell(item.get('red_team_questions'))} | {_cell(item.get('reason'))} |"
        )
    lines.append("")

    # ------------------------------------------------------------------
    # verification
    # ------------------------------------------------------------------
    v = data.get("verification") if isinstance(data.get("verification"), dict) else {}
    lines.append(f"## {L['verification']}")
    lines.append("")
    lines.append(f"**{L['discriminating']}**: {_cell(v.get('discriminating_question'))}")
    lines.append("")
    lines.append(f"### {L['hypotheses']}")
    lines.append("")
    lines.append(
        f"| {L['hypothesis_id']} | {L['hypothesis_statement']} | {L['hypothesis_observation']} | {L['hypothesis_action']} |"
    )
    lines.append("|---|---|---|---|")
    for h in v.get("hypotheses") or []:
        if not isinstance(h, dict):
            continue
        lines.append(
            f"| {_cell(h.get('id'))} | {_cell(h.get('statement'))} | {_cell(h.get('predicted_observation'))} | {_cell(h.get('if_true_action'))} |"
        )
    lines.append("")
    lines.append(f"**{L['minimal_test']}**: {_cell(v.get('minimal_test'))}")
    lines.append("")
    lines.append(f"**{L['data_sources']}**: {_cell(v.get('data_or_sources'))}")
    lines.append("")
    lines.append(f"**{L['decision_rule']}**: {_cell(v.get('decision_rule'))}")
    lines.append("")
    lines.append(f"**{L['cost']}**: {_cell(v.get('cost_estimate'))}")
    lines.append("")
    lines.append(f"**{L['stop']}**: {_cell(v.get('stop_condition'))}")
    lines.append("")

    # ------------------------------------------------------------------
    # cognitive update
    # ------------------------------------------------------------------
    u = data.get("cognitive_update") if isinstance(data.get("cognitive_update"), dict) else {}
    lines.append(f"## {L['update']}")
    lines.append("")
    lines.append(f"### {L['before_after']}")
    lines.append("")
    lines.append(f"| {L['before']} | {L['after']} |")
    lines.append("|---|---|")
    before = u.get("before") if isinstance(u.get("before"), list) else []
    after = u.get("after") if isinstance(u.get("after"), list) else []
    for idx in range(max(len(before), len(after))):
        b = before[idx] if idx < len(before) else "—"
        a = after[idx] if idx < len(after) else "—"
        lines.append(f"| {_cell(b)} | {_cell(a)} |")
    lines.append("")
    lines.append(f"### {L['discarded']}")
    lines.append("")
    lines.append(f"| {L['idea']} | {L['reason']} |")
    lines.append("|---|---|")
    for item in u.get("discarded") or []:
        if not isinstance(item, dict):
            continue
        lines.append(f"| {_cell(item.get('idea'))} | {_cell(item.get('reason'))} |")
    lines.append("")
    lines.append(f"**{L['new_questions']}**:")
    lines.extend(_bullets(u.get("new_questions")))
    lines.append("")
    lines.append(f"**{L['next_review']}**: {_cell(u.get('next_review_trigger'))}")
    lines.append("")

    # ------------------------------------------------------------------
    # evidence ledger
    # ------------------------------------------------------------------
    lines.append(f"## {L['evidence_ledger']}")
    lines.append("")
    lines.append(
        f"| {L['ev_id']} | {L['ev_claim']} | {L['ev_citation']} | {L['ev_identifier']} | "
        f"{L['ev_locator']} | {L['ev_access']} | {L['ev_verified']} | {L['ev_date']} |"
    )
    lines.append("|---|---|---|---|---|---|---|---|")
    evidence = [e for e in (data.get("evidence") or []) if isinstance(e, dict)]
    for e in evidence:
        verified = e.get("verified")
        verified_text = L["yes"] if verified is True else L["no"] if verified is False else "—"
        lines.append(
            f"| {_cell(e.get('id'))} | {_cell(e.get('claim'))} | {_cell(e.get('citation'))} | "
            f"{_cell(e.get('identifier'))} | {_cell(e.get('locator'))} | {_cell(e.get('access'))} | "
            f"{verified_text} | {_cell(e.get('retrieved_at'))} |"
        )
    lines.append("")
    quotes = [e for e in evidence if isinstance(e.get("quote"), str) and e.get("quote").strip()]
    if quotes:
        lines.append(f"### {L['quotes']}")
        lines.append("")
        for e in quotes:
            lines.append(f"- **{e.get('id', '?')}** — {str(e.get('quote')).strip()} (`{e.get('locator', '—')}`)")
        lines.append("")

    # ------------------------------------------------------------------
    # search log
    # ------------------------------------------------------------------
    log = data.get("search_log")
    if isinstance(log, list) and log:
        lines.append(f"## {L['search_log']}")
        lines.append("")
        lines.append(f"| {L['search_query']} | {L['search_tool']} | {L['search_date']} | {L['search_result']} |")
        lines.append("|---|---|---|---|")
        for item in log:
            if not isinstance(item, dict):
                continue
            lines.append(
                f"| {_cell(item.get('query'))} | {_cell(item.get('tool'))} | {_cell(item.get('date'))} | {_cell(item.get('result'))} |"
            )
        lines.append("")

    # ------------------------------------------------------------------
    # limitations
    # ------------------------------------------------------------------
    lines.append(f"## {L['limitations']}")
    lines.append("")
    lines.extend(_bullets(data.get("limitations")))
    lines.append("")

    # ------------------------------------------------------------------
    # validation
    # ------------------------------------------------------------------
    lines.append(f"## {L['validation']}")
    lines.append("")
    if isinstance(validation, dict):
        s = validation.get("summary", {})
        lines.append(
            f"- {L['severity']}: error {s.get('errors', '—')} / warn {s.get('warnings', '—')} / info {s.get('infos', '—')} · "
            f"**{str(s.get('verdict', '—')).upper()}**"
        )
        lines.append("")
        findings = validation.get("findings")
        if isinstance(findings, list) and findings:
            lines.append(f"### {L['findings']}")
            lines.append("")
            lines.append(f"| {L['severity']} | {L['rule']} | {L['path']} | {L['message']} | {L['suggestion']} |")
            lines.append("|---|---|---|---|---|")
            for f in findings[:20]:
                if not isinstance(f, dict):
                    continue
                lines.append(
                    f"| {_cell(f.get('severity'))} | `{_cell(f.get('rule_id'))}` | `{_cell(f.get('path'))}` | "
                    f"{_cell(f.get('message'))} | {_cell(f.get('suggestion'))} |"
                )
            lines.append("")
        else:
            lines.append("没有发现结构性问题。")
            lines.append("")
    else:
        lines.append(L["validation_none"])
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Render a Markdown report from an expansion.json session.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Example:\n"
            "  python -X utf8 scripts/render_report.py session/expansion.json --out session/report.md --validation session/validation.json\n"
        ),
    )
    p.add_argument("input", help="path to expansion.json")
    p.add_argument("--out", help="write the Markdown report to this path")
    p.add_argument("--validation", help="optional path to validation.json")
    p.add_argument("--language", choices=["zh", "en"], help="override the language in the session")
    return p


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = build_parser().parse_args(argv)
    path = Path(args.input)
    if not path.exists():
        print(f"error: input not found: {path}", file=sys.stderr)
        return 2
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot parse JSON: {exc}", file=sys.stderr)
        return 2
    if not isinstance(data, dict):
        print("error: top-level JSON must be an object", file=sys.stderr)
        return 2

    validation = None
    if args.validation:
        vp = Path(args.validation)
        if not vp.exists():
            print(f"error: validation not found: {vp}", file=sys.stderr)
            return 2
        try:
            validation = json.loads(vp.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print(f"error: cannot parse validation JSON: {exc}", file=sys.stderr)
            return 2

    report = render(data, validation=validation, language=args.language)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report, encoding="utf-8")
        print(f"written: {out_path}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
