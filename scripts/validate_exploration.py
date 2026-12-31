#!/usr/bin/env python3
"""Validate a lightweight polymath-edgewalk 2.0 Markdown deliverable.

Checks structural completeness and evidence-labelling honesty only. It cannot prove
that an analogy is scientifically sound or that a cited source supports a claim.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

ACCESS_RE = re.compile(r"\b(full_text|excerpt|abstract|metadata)\b")
DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:a-zA-Z0-9]+")
URL_RE = re.compile(r"https?://[^\s)>\"']+")
ARXIV_RE = re.compile(r"(?:arxiv[:/ ]+\d{4}\.\d{4,5})|arxiv\.org/abs/|/abs/\d{4}\.\d{4,5}", re.I)
YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2}|2100)\b")


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def _find_line(text: str, pattern: str) -> int | None:
    rx = re.compile(pattern, re.I)
    for idx, line in enumerate(text.splitlines(), 1):
        if rx.search(line):
            return idx
    return None


def validate_text(text: str, mode: str = "solve", current_year: int | None = None) -> dict:
    if mode not in ("solve", "roam", "weave"):
        raise ValueError(f"unknown mode: {mode}")
    year = current_year or date.today().year
    errors: list[dict] = []
    warnings: list[dict] = []

    def err(rule: str, pattern: str, message: str) -> None:
        line = _find_line(text, pattern)
        item = {"rule": rule, "message": message}
        if line is not None:
            item["line"] = line
        errors.append(item)

    char_count = len(text.strip())
    cjk_char_count = len(re.findall(r"[\u4e00-\u9fff]", text))
    budget = 4500 if mode == "roam" else 4200
    if cjk_char_count > budget:
        warnings.append({
            "rule": "EXP213",
            "message": f"CJK 汉字数 {cjk_char_count} 超出当前模式默认紧凑预算参考线（{budget}）；若为精简后保留关键证据可保留，否则压缩重复铺垫",
        })
    if char_count < 600:
        err("EXP101", r".", "正文过短（<600 字符），不足以承载完整机制或研读卡")

    mapping_ok = (
        bool(re.search(r"结构映射|映射关系|mapping", text, re.I))
        and bool(re.search(r"→|->|映射为|对应到", text))
    )
    if not mapping_ok:
        err("EXP102", r"映射|mapping", "缺少结构映射（需写出源元素 → 目标元素的对应关系，而非只有名词并列）")

    if not re.search(r"断裂点|失配|disanalog|失效条件|在哪里.*不成立", text, re.I):
        err("EXP103", r"断裂|失配|失效|disanalog", "缺少断裂点（disanalogy）：必须写清迁移在哪个条件不成立")

    if mode in ("solve", "weave"):
        if not re.search(r"本土概念|等价概念|native concept|本领域已有|本土已有", text, re.I):
            err("EXP104", r"概念", "缺少本土概念检查（目标领域是否已有等价机制/术语）")
    else:
        if not re.search(r"本土概念|等价概念|已有概念|意外回响|跨域回响", text, re.I):
            err("EXP104", r"回响|概念", "缺少意外回响或与已有概念的连接")

    if not re.search(r"放弃条件|证伪|kill criterion|kill_criterion|推翻条件", text, re.I):
        err("EXP105", r"证伪|放弃|推翻", "缺少可证伪的放弃条件或推翻条件")

    has_access = bool(ACCESS_RE.search(text))
    identifiers = DOI_RE.findall(text)
    has_url_or_id = bool(identifiers or ARXIV_RE.search(text) or URL_RE.search(text))
    if not has_access or not has_url_or_id:
        err(
            "EXP106",
            r"来源|参考|文献|source",
            "缺少带明确读级（full_text/excerpt/abstract/metadata）且有 DOI/arXiv ID/URL 的文献来源",
        )

    for line_no, line in enumerate(text.splitlines(), 1):
        low = line.lower()
        if "metadata" in low and re.search(r"verified\s*[:=]\s*true", low):
            errors.append({
                "rule": "EXP110",
                "line": line_no,
                "message": "metadata 读级不得标 verified: true",
            })

    if not re.search(r"陈词|老梗|淘汰|意外点|为什么.*想不到|非显然", text, re.I):
        warnings.append({
            "rule": "EXP207",
            "message": "未说明淘汰了哪些陈词滥调类比，也未解释意外点为何非显然",
        })

    recent_cutoff = year - 2
    years = [int(y) for y in YEAR_RE.findall(text) if 1990 <= int(y) <= 2100]
    max_year = max(years) if years else None
    if max_year is None or max_year < recent_cutoff:
        warnings.append({
            "rule": "EXP208",
            "message": f"正文中未出现 {recent_cutoff} 年以来的年份；若已检索确认无近期成果请写明检索范围，否则补一篇新文献",
        })

    if "台账" not in text and "ledger" not in text.lower():
        warnings.append({
            "rule": "EXP211",
            "message": "缺少台账更新说明或本次未落盘原因（应在末尾给出台账与下一跳小节）",
        })
    else:
        saved = _find_line(text, r"已写|已落盘|新增|added")
        unsaved = re.search(r"未落盘|未写入文件|只读环境|未持久化到文件", text)
        if not saved and not unsaved:
            warnings.append({
                "rule": "EXP212",
                "message": "提到台账但未说清本次是否实际写入文件、新增几条",
            })

    return {
        "schema_version": "2.0",
        "ok": not errors,
        "mode": mode,
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "char_count": char_count,
            "cjk_char_count": cjk_char_count,
            "doi_count": len(set(d.lower().rstrip(".") for d in identifiers)),
            "max_year": max_year,
        },
    }


def self_test() -> dict:
    good = (
        "# 测试简报\n"
        + "内容。" * 260
        + "\n## 桥接卡\n- 结构映射：源域限流阀 → 目标队列令牌桶；缓冲 → 地面等待。\n"
        "- 断裂点：航班不可合并而计数任务可合并。\n"
        "- 本土概念：Flink 已有 credit-based 流控，增量在源头主动限流。\n"
        "- 意外点与淘汰的陈词：淘汰了蚁群与市场定价老梗，源域来自气象或工业窑炉。\n"
        "- 可证伪预测与放弃条件：若 P99 未降 30% 则放弃。\n"
        "## 新文研读\n"
        f"来源：某研究 ({date.today().year - 1}). DOI: 10.1234/example.567，读级 abstract，未读全文，证据等级 plausible。\n"
        "## 台账与下一跳\n台账已写入 1 条 reading（新增 1 条），未重复填入 bridge 的 DOI。\n"
    )
    bad = "随便说两句，很神奇，像大脑一样。"
    r_good = validate_text(good)
    r_bad = validate_text(bad)
    return {"ok": r_good["ok"] and not r_bad["ok"], "good_ok": r_good["ok"], "bad_error_rules": [e["rule"] for e in r_bad["errors"]]}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="校验 polymath-edgewalk 2.0 轻量 Markdown 简报的结构与读级诚实度")
    p.add_argument("brief", nargs="?", help="Markdown 简报路径")
    p.add_argument("--mode", choices=["solve", "roam", "weave"], default="solve")
    p.add_argument("--out", help="可选：把 JSON 报告另存到指定路径")
    p.add_argument("--fail-on", choices=["error", "warn"], default="error", help="遇到 warn 也判失败的开关")
    p.add_argument("--self-test", action="store_true", help="运行内置正反例自测")
    return p


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = build_parser().parse_args(argv)
    if args.self_test:
        res = self_test()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1
    if not args.brief:
        print("error: brief path is required unless --self-test", file=sys.stderr)
        return 2
    try:
        text = Path(args.brief).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        print(f"error: cannot read brief: {exc}", file=sys.stderr)
        return 2
    try:
        report = validate_text(text, mode=args.mode)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    print(payload)
    if args.out:
        try:
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(payload + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"error: cannot write report: {exc}", file=sys.stderr)
            return 2
    if report["errors"] or (args.fail_on == "warn" and report["warnings"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
