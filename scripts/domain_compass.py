#!/usr/bin/env python3
"""Sample far-domain mechanisms by structural signature with reproducible anti-cliche weighting."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import random
import sys
from typing import Any, Iterable, Mapping

DEFAULT_ATLAS_PATH = Path(__file__).resolve().parents[1] / "assets" / "domain_atlas.json"


class _LedgerFormatError(ValueError):
    pass


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _as_list(value: Iterable[str] | str | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [item for item in value if isinstance(item, str) and item.strip()]


def _parse_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def load_atlas(path: str | Path | None = None) -> dict:
    """Load the domain atlas JSON from ``path`` or the repository's assets directory."""
    atlas_path = Path(path) if path is not None else DEFAULT_ATLAS_PATH
    data = json.loads(atlas_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"图集顶层必须是 JSON 对象: {atlas_path}")
    return data


def cliche_ids_for(atlas: dict, target_signatures: Iterable[str] | None) -> list[str]:
    """Return sorted domain ids whose ``cliche_for`` intersects the target signatures."""
    target_set = set(target_signatures or [])
    if not target_set:
        return []
    return sorted(
        domain["id"]
        for domain in atlas.get("domains", [])
        if set(domain.get("cliche_for", [])) & target_set
    )


def domain_distance_proxy(
    domain: Mapping[str, Any],
    target_signatures: Iterable[str] | None,
    target_families: Iterable[str] | None = None,
) -> float:
    """Return a 0-1 structural-distance proxy from tag overlap and domain penalties.

    This is a transparent label-overlap proxy (Jaccard complement), not a real semantic
    embedding distance. CS-adjacent domains and domains in ``target_families`` receive
    additive penalties, capped at 1.0.
    """
    domain_tags = set(domain.get("tags") or [])
    target_tags = set(target_signatures or [])
    union = domain_tags | target_tags
    jaccard = len(domain_tags & target_tags) / len(union) if union else 0.0
    distance = 1.0 - jaccard
    if domain.get("near_cs"):
        distance += 0.25
    families = set(_as_list(target_families))
    if families and domain.get("family") in families:
        distance += 0.3
    return min(1.0, max(0.0, distance))


def _alias_index(atlas: Mapping[str, Any]) -> dict[str, str]:
    index: dict[str, str] = {}
    for domain in atlas.get("domains", []):
        domain_id = domain["id"]
        names = [domain_id, domain.get("name_zh"), domain.get("name_en")]
        names.extend(domain.get("aliases", []) or [])
        for name in names:
            if isinstance(name, str) and name.strip():
                index[name.strip().casefold()] = domain_id
    return index


def _ledger_counts(ledger_domains: Any, alias_to_id: Mapping[str, str]) -> Counter:
    raw_counts: Counter[str] = Counter()
    if ledger_domains is None:
        return raw_counts
    if isinstance(ledger_domains, Mapping):
        for key, value in ledger_domains.items():
            if not isinstance(key, str):
                continue
            try:
                raw_counts[key.strip()] += max(0, int(value))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"台账计数必须是整数: {key!r} -> {value!r}") from exc
    elif isinstance(ledger_domains, str):
        for item in [ledger_domains]:
            raw_counts[item.strip()] += 1
    else:
        for item in ledger_domains:
            if isinstance(item, str) and item.strip():
                raw_counts[item.strip()] += 1

    normalized: Counter[str] = Counter()
    for key, count in raw_counts.items():
        domain_id = alias_to_id.get(key.casefold(), key)
        normalized[domain_id] += count
    return normalized


def _excluded_id_set(atlas: Mapping[str, Any], values: Iterable[str]) -> set[str]:
    normalized_values = {value.strip().casefold() for value in values if value.strip()}
    if not normalized_values:
        return set()
    family_labels = {
        label.strip().casefold(): family_id
        for family_id, label in (atlas.get("families") or {}).items()
        if isinstance(label, str)
    }
    matched: set[str] = set()
    for value in normalized_values:
        if value in family_labels:
            continue
        for domain in atlas.get("domains", []):
            candidates = [domain.get("id"), domain.get("name_zh"), domain.get("name_en")]
            candidates.extend(domain.get("aliases", []) or [])
            lowered = {str(item).strip().casefold() for item in candidates if item}
            if value in lowered or any(
                len(value) >= 2 and (value in alias or (len(alias) >= 3 and alias in value))
                for alias in lowered
            ):
                matched.add(domain["id"])
    return matched


def _excluded_family_set(atlas: Mapping[str, Any], values: Iterable[str]) -> set[str]:
    normalized_values = {value.strip().casefold() for value in values if value.strip()}
    families = set((atlas.get("families") or {}).keys())
    labels = {
        label.strip().casefold(): family_id
        for family_id, label in (atlas.get("families") or {}).items()
        if isinstance(label, str)
    }
    result = {value for value in normalized_values if value in families}
    result.update(labels[value] for value in normalized_values if value in labels)
    return result


def sample_domains(
    target_signatures: Iterable[str] | None = None,
    count: int = 3,
    seed: int | None = None,
    exclude_domains: Iterable[str] | None = None,
    exclude_families: Iterable[str] | None = None,
    ledger_domains: Any = None,
    allow_cliche: bool = False,
    prefer_far: bool = True,
    atlas: dict | None = None,
) -> list[dict]:
    """Sample ``count`` distinct domains without replacement using weighted far-domain draws.

    ``target_signatures`` must belong to ``atlas['signatures']``; ``None`` or ``[]`` means
    an unbiased-by-signature far-domain walk (subject to cliche, CS and ledger penalties).
    Ledger entries keyed by domain id or Chinese/English name reduce a domain's weight by
    ``1 / (1 + 2 * seen_count)``. Near-CS domains receive a 0.05 multiplier.
    """
    atlas_data = atlas if atlas is not None else load_atlas()
    known_signatures = atlas_data.get("signatures") or {}
    if isinstance(target_signatures, str):
        target_list = _parse_csv(target_signatures)
    else:
        target_list = list(target_signatures) if target_signatures is not None else []
    if any(not isinstance(tag, str) for tag in target_list):
        raise ValueError("target_signatures 必须是签名字符串列表")
    unknown = sorted(set(target_list) - set(known_signatures))
    if unknown:
        raise ValueError(f"未知结构签名: {', '.join(unknown)}")
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("count 必须是正整数")

    domains = list(atlas_data.get("domains") or [])
    exclude_id_values = _as_list(exclude_domains)
    excluded_ids = _excluded_id_set(atlas_data, exclude_id_values)
    excluded_families = _excluded_family_set(atlas_data, _as_list(exclude_families))

    target_set = set(target_list)
    cliche_set = (
        set()
        if allow_cliche
        else {domain["id"] for domain in domains if domain.get("cliche_for")}
    )
    cliche_avoided = sorted(
        domain["id"] for domain in domains if domain.get("id") in cliche_set
    )

    seen_by_id = _ledger_counts(ledger_domains, _alias_index(atlas_data))
    candidates: list[tuple[dict, float, float]] = []
    for domain in domains:
        domain_id = domain["id"]
        if domain_id in excluded_ids or domain.get("family") in excluded_families:
            continue
        if domain_id in cliche_set:
            continue
        shared_tags = sorted(set(domain.get("tags", [])) & target_set)
        overlap_count = len(shared_tags)
        distance = domain_distance_proxy(domain, target_list)
        weight = 0.8 if overlap_count == 0 else (1.0 + 0.6 * overlap_count)
        seen_count = int(seen_by_id.get(domain_id, 0))
        weight *= 1.0 / (1.0 + 2 * seen_count)
        if domain.get("near_cs"):
            weight *= 0.05
        if prefer_far:
            weight *= 0.5 + distance
        candidates.append((domain, weight, distance))

    if count > len(candidates):
        raise ValueError(f"排除后候选领域仅剩 {len(candidates)} 个，少于请求数量 {count}")

    rng = random.Random(seed)
    results: list[dict] = []
    pool = list(candidates)
    for _ in range(count):
        total_weight = sum(item[1] for item in pool)
        pick = rng.random() * total_weight
        cumulative = 0.0
        chosen_index = len(pool) - 1
        for idx, item in enumerate(pool):
            cumulative += item[1]
            if pick <= cumulative:
                chosen_index = idx
                break
        domain, _, distance = pool.pop(chosen_index)
        shared_tags = sorted(set(domain.get("tags", [])) & target_set)
        record = dict(domain)
        record["shared_tags"] = shared_tags
        record["cliche_avoided"] = list(cliche_avoided)
        record["distance_score"] = round(distance, 3)
        record["seen_count"] = int(seen_by_id.get(domain["id"], 0))
        results.append(record)
    return results


def _read_ledger_counter(ledger_path: str) -> Counter:
    path = Path(ledger_path)
    try:
        raw_text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Counter()
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise _LedgerFormatError(f"台账 JSON 格式非法: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("entries"), list):
        raise _LedgerFormatError("台账 JSON 必须包含 entries 数组")
    counter: Counter[str] = Counter()
    for entry in payload["entries"]:
        if not isinstance(entry, dict):
            raise _LedgerFormatError("台账 entries 中的每一项必须是 JSON 对象")
        source_domain = entry.get("source_domain")
        if source_domain is None or source_domain == "":
            continue
        if not isinstance(source_domain, str):
            raise _LedgerFormatError("台账 source_domain 必须是字符串")
        counter[source_domain.strip()] += 1
    return counter


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="按结构签名从远域图集采样领域机制（抗陈词、抗重复、可复现）"
    )
    parser.add_argument("--atlas", default=None, help="可选自定义图集 JSON 路径（也可放在子命令后）")
    subparsers = parser.add_subparsers(dest="command", required=True)

    sample_parser = subparsers.add_parser("sample", help="采样远域领域候选")
    sample_parser.add_argument("--signatures", default="", help="逗号分隔的结构签名标签，可传空串")
    sample_parser.add_argument("--count", type=int, default=3, help="采样数量，默认 3")
    sample_parser.add_argument("--seed", type=int, default=None, help="随机种子，用于确定性复现")
    sample_parser.add_argument("--exclude-domains", default="", help="逗号分隔的领域 id 或中文名")
    sample_parser.add_argument("--exclude-families", default="", help="逗号分隔的领域族 id")
    sample_parser.add_argument("--ledger", default=None, help="可选 JSON 台账路径（读取 entries[].source_domain）")
    sample_parser.add_argument("--allow-cliche", action="store_true", help="允许默认陈词源进入候选（仅当用户点名这些领域时开启）")
    sample_parser.add_argument("--atlas", default=argparse.SUPPRESS, help="可选自定义图集 JSON 路径")

    list_parser = subparsers.add_parser("list-signatures", help="列出全部结构签名及中文说明")
    list_domains_parser = subparsers.add_parser("list-domains", help="列出图集领域 id、中文名、族与别名，便于把用户禁用词映射成精确排除项")
    list_parser.add_argument("--atlas", default=argparse.SUPPRESS, help="可选自定义图集 JSON 路径")
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code == 0 else 1

    try:
        if args.command == "list-domains":
            atlas = load_atlas(getattr(args, "atlas", None))
            print(json.dumps([
                {k: d.get(k, []) for k in ("id", "name_zh", "name_en", "family", "aliases", "cliche_for", "near_cs")}
                for d in atlas.get("domains", [])
            ], ensure_ascii=False, indent=2))
            return 0

        if args.command == "list-signatures":
            atlas = load_atlas(getattr(args, "atlas", None))
            print(json.dumps(atlas["signatures"], ensure_ascii=False, indent=2))
            return 0

        if args.command == "sample":
            atlas = load_atlas(getattr(args, "atlas", None))
            target_signatures = _parse_csv(args.signatures)
            ledger_counter = _read_ledger_counter(args.ledger) if args.ledger else Counter()
            candidates = sample_domains(
                target_signatures=target_signatures,
                count=args.count,
                seed=args.seed,
                exclude_domains=_parse_csv(args.exclude_domains),
                exclude_families=_parse_csv(args.exclude_families),
                ledger_domains=ledger_counter,
                allow_cliche=args.allow_cliche,
                atlas=atlas,
            )
            cliche_excluded = (
                []
                if args.allow_cliche
                else sorted(
                    domain["id"] for domain in atlas["domains"] if domain.get("cliche_for")
                )
            )
            signature_labels = {
                tag: atlas["signatures"][tag]
                for tag in dict.fromkeys(target_signatures)
            }
            output = {
                "candidates": candidates,
                "cliche_excluded": cliche_excluded,
                "signature_labels": signature_labels,
            }
            print(json.dumps(output, ensure_ascii=False, indent=2))
            return 0
    except (json.JSONDecodeError, OSError) as exc:
        print(f"error: 文件读取失败: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"error: 未知子命令 {args.command!r}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
