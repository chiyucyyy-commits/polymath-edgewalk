# 学习台账与去重（Learning Ledger）

`scripts/learning_ledger.py` 负责读取多个项目的认知拓展档案，生成学习状态，检查拟选主题是否重复，并在需要时向索引追加一行。

## 1. 支持的档案格式

- **Markdown 表格**：表头含 `日期`、`标题`、`核心概念`、`档位`、`延伸线`（或 `留下的延伸线`）；可选 `项目`、`原文件`/`文章文件`。
- **条目式台账**：`ledger.md` 里的 `## 日期 ｜ 第 N 篇` + `- 标题：...` / `- 核心概念：...` / `- 档位：...` / `- 延伸线：...`。扫描器会自动解析并去重合并到 `articles[]`。
- **下一档候选**：标题含 `下一`/`候选`/`延伸线` 的段落下的 `-`/`*` 列表项。

## 2. 命令

### 2.1 扫描

```bash
python -X utf8 scripts/learning_ledger.py scan \
  --root "docs/每日认知拓展" \
  --root "../project-b/docs/每日认知拓展" \
  --root "../project-c/认知拓展日课" \
  --out learning_state.json
```

输出 JSON：

```json
{
  "schema_version": "1.0",
  "generated_at": "2026-12-24",
  "roots": [{"label": "...", "index": "...", "kind": "markdown_archive", "articles": 5}],
  "articles": [
    {"date": "2026-12-23", "project": "ExampleProject", "title": "名次的价格", "concepts": ["..."], "terms": ["NDCG", "AUC"], "level": "第 5 档", "extension": ["..."], "source": "..."}
  ],
  "covered_topics": ["标题", "核心概念原文", "..."],
  "covered_terms": ["AUC", "NDCG", "IRT", "..."],
  "next_candidates": ["局部依赖检验 · IRT 三参数模型 · ..."],
  "levels": ["第 1 档（2026-12-21）：..."],
  "stats": {"roots": 3, "articles": 11, "next_candidates": 5, "levels": 5}
}
```

> 提示：同时支持表格索引（`index.md`）与条目式台账（`ledger.md`）；若同一标题同时出现在表格与条目中，扫描器会按规范化标题自动去重。

### 2.2 检查重复

```bash
python -X utf8 scripts/learning_ledger.py check \
  --state learning_state.json \
  --title "一次只做一道刚刚好的题：项目反应理论与自适应测验" \
  --concepts "项目反应理论（IRT）；三参数模型；计算机化自适应测验（CAT）；Fisher 信息量" \
  --out dedup.json
```

输出：

```json
{
  "checked": true,
  "duplicate": false,
  "matches": [],
  "suggestion": "未发现重叠；可以继续，但请记录检索范围与关键词。"
}
```

匹配规则：

- 标题/概念的规范化精确匹配；
- 长度 ≥4 的子串包含；
- 拉丁缩写/术语（如 IRT、NDCG、AUC、LCA）的词级重叠；
- CJK 字符二元组（bigram）+ 拉丁词的 Jaccard 模糊相似度（默认 `--threshold 0.45`），用于捕获换词重述的中文主题；
- 发现重叠时退出码 1（`--allow-duplicate` 可改为 0）。

**判定口径**：

- `duplicate`：同一主题/同一核心概念，换标题重讲 → 不做。
- `extension`：同一主题的新角度/新证据/新项目落点 → 可以做，开头写明“接续某篇”，并说明新增什么。
- `revisit_with_new_angle`：必须重讲但角度不同 → 可以做，在 `dedup.overlap` 记录原篇与新增角度。

### 2.3 追加索引行（先 dry-run）

```bash
python -X utf8 scripts/learning_ledger.py append \
  --index docs/每日认知拓展/index.md \
  --date 2026-12-24 \
  --title "..." \
  --concepts "..." \
  --level "第 6 档" \
  --extension "..." \
  --dry-run
```

确认 `row` 与 `insert_after_line` 后去掉 `--dry-run` 写入。脚本会找表头含 `日期`/`标题` 的第一张表，在最后一行后插入，并按表头列名填值（缺失列填 `—`）。写入前会保留原换行风格。

### 2.4 动态复习调度（Adaptive Review）

```bash
python -X utf8 scripts/learning_ledger.py review \
  --rating good \
  --stability 1.0 \
  --difficulty 5.0 \
  --retention 0.9 \
  --out review_schedule.json
```

根据学习者对三问的自评（`again` / `hard` / `good` / `easy`），零依赖计算新的记忆稳定性 `stability_days`、难度 `difficulty`、建议档位变化 `recommended_level_delta`（`-1` / `0` / `+1`）以及 3 阶段复习日程（`recall` / `transfer` / `synthesis`）。

## 3. 在 `learning_session.json` 里的记录

```json
{
  "learning_roots": [
    {"label": "ExampleProject", "index_path": "docs/learning_notes/index.md", "kind": "project_archive"},
    {"label": "ModelEvalLab", "index_path": ".../index.md", "kind": "project_archive"},
    {"label": "DailyStudy", "index_path": ".../ledger.md", "kind": "project_archive"}
  ],
  "dedup": {
    "checked": true,
    "covered_topics": ["信度与效度", "潜在类别分析", "概化理论", "选择偏倚", "排序评估与 NDCG", "..."],
    "overlap": [
      {"topic": "IRT 三参数模型", "status": "new", "note": "出现在 index.md 的下一档候选，但三处档案均无专篇"}
    ],
    "decision": "new_topic",
    "new_terms": ["item characteristic curve", "Fisher information", "computerized adaptive testing"]
  }
}
```

## 4. 常见问题

- **路径含中文/空格**：用引号包住；脚本用 `pathlib`，Windows 反斜杠/正斜杠都行（文档示例用正斜杠）。
- **多个项目索引列不同**：脚本按表头列名匹配，不要求列顺序一致；缺列填 `—`。
- **条目式台账**：支持 `## 日期 ｜ ...` + `- 标题：...` / `- 核心概念：...` 格式自动解析；非标准自定义格式仍可手工补 `covered_topics`。
- **不要为了去重而删掉已有内容**：只读扫描；`append` 只在显式调用时写一行。
- **隐私**：档案路径可能含用户名；不要把本机绝对路径写进 Skill 的 `SKILL.md`/`references/`，只放在本次 `learning_session.json` 或 `workspace.json` 里。
