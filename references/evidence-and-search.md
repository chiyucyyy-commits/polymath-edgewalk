# 检索、证据与引用规则（Evidence and Search）

EDGE-5 的跨域桥接必须建立在**检索到的来源**上，而不是模型记忆。本文规定检索顺序、查询写法、证据台账字段、访问级别与核验标准。

## 1. 检索顺序

对每条候选桥接，按以下顺序检索，并把每次查询写入 `search_log`：

1. **目标领域现状**：目标领域是否已有同类问题、综述或基准？避免把已有概念当新发现。
2. **源领域机制**：源机制的原始论文、综述或元分析是什么？它的范围条件是什么？
3. **本土概念检查**：目标领域是否已有等价概念（例如 person–job fit、off-policy evaluation、survival analysis）？如果有，引用它，并把桥接定位为“迁移/扩展”而非“首次提出”。
4. **负结果/失败案例**：源领域或目标领域有没有失败、反例、边界条件、负面结果？查询 `failure`、`negative results`、`limitations`、`replication`、`bias`、`adverse impact` 等词。
5. **可测量性**：目标领域有没有现成的数据、指标或实验设计能检验预测？如果没有，预测要降级为“探索性”，并在 `limitations` 说明。

> 如果当前环境没有文献检索工具：不要编造来源。把相关证据标为 `verified: false` 或 `evidence_status: "speculative"`，在 `limitations` 写明“未检索到/无法访问”，并建议用户补充检索。模型记忆不能冒充已核验来源。

## 2. 查询写法

### 2.1 目标领域综述

- `<target phenomenon> review`
- `<target phenomenon> survey`
- `<target phenomenon> meta-analysis`
- `<target phenomenon> benchmark`
- 中文：`<目标现象> 综述`、`<目标现象> 元分析`

### 2.2 源机制

- `<mechanism> <target domain>`
- `<source concept> <target concept>`
- `<mechanism> theory`
- `<mechanism> empirical evidence`
- `<mechanism> scope conditions`

### 2.3 本土概念

- `<target phenomenon> construct validity`
- `<target phenomenon> measurement`
- `<target phenomenon> definition`
- `<target phenomenon> theoretical framework`

### 2.4 负结果与边界

- `<mechanism> failure`
- `<mechanism> negative results`
- `<mechanism> limitations`
- `<mechanism> replication`
- `<target phenomenon> bias`
- `<target phenomenon> adverse impact`
- `<target phenomenon> distribution shift`

### 2.5 例子（人岗匹配）

- `job recommender systems review reciprocal fairness`
- `person-job fit meta-analysis demands abilities supplies values`
- `two-sided matching labor market stability`
- `realistic job previews meta-analysis turnover`
- `counterfactual risk minimization logged bandit feedback`
- `algorithmic hiring bias mitigation validity adverse impact`

## 3. 工具路由

按可用性选择；不同环境可能只有其中一部分。**不要因为工具名不同而跳过检索**；用你能用的检索/抓取工具，并在 `search_log.tool` 记录实际使用的工具。

| 目的 | 可用工具（示例） | 说明 |
|---|---|---|
| 学术论文检索 | `paper_search`、`bohr paper search`、`bohr search academic` | 返回标题、作者、期刊、DOI、摘要；优先用 DOI 核验 |
| 学者/机构 | `bohr scholar search` | 需要作者画像或机构筛选时使用 |
| 科学概念/百科 | `bohr wiki` / `bohr sciencepedia` | 用于快速理解术语，不替代一手文献 |
| 知识图谱/论断 | `bohr lkm` | 用于查论断、证据链、论文图谱；注意区分抽取结果与原文 |
| 网页检索 | `web_search`、`bohr search web` | 查综述、标准、政策、数据集、作者主页 |
| 网页/API 抓取 | `web_fetch` | 抓 Crossref/OpenAlex/arXiv API 或出版商页面，核对元数据 |
| 本地 PDF | `pdftotext`、`bohr pdf parse`、`bohr lkm extract` | 需要读全文/表格/公式时使用 |

**元数据核验**：如果 `paper_search` 只返回了引用该论文的二手文献，不要直接把二手文献当一手来源。用标题在 Crossref/OpenAlex/arXiv 查 DOI，核对标题、第一作者、年份、期刊、卷期、页码；确认是同一工作后，再写入证据台账。

## 4. 证据台账字段

每条证据写入 `evidence[]`：

| 字段 | 含义 | 规则 |
|---|---|---|
| `id` | 证据 ID | `E1`、`E2`…，唯一 |
| `claim` | 这条证据支持的具体主张 | 一句话；不要写“支持本文”这种空话 |
| `source_type` | `journal_article` / `preprint` / `book` / `report` / `dataset` / `web` / `expert_input` | 按实际类型填 |
| `citation` | 可读引用 | 作者（年份）. 标题. 期刊/会议, 卷(期), 页码. |
| `identifier` | 稳定标识 | `doi:10.xxxx/...`、`arXiv:...`、`https://...`、`isbn:...`、`pmid:...`、`expert:...` |
| `locator` | 定位 | `Abstract`、`p. 3`、`Section 2.1`、`Table 2`、`Introduction (excerpt)` |
| `quote` | 支持主张的最短原文 | 英文保留原文；中文可翻译但注明“译” |
| `access` | 你实际读到的层级 | `full_text` / `abstract` / `excerpt` / `secondary` / `metadata` / `webpage` |
| `verified` | 是否已核验 | 只有“标识符可解析 + 该访问层级确实支持主张”才为 `true` |
| `retrieved_at` | 检索日期 | `YYYY-MM-DD` |

## 5. 访问级别与 `verified` 的口径

- `full_text`：读了全文（至少读了支持主张的章节/段落）。
- `abstract`：只读了摘要；只能支持摘要中明确陈述的主张。
- `excerpt`：读了检索结果/出版商页面/数据库返回的摘录；只能支持摘录中明确陈述的主张。
- `secondary`：通过二手文献（综述、引用段落）了解一手工作；`quote` 必须是二手文献的原文，并在 `claim` 中写明“据 X 报道”。
- `metadata`：只核对了标题/作者/年份/期刊；**不能**用 `verified: true` 支持内容主张。可以用于“存在性/元数据”证据，但桥接卡的 `source_refs` 不能只靠 metadata 满足 `plausible`。
- `webpage`：读了网页正文（标准、政策、产品文档、数据说明）。

**重要**：`verified: true` 不等于“论文结论正确”，只表示“我们核对了来源，且该来源在记录的访问层级上确实说了这句话”。桥接是否成立仍要看 `disanalogies` 与目标领域的检验。

## 6. 引用卫生

1. **不编造**：没有检索到的 DOI、标题、作者、年份、页码、引文，一律不写；不确定就写 `verified: false` 或删除。
2. **不张冠李戴**：一篇论文只能支持它实际陈述的主张；不要用“有人研究过”代替具体引用。
3. **不堆砌**：一条主张配 1–2 条最直接的来源；不要把 10 篇不相关论文列在 `source_refs` 里充数。
4. **区分一手/二手**：经典结果如果没有读到原文，就用二手综述的摘录，并标 `secondary`；不要假装读了原文。
5. **区分 preprint 与 peer-reviewed**：`source_type: "preprint"` 要保留；不要把 arXiv 预印本写成期刊论文。
6. **记录负面证据**：如果检索到相反结果或失败案例，写进 `stress_tests` 或 `limitations`；不要只挑支持自己的文献。
7. **日期**：`retrieved_at` 用检索当天日期；如果数据库返回的日期不同，以实际检索日期为准。

## 7. 检索日志

`search_log[]` 每条记录：

```json
{
  "query": "job recommender systems review reciprocal fairness",
  "tool": "paper_search",
  "date": "2026-12-24",
  "result": "de Ruijt & Bhulai (2021) arXiv:2111.13576；摘要提到 temporal/reciprocal/fairness 缺口"
}
```

- `quick` 模式可省略；`standard` 至少 2 条，`deep` 至少 4 条。
- 记录“查了什么、在哪查、什么时候查、返回了什么”；失败的查询也记录（`result` 写“未返回直接相关结果”）。
- 这样第二个人可以复现检索，而不是只看到结论。

## 8. 常见错误

- 用 `paper_search` 返回的“引用该论文的论文”当原始论文，导致年份/作者/DOI 错配。
- 只读标题就写“该文证明……”。→ 用 `access: "metadata"` 时不要写内容主张。
- 把综述里的二手陈述当一手实验证据。→ 标 `secondary`，或去查一手论文。
- 用 `https://example.com` 占位。→ 删除或标 `verified: false`；占位文本会被校验器拦截。
- 检索日志写“已检索”但没有 query/tool/date。→ 校验器会警告；补全具体信息。
