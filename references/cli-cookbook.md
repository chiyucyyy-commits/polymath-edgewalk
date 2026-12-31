# CLI 命令参考与工程化手册

命令默认于 Skill 根目录执行；跨目录调用时将 `scripts/` 与 `assets/` 替换为 Skill 实际路径，并将 `--ledger`、`--out` 指向用户工作目录。

## 1. 探索台账（`scripts/curiosity_ledger.py`）

路径优先级：`--ledger` > 环境变量 `POLYMATH_LEDGER` > `.polymath/curiosity_ledger.json`。

```bash
# 初始化（非破坏性）与状态统计
python -B -X utf8 scripts/curiosity_ledger.py init --ledger .polymath/curiosity_ledger.json
python -B -X utf8 scripts/curiosity_ledger.py stats --ledger .polymath/curiosity_ledger.json

# 精确与模糊查重（退出码恒为 0，检视 duplicate_exact 与 duplicates[].reason）
python -B -X utf8 scripts/curiosity_ledger.py check --ledger .polymath/curiosity_ledger.json --doi "https://doi.org/10.1234/ABC"
python -B -X utf8 scripts/curiosity_ledger.py check --ledger .polymath/curiosity_ledger.json --kind bridge --mechanism "源机制至目标机制的映射陈述" --source-domain kiln

# 写入文献精读记录（reading 独占 DOI）
python -B -X utf8 scripts/curiosity_ledger.py add --ledger .polymath/curiosity_ledger.json --kind reading --source-domain mycorrhizal_networks --source-family biology_ecology --title "论文完整标题" --doi "10.xxxx/yyyy" --url "https://doi.org/10.xxxx/yyyy" --access full_text --mechanism "核心机制陈述" --surprise 4 --status read --next-question "后续检索问题"

# 写入远域迁移桥（doi 留空，可于 target-context 标注关联 reading id）
python -B -X utf8 scripts/curiosity_ledger.py add --ledger .polymath/curiosity_ledger.json --kind bridge --source-domain kiln_temperature --source-family metallurgy_materials --target-context "关联 reading id 与目标命题" --signatures queue_congestion,feedback_delay --title "桥名" --access full_text --mechanism "源机制 → 目标机制" --disanalogy "反类比边界与失效条件" --native-concept "目标域等价概念及增量" --surprise 4 --status plausible --next-question "最小验证问题"

# 获取前沿推荐（未探索域、open_questions、repeat_candidates）
python -B -X utf8 scripts/curiosity_ledger.py frontier --ledger .polymath/curiosity_ledger.json --atlas assets/domain_atlas.json --target-signatures queue_congestion,feedback_delay
```

退出码：`0` 正常（含精确重复拒写，`added: false`）；`1` 参数或数据错误；`2` I/O 异常。

## 2. 远域罗盘（`scripts/domain_compass.py`）

```bash
python -B -X utf8 scripts/domain_compass.py list-signatures
python -B -X utf8 scripts/domain_compass.py list-domains

# 结构签名采样（默认硬排 cliche_for 非空域、near_cs 权重×0.05、历史域按 1/(1+2*seen) 衰减）
python -B -X utf8 scripts/domain_compass.py sample --signatures queue_congestion,feedback_delay,hysteresis_recovery --count 4 --seed 42 --ledger .polymath/curiosity_ledger.json --exclude-domains "演化论,市场经济"

# 无约束远域采样（省略 --signatures，跨 Shell/PowerShell 通用）
python -B -X utf8 scripts/domain_compass.py sample --count 3 --seed 99 --ledger .polymath/curiosity_ledger.json
```

- `--exclude-domains` 支持 `id`、中英文名、别名及子串匹配；`--exclude-families` 接受 `assets/domain_atlas.json` 的 `families` 键名。
- 仅在用户显式指定陈词源时追加 `--allow-cliche`。
- Python 接口：`domain_compass.sample_domains(...)` 返回含 `shared_tags`、`distance_score`（标签 Jaccard 补集代理）、`seen_count`、`cliche_avoided` 的字典列表。

## 3. 前沿文献采集与全文提取（`scripts/paper_harvest.py`）

```bash
# 四源检索：openalex / europepmc / crossref / arxiv
python -B -X utf8 scripts/paper_harvest.py search --query "英文机制术语" --source openalex --from-year 2024 --to-year 2027 --sort date --limit 8 --ledger .polymath/curiosity_ledger.json --exclude-seen

# 拉取开放全文（优先 --pmcid；--doi 自动反查 PMCID 并在失败时回退 OpenAlex 摘要）
python -B -X utf8 scripts/paper_harvest.py fulltext --pmcid PMC11882455 --out .polymath/papers/p1.txt --force
python -B -X utf8 scripts/paper_harvest.py fulltext --doi 10.1287/opre.46.3.406 --out .polymath/papers/p2_abstract.txt

# 开放 HTML 正文提取（非 PMC 或 XML 500 降级；默认标 excerpt，通读确认完整后可加 --access full_text）
python -B -X utf8 scripts/paper_harvest.py fulltext --url "https://pmc.ncbi.nlm.nih.gov/articles/PMCxxxx/" --out .polymath/papers/p3_html.txt
```

- `search` 返回 `access_hint`：`pmcid_fulltext_available` / `abstract_in_result` / `oa_url_unverified` / `metadata_only`。
- `fulltext` 落盘后以输出 JSON 的 `access` 与 `caveat` 为准；不自动写入台账，须由调用方显式执行 `curiosity_ledger.py add`。
- `--out` 已存在时默认拒绝覆盖（退出码 1），强制覆写加 `--force`。
- 离线测试：`search --input-json <file>` 与 `fulltext --input-xml <file>` 支持无网解析。
- Windows Git Bash 路径提示：向 Windows `python.exe` 传参时使用 `D:/...` 或 `cygpath -w` 规范路径，避免 POSIX `/tmp/...` 路径转换分歧。
- 退出码：`0` 成功；`1` 参数/离线输入错误、目标已存在或无可读摘要/全文；`2` 网络超时、HTTP 429 或 5xx。

## 4. 校验器与 1.x 兼容契约

```bash
# 2.0 Markdown 简报校验（--fail-on warn 开启严格模式）
python -B -X utf8 scripts/validate_exploration.py brief.md --mode solve --out brief.validation.json

# 1.x JSON 契约工具（仅归档、共创打包或回归评测用）
python -B -X utf8 scripts/init_session.py --out session --question "研究命题" --mode standard
python -B -X utf8 scripts/validate_expansion.py session/expansion.json --out session/validation.json --md session/validation.md
python -B -X utf8 scripts/render_report.py session/expansion.json --out session/report.md --validation session/validation.json
python -B -X utf8 scripts/validate_learning.py session/learning_session.json --article session/article.md
python -B -X utf8 scripts/verify_dois.py session/expansion.json

# ZPD 文章库扫描与复习调度（仅用户显式管理文章库时调用）
python -B -X utf8 scripts/learning_ledger.py scan --root "<指定文章目录>" --out session/learning_state.json
python -B -X utf8 scripts/learning_ledger.py review --rating good --stability 1.0 --difficulty 5.0
```

## 5. 发布打包与多端同步

- `scripts/build_release.py` 按白名单打包核心 Skill 资产（顶层目录 `polymath-edgewalk/`，排除 `evals/`、`co-creation/`、`docs/` 及运行时 `.polymath/`）：
  ```bash
  python -B -X utf8 scripts/build_release.py --out dist/polymath-edgewalk.zip
  ```
- `scripts/sync_copies.py` 将白名单资产同步至多目标目录并维护 `.sync-manifest.json`（仅清理受管历史文件，保留目标目录非受管文件），随后逐目标校验 sha256 并运行 `init_session.py --doctor`：
  ```bash
  python -B -X utf8 scripts/sync_copies.py --source . --target "<目标目录1>" --target "<目标目录2>"
  ```
