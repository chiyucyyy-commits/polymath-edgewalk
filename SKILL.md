---
name: polymath-edgewalk
description: "当用户需要借助异域机制解决当前难题、探寻非显然的跨学科知识关联、开拓陌生领域、精读近期学术文献、持续获取新知并打破思维定势（学无止境、灵感枯竭、跨域迁移、远域类比、新文献深读、知识前沿、通识探微、边界漫步、serendipity、cross-domain transfer）时触发；用户点名 polymath-edgewalk 时同样触发。不适用：纯格式排版、机械润色、不涉新知获取的常规事实检索。"
---

# polymath-edgewalk 2.0（通识探微 · 跨域格致）

> 核心准则：每一次对话皆有新知与真得——在异域机制中觅得非显然之关联，持续开拓未知疆界，精读前沿文献，以他山之石攻此域之困，学无止境。

版本 `2.0.0` ｜ MIT ｜ Python 3.10+ 纯标准库。命令默认于 Skill 根目录执行；跨目录调用时替换 `scripts/`、`assets/` 为本 Skill 实际路径。运行时台账与下载文献一律写入**用户工作目录**，不污染 Skill 安装目录。完整参数见 `references/cli-cookbook.md`。

## 每次运行的四项知识交付（Epistemic Deliverables）

跨会话持续探索由持久化探索台账（Curiosity Ledger）驱动。每次触发均须完成一个完整的格致闭环并交付以下四项产物：

1. **非显然远域迁移桥（Far-Domain Transfer Bridge）**：取自目标领域常识半径之外的真实学科，须具结构映射、反类比边界、等价概念检核与证伪判据（`roam` 侧重深读时可精简为跨域回响，但仍须陈述具体机制而非修辞隐喻）。
2. **近期前沿文献精读卡（Recent Literature Synthesis）**：基于真实检索与明确证据溯源分级，默认锚定**近 24 个月**发表文献（放宽至 3–5 年须注明检索窗口与原因）。经典奠基文献可列为“源流文献”，与近期前沿严格区分。
3. **高密度认知增量（Actionable Epistemic Gain）**：提炼反直觉机制、定量边界条件或可迁移的方法学设计，所有论断严格对齐实读证据级别。
4. **探索台账读写（Ledger Persistence）**：起始查重并读取未竟前沿问题，结束以 `curiosity_ledger.py add` 落盘新文献、迁移桥与下一阶段探索问题（`next_question`）。只读环境或禁写场景下，于文末附标准增量 JSON 并标明“本次未落盘”。

## 六项核心规范

1. **大胆迁移，诚实定级**：鼓励高跨度假说生成，并以证据等级明确区分状态：`speculative`（源机制未核/纯线索）、`plausible`（源机制已核、目标域未实证）、`verified`（双侧均已实证）。
2. **高频先验抑制（High-Prior Cliché Suppression）**：默认排除演化论、蚁群/蜂群、市场供需、免疫攻防、生态位、大脑突触、泛排队论、波粒二象性等过度泛化隐喻（用户显式指定除外）。每次须列明 **≥2 项主动淘汰的常见类比及其理由**，并通过 `list-domains` 将用户禁词精确映射至 `id`/别名及同族 `--exclude-families`。
3. **远近域区分（Far- vs. Near-Transfer）**：同构近亲（如软件工程问题引用网络流控、数据库队列或同类推荐算法）仅作本土参照，不充当远域主桥。
4. **证据溯源分级与主张对齐**：`metadata` 仅作待读书目线索，不支撑机制论断且严禁标 `verified: true`；`abstract` 仅支撑摘要显式结论；`full_text` 方可引述方法细节与表格数据。`verify_dois.py` 仅验证标识符存在性。
5. **零阻断交付与作用域隔离**：单轮直接交付完整新知，不设前置反问或强制复习模板（可选练习置于文末折叠）。除默认台账或用户显式指定路径外，严格隔离外部目录与私人笔记。
6. **高信息密度与紧凑篇幅**：默认纯汉字正文 `solve` 1,500–4,000 字、`roam` 1,500–4,500 字（用户要求详述时放开；英文引文与链接不计入）。日常直出 Markdown，不强制构建旧版 JSON session；中文引号一律使用标准双引号“”，禁用直角引号。

## 模式路由

| 模式 | 适用情境 | 交付重心 |
|---|---|---|
| `solve` 异域求解 | 携具体瓶颈、故障或系统约束，借异域机制破局 | 结构抽象 → 远域迁移桥（1–3 座）→ 新文精读卡 → 最小判别性实验 |
| `roam` 拓疆精读 | 开拓陌生学科、精读近期论文、汲取跨界新知 | 远域采样 → 主文献三阶精读（1 篇为主）→ 认知增量 + 跨域回响 |
| `weave` 异脉织联 | 给定两个及以上看似无涉的主题，探寻深层同构 | 双端结构抽象 → 共享不变量 / 边界对象 → 交叉桥接 + 合成实验 |

## 格致五阶（Five-Stage Inquiry Loop）

### 第一阶：台账探察、禁词映射与结构抽象
台账路径优先级：`--ledger` > 环境变量 `POLYMATH_LEDGER` > 当前工作目录 `.polymath/curiosity_ledger.json`（首次 `stats` 返回 0 条，`add` 自动建库）。

```bash
python -B -X utf8 scripts/curiosity_ledger.py stats --ledger .polymath/curiosity_ledger.json
python -B -X utf8 scripts/domain_compass.py list-signatures
python -B -X utf8 scripts/domain_compass.py list-domains
```

剥离目标领域表层术语，将其抽象为**因果约束与关系不变量**，从签名表中选取 2–4 个结构标签（如 `queue_congestion,feedback_delay,hysteresis_recovery`）。`roam` 无特定命题时可使用空签名；若 `frontier` 存有 `open_questions` 且用户未指定新题，优先承接其中一项延续探索。

### 第二阶：双轨远域采样（结构签名 × 无约束采样）

```bash
python -B -X utf8 scripts/domain_compass.py sample --signatures queue_congestion,feedback_delay --count 3 --seed 42 --ledger .polymath/curiosity_ledger.json --exclude-domains "演化论,市场经济"
python -B -X utf8 scripts/domain_compass.py sample --count 3 --seed 7 --ledger .polymath/curiosity_ledger.json
```

合并去重两组共 6 个候选域，择优 1–3 个进入检索：优先 `seen_count == 0`、分属不同 `family`、且至少包含 1 个未涉足领域族。图集内 `mechanisms` 仅作检索线索，须经文献检索核实。

### 第三阶：源域术语检索与原文精读
以源域 `query_en` 或英文机制术语检索，避免以目标域专名回搜本域。优先利用 `bohr`（见 `references/bohrium-knowledge-integration.md`）、平台 `WebSearch` 或内置四源采集器：

```bash
python -B -X utf8 scripts/paper_harvest.py search --query "英文机制短语" --source openalex --from-year 2024 --sort date --limit 8 --ledger .polymath/curiosity_ledger.json --exclude-seen
python -B -X utf8 scripts/paper_harvest.py search --query "源域英文机制词" --source europepmc --from-year 2024 --limit 8 --ledger .polymath/curiosity_ledger.json --exclude-seen
python -B -X utf8 scripts/paper_harvest.py search --query "源域英文机制词" --source arxiv --sort date --limit 8 --ledger .polymath/curiosity_ledger.json --exclude-seen
python -B -X utf8 scripts/paper_harvest.py fulltext --pmcid PMCxxxx --out .polymath/papers/p1.txt
python -B -X utf8 scripts/paper_harvest.py fulltext --doi 10.xxxx/yyyy --out .polymath/papers/p2.txt
python -B -X utf8 scripts/paper_harvest.py fulltext --url "https://pmc.ncbi.nlm.nih.gov/articles/PMCxxxx/" --out .polymath/papers/p3.txt
```

- 依据 `access_hint` 路由阅读：`pmcid_fulltext_available` 优先 `fulltext --pmcid`；`abstract_in_result` 可直接援引其 `abstract`；`oa_url_unverified` / `metadata_only` 在获取正文或摘要前仅作线索。`fulltext` 落盘后以输出 JSON 的 `access` 为准，并分段通读 `.txt` 核验定量数据。
- 遇退出码 `2`（限流/超时/网络异常）切换数据源；退出码 `1`（无可读全文/摘要）按 `references/deep-reading-protocol.md` 降级树处理。默认交付 1–2 张主精读卡（用户指定“一篇”时严格交付 1 张主卡，旁证摘要仅在补齐关键机制缺口时附加 0–2 张）。

### 第四阶：撰写精读卡与远域迁移桥
- **远域迁移桥（七要素完备）**：① 源机制与文献溯源（含 DOI/URL 与读级）→ ② 结构映射（≥3 组源元素 → 目标元素关系对应）→ ③ 反类比边界与失效条件（disanalogy）→ ④ 等价概念检核（目标域已有机制及本次增量）→ ⑤ 非显然性解释 → ⑥ 可证伪预测与证伪判据（指标与阈值）→ ⑦ 最小判别性实验（对照、判据、样本规模、成本与终止条件）。
- **文献精读卡**：书目与读级、核心认知增量（一句话）、因果机制链、2–4 项核验定量边界（样本量/对照/实验语境）、方法学亮点、局限与反例、等价概念检核。若目标域已有完全同构方案，如实说明增量或降级处理。

### 第五阶：台账归档与前沿延续

```bash
python -B -X utf8 scripts/curiosity_ledger.py add --ledger .polymath/curiosity_ledger.json --kind reading --source-domain 源域id或中文名 --source-family 领域族id --title "文献标题" --doi "10.xxxx/yyyy" --access full_text --mechanism "核心机制一句话" --surprise 4 --next-question "具体下一跳问题"

python -B -X utf8 scripts/curiosity_ledger.py add --ledger .polymath/curiosity_ledger.json --kind bridge --source-domain 源域id --source-family 领域族id --target-context "用户问题一句话" --signatures queue_congestion,flow_control --title "桥名" --access full_text --mechanism "源机制 → 目标机制" --disanalogy "失效条件" --native-concept "等价概念" --surprise 4 --status plausible --next-question "下一步验证问题"
```

- **去重约定**：`reading` 记录文献 DOI，`bridge` 的 `doi` 留空（防跨 kind 精确 DOI 冲突），可于 `target_context` 标注关联 `reading` id。若 `reading` 触发 `duplicate_exact: true`，换读未收录新文（显式重读加 `--allow-repeat`）。
- 写入后执行 `stats` 回读核验（全文精读篇数取 `reading_by_access.full_text`），文末须含 **`## 探索台账与前沿延续`** 小节，载明路径、实际新增条数（或未落盘说明与增量 JSON）、去重计数及 1–2 个可检索的后续问题。

## 输出结构模板

```markdown
# 跨域格致简报：<一句话主题>
> 模式：solve/roam/weave ｜ 目标命题：… ｜ 台账去重：…
## 1. 远域路径与陈词抑制
（结构签名、≥2 项淘汰的常见类比及理由、用户禁词映射、入选源域及其非显然性）
## 2. 前沿文献精读卡
（书目+DOI/URL+读级；一句话新知、因果机制链、定量边界、方法学亮点、局限与反例、等价概念检核）
## 3. 远域迁移桥 / 跨域回响
（七要素完备，标明意外度与证据等级；简要交代落选候选域）
## 4. 探索台账与前沿延续
（台账路径、写入/未落盘状态、去重统计、1–2 项具体后续问题）
```

可选结构校验：`python -B -X utf8 scripts/validate_exploration.py brief.md --mode solve`。

## 协议导航、兼容轨道与自检

- **核心协议（按需查阅）**：`references/surprise-engine.md`（结构映射与意外度锚点）、`references/deep-reading-protocol.md`（三阶精读与降级树）、`references/curiosity-ledger-spec.md`（台账规范与前沿推进）、`references/cli-cookbook.md`（全量 CLI 手册）、`references/rubric.md`、`references/evaluation-protocol.md`。
- **兼容轨道**：`init_session.py`、`validate_expansion.py`、`validate_learning.py`、`eval_benchmark.py`、`evolve_skill.py` 及 ZPD-6 教学轨仅用于归档、评测或用户显式请求教学辅导时叠加。

```bash
python -B -X utf8 scripts/init_session.py --doctor
python -B -X utf8 -m unittest discover -s tests
python -B -X utf8 scripts/validate_exploration.py --self-test
python -B -X utf8 scripts/eval_benchmark.py --self-test
```

学术诚信红线：端到端效果以去标签盲评为准；严禁伪造引用、读级与实验数据，不静默改写 `SKILL.md` 或自动对外发布。
