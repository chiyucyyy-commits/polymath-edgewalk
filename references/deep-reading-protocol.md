# 前沿文献精读协议（Deep Reading Protocol）

本协议将近期学术文献的批判性精读确立为知识交付的核心环节，确保每一次探索均建立在可溯源、可核验的真实研究之上。

## 1. 时效窗口与文献分层

- **默认时效窗口**：主精读文献优先锚定**近 24 个月**发表的研究；开放检索无贴题新作时，可放宽至**近 3–5 年**并在卡片注明实际发表年份与检索范围。
- **前沿文献与源流文献分离**：奠基性经典论文（如 1990–2020 年代经典控制或早期算法文献）可列为“源流文献”以阐明理论谱系，但与近期前沿文献严格区分；若用户显式指定精读经典，标注 `用户指定经典`。
- **开放获取与预印本标注**：arXiv 等预印本须注明 `preprint`（未经同行评审）；正式发表文献优先检索 OpenAlex 的 `is_oa` / `oa_url` 及 Europe PMC 的 `pmcid`。

## 2. 源域术语检索与多源分工

检索应使用**源域学科术语**与机制动词（以 `domain_atlas.json` 的 `query_en` 为起点），避免携带目标域专名导致结果坍缩回本域（例：以 `seedling cold stratification germination timing` 替代 `recommendation cold start inspiration`）。

| 数据源 / 工具 | 学科覆盖与优势 | 证据获取特性 |
|---|---|---|
| `paper_harvest.py --source openalex` | 跨学科综合检索，含摘要重构（`abstract_inverted_index`）与 OA 链接 | 配合 `--from-year`、`--sort date` 与 `--exclude-seen` 筛除已读 |
| `paper_harvest.py --source europepmc` | 生命科学、生态、医学、神经、化学交叉；直连 `pmcid` 全文 | 检索响应常不含摘要，须凭 PMCID 调用 `fulltext --pmcid` |
| `paper_harvest.py --source arxiv` | 物理、数学、工程、计算与定量生物最新预印本 | `--sort date` 追踪前沿；须标注预印本状态 |
| `paper_harvest.py --source crossref` | 正式出版元数据与 DOI 核验 | 多数出版商不向 Crossref 供摘要，空摘要仅作 `metadata` |
| `WebSearch` / `FetchURL` / `bohr` CLI | 行业报告、开放网页、玻尔知识库 | 遇 403/429 如实降级或换源，按实际可读文本定级 |

**退出码规范**：`0` 成功（0 条结果亦为 0，查 `count`）；`1` 参数/输入错误或确实无可读正文/摘要；`2` 超时、HTTP 429 或 5xx（切换数据源重试）。

## 3. 三阶精读法（Three-Pass Critical Reading）

### 第一阶：候选筛选（Metadata & Abstract Screening）
从 6–10 篇候选文献中依三项准则遴选：
1. **机制可陈述性**：是否包含可刻画的因果过程（干预/条件 → 过程 → 结果），而非停留在泛化概念宣言；
2. **证据形态适配**：区分田野观测、受控实验、数值仿真与纯理论综述，匹配目标问题的实证需求；
3. **全文可达性**：优先选取可获取 `full_text`（PMCID XML、arXiv HTML、开放获取全文页）的文献。

### 第二阶：证据锚定精读（Evidence-Anchored Reading）
经 `paper_harvest.py fulltext` 落盘 `.txt` 后分段通读关键章节：
1. **机制骨架**：精读摘要、引言末段（核心贡献）与结果/讨论首尾段，提炼 `X → A → B → C` 因果链；
2. **定量与语境核验（Methods & Results）**：逐项核对关键数值的原文语境——样本量 `n` 与重复次数、实验组/对照组设计、仿真 vs. 实物、体外（*in vitro*）vs. 原位/实地（*in vivo / in situ*）、代理指标与直接观测指标的差异，以及作者披露的局限与负结果；
3. **方法学可迁移性（Methodological Transferability）**：提炼作者用以排除替代性解释的测量、干预或对照设计——方法学结构往往较具体结论更具跨学科迁移价值。

仅获 `abstract` 时，所有陈述严格限定于摘要明示范围，并标注“仅读摘要，未核正文方法与样本细节”。

### 第三阶：知识转译（Knowledge Synthesis）
将核验后的机制与定量边界转译为精读卡，每一项数值均须可回溯至原文段落。

## 4. 前沿文献精读卡规范

```markdown
### 精读卡：<文献短名>
- **书目与证据溯源**：作者 et al. (年份)，《完整标题》，*期刊或 arXiv*，DOI: <DOI> ｜ 读级：`full_text` / `abstract` ｜ OA 链接
- **核心认知增量**：一句凝练陈述，点明最具启发的反直觉机制或实证发现。
- **因果机制链**：条件/输入 X → 过程 A → 反馈/结构 B → 结果 C。
- **定量边界与实验语境**：2–4 项原文核验数值、阈值或效应量，并紧附成立条件（样本量 n、对照组、实验尺度）。
- **方法学亮点与排他性**：作者采用何种测量/干预/对照排除了哪类替代解释，尚存何种混杂因素。
- **局限与反例**：作者明示局限及独立审视发现的外推边界。
- **等价概念检核**：该问题在目标域对应的既有术语及本次机制增量。
- **跨域回响与最小验证**：由此生发的非显然联想，以及 24 小时内可执行的首步观测或检验。
```

## 5. 证据溯源降级树（Access Fallback Tree）

1. **有 PMCID** → `paper_harvest.py fulltext --pmcid PMC... --out ...`。
2. **仅有 DOI** → `paper_harvest.py fulltext --doi 10.... --out ...`（自动经 OpenAlex/Europe PMC 反查 PMCID，失败则回退 OpenAlex 摘要，依输出 `access` 定级）。
3. **PMC XML 异常（500）或非 PMC 开放网页** → `paper_harvest.py fulltext --url "<PMC/OA HTML>" --out ...`（内建正文提取，默认标 `excerpt`；通读确认覆盖方法与结果后可升为 `full_text`；遇反爬挑战页退出码为 1，直接换源）。
4. **OpenAlex 含 `oa_url` / `url`** → 以 `FetchURL` 或开放 HTML 页（如 arXiv HTML）补充获取。
5. **仅存 `metadata`** → 归入“待读书目线索”，不计入主精读卡，不支撑机制论断，另择具备摘要或全文的候选文献补足。
6. **全渠道受阻** → 如实记录检索范围与受阻原因，基于用户既有材料展开分析。
