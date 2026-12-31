# 校验规则表（Validation Rules）

`scripts/validate_expansion.py` 是离线、确定性的结构校验器。它检查“这份认知拓展是否按协议写完整、证据是否可追溯、桥接是否不是隐喻”，**不判断桥接在科学上是否成立**。科学成立与否由 `references/rubric.md` 的人工/独立评审负责。

## 退出码

| 退出码 | 含义 |
|---:|---|
| 0 | 没有达到 `--fail-on` 阈值的发现（默认只把 `error` 当失败） |
| 1 | 至少一条达到阈值的发现 |
| 2 | 输入文件不存在、无法解析或顶层不是 JSON 对象 |

`--fail-on` 可选 `error`（默认）、`warn`、`never`。`--self-test` 跑内置夹具并返回 0/1。

## 模式最低要求

| 项目 | quick | standard | deep |
|---|---:|---:|---:|
| 假设 | 2 | 3 | 4 |
| 边界 | 2（≥2 类） | 4（≥3 类） | 5（≥4 类） |
| 桥接（可豁免） | 1 | 3（或 ≥1 且写 ≥30 字 `why_fewer_bridges`） | 5（或 ≥1 且写 ≥30 字 `why_fewer_bridges`） |
| 每张桥接映射对 | 2 | 3 | 3 |
| 压力测试 | 1 | 2 | 4 |
| 每个压力测试的竞争解释 | 1 | 2 | 2 |
| 假设（verification） | 1 | 2 | 3 |
| 证据条目 | 0 | 3 | 6 |
| 放弃的想法 | 0 | 1（warn） | 2（warn） |
| 检索日志 | 0 | 2（warn） | 4（warn） |
| 局限 | 1 | 2 | 3 |

## 规则表

### 结构与总体

| 规则 | 级别 | 检查 | 修复 |
|---|---|---|---|
| `SCH000` | error | 顶层不是对象 | 用 `assets/expansion.template.json` 重建 |
| `SCH001` | error | `schema_version` 不是 `1.0` | 设为 `"1.0"` |
| `SCH002` | error | `mode` 不是 quick/standard/deep | 改为合法模式 |
| `SCH003` | warn | `language` 不是 zh/en | 设为 `zh` 或 `en` |
| `SCH004` | warn | `title` 为空 | 写一个短标题 |
| `SCH005` | warn | `constraints` 不是列表 | 改为字符串列表 |
| `GEN001` | error | 必填字段含 TODO/TBD/待补/占位 | 填入真实内容或删除该项 |
| `SUM001` | error | `summary` 为空 | 写 3–5 句证据有界的总结 |
| `SUM002` | warn | `summary` 少于 40 字 | 补上框架变化、最强桥接、下一步 |
| `SUM003` | warn | `summary` 超过 1500 字 | 细节移到正文 |
| `SUM004` | warn | `summary` 含“首创/填补空白/颠覆/显著提升”等过度声称 | 按证据强度改写 |

### 定框（Frame）

| 规则 | 级别 | 检查 | 修复 |
|---|---|---|---|
| `FRM001` | error | `question` 为空 | 填入研究问题/主张/问题陈述 |
| `FRM002` | error | `decision` 为空 | 写明这次拓展要服务什么决策 |
| `FRM003` | error | `frame` 不是对象 | 按模板重建 |
| `FRM004` | error | `restated_question`/`current_frame`/`evidence_standard`/`success_criterion` 为空 | 逐项填写 |
| `FRM005` | error | `disciplines` 为空或含空项 | 写出当前学科/范式 |
| `FRM006` | error | 假设数量低于模式下限 | 补足假设 |
| `FRM007` | error | 假设缺 id/text，或 id 重复 | 用 A1、A2…唯一编号 |
| `FRM008` | error | 假设 status 不是 stated/inferred/unexamined | 如实标注 |
| `FRM009` | error | `stated` 假设没有引文，或引文写“未说明” | 贴原文，或改为 inferred |
| `FRM010` | warn | 假设没有 evidence | 写“not stated”或贴原文 |
| `FRM011` | warn | scale 缺 time/space/organization | 明确尺度 |
| `FRM012` | warn | `known_unknowns` 为空/非列表 | 列出影响决策的未知 |

### 证据（Evidence）

| 规则 | 级别 | 检查 | 修复 |
|---|---|---|---|
| `EVD000` | error | 证据数量低于模式下限 | 检索并补充来源 |
| `EVD001` | error | evidence 非列表、条目非对象、id 缺失/重复 | 用 `{id,claim,...}` 结构，唯一 ID |
| `EVD002` | error | 必填字段缺失；`verified` 时缺 identifier/locator；`verified` 却只有 metadata | 补全字段；metadata 只能 `verified: false` |
| `EVD003` | error | source_type/access/verified 类型或取值非法；identifier 格式非法 | 按枚举与 DOI/arXiv/URL 格式填写 |
| `EVD004` | error | 桥接引用了不存在的证据 ID | 补证据或修正 `source_refs` |
| `EVD004` | warn | 未核验证据没有 identifier | 补 URL/DOI，或标为 expert_input |
| `EVD005` | error | secondary 证据没有 quote | 贴二手文献原句 |
| `EVD005` | warn | 已核验证据没有 quote | 贴最短支持句 |
| `EVD006` | warn | `retrieved_at` 不是 YYYY-MM-DD 或日期非法 | 用 ISO 日期 |
| `EVD007` | error | 证据字段含占位文本 | 填真实内容 |

### 边界（Boundaries）

| 规则 | 级别 | 检查 | 修复 |
|---|---|---|---|
| `BND001` | error | boundaries 非列表或数量不足 | 补边界 |
| `BND002` | error | 条目非对象、id 缺失/重复、type 非法 | 用 8 类类型与唯一 ID |
| `BND003` | error | evidence 为空/泛泛（“无”“未说明”） | 贴输入中的具体短语 |
| `BND003` | warn | evidence 少于 6 字 | 贴足够定位的文本 |
| `BND004` | error | severity 非法；不同边界类型数不足 | 用 blocking/material/minor；覆盖不同类型 |
| `BND005` | error | why_it_bounds/crossing_gain/crossing_risk 为空 | 写清为什么、收益、风险 |
| `BND006` | warn | 所有边界都是 minor | 检查是否至少有一条能改变决策 |
| `BND007` | warn | 所有边界引用同一段证据 | 每条边界指向不同短语/前提 |

### 桥接（Bridges）

| 规则 | 级别 | 检查 | 修复 |
|---|---|---|---|
| `BRG001` | error | bridges 非列表或数量不足且无有效 `why_fewer_bridges` 豁免 | 补桥接或写 ≥30 字 `why_fewer_bridges` |
| `BRG015` | warn | 桥数低于模式默认下限但已提供 ≥30 字 `why_fewer_bridges` | 豁免放行，确认淘汰理由真实 |
| `BRG002` | error | 条目非对象、id 缺失/重复、必填字段为空、operator/evidence_status/priority 非法 | 按桥接卡模板补全 |
| `BRG003` | error | 映射对少于下限，或 mapping 项缺 source/target/relation | 写具体实体/关系映射 |
| `BRG004` | error | 没有 disanalogy，或写成“无/不适用” | 写具体失配 |
| `BRG005` | error | （保留）预测为空 | 写可检验预测 |
| `BRG006` | error | （保留）kill criterion 为空 | 写放弃条件 |
| `BRG007` | error | `plausible` 没有读-level 已核验来源；`verified` 少于 2 条（未标 `supports` 时），或在标了 `supports` 时缺少 `source/both` 或 `target/both` 读级证据 | 补目标域/源域读级证据，或降级为 plausible |
| `BRG016` | warn | `verified` 桥接的证据未全部标合法 `supports`（部分标或全未标），无法确认显式双侧归属 | 给每条引用证据标 `supports`（全未标时回退计数规则） |
| `BRG017` | warn | `disanalogies` 只写“领域不同/背景不同/不完全相同”等空话 | 写具体失效的机制、激励或范围条件 |
| `BRG008` | warn | `speculative` 没有任何 source_refs | 至少写出推测所依据的来源 |
| `BRG009` | warn | 失配/预测/放弃条件过短，或预测/放弃条件没有可检验/条件线索 | 改写为可观察比较或阈值 |
| `BRG010` | error | 评分不是 1–5 的数字 | 按 rubric 打分 |
| `BRG010` | warn | 映射关系写成“相似/对应” | 写结构关系 |
| `BRG011` | warn | `native_concept_check` 过短或写“无” | 记录检索范围与结果 |
| `BRG012` | warn/info | P1 加权分 < 3.5；P3 加权分 ≥ 4.5 | 复核优先级 |
| `BRG013` | warn | source_domain 与 target_domain 相同 | 改为真正的跨域，或标注为领域内迁移 |
| `BRG014` | warn | 桥接超过 10 张 | 保留最强 3–6 张，其余记入 discarded/new_questions |

### 压力测试（Stress Tests）

| 规则 | 级别 | 检查 | 修复 |
|---|---|---|---|
| `STR001` | error | stress_tests 非列表或数量不足 | 补压力测试 |
| `STR002` | error | bridge_id 未知；P1 桥接未被覆盖 | 覆盖所有 P1 |
| `STR003` | error | 竞争解释数量不足；缺 negative_transfer_check；缺红队问题；verdict 非法；reason 为空 | 按清单补全 |
| `STR003` | warn | 竞争解释/理由为空或过短 | 写具体内容 |
| `STR004` | info | 所有裁决都是 keep | 确认不是走过场；记录 near-miss |

### 最小验证（Verification）

| 规则 | 级别 | 检查 | 修复 |
|---|---|---|---|
| `VER001` | error | verification 非对象；判别问题/最小测试/决策规则/成本/停止条件为空 | 补全最小验证 |
| `VER002` | error | data_or_sources 为空；假设数量不足；假设缺字段/ID 重复 | 写清数据与竞争假设 |
| `VER003` | warn | 竞争假设预测相同；决策规则没有 if/then/otherwise | 让预测可区分，规则可执行 |

### 认知更新（Cognitive Update）

| 规则 | 级别 | 检查 | 修复 |
|---|---|---|---|
| `UPD001` | error | cognitive_update 非对象；before/after 为空/非列表 | 写前后框架 |
| `UPD001` | warn | before 与 after 完全相同 | 如果没变化，明确写“无变化”并解释 |
| `UPD002` | warn | 放弃的想法少于模式下限；条目缺 idea/reason | 记录失败/放弃的桥接（不要编） |
| `UPD003` | warn | new_questions 为空 | 写 1–3 个新问题 |
| `UPD003` | error | next_review_trigger 为空 | 写复核触发条件 |

### 局限、检索与全局

| 规则 | 级别 | 检查 | 修复 |
|---|---|---|---|
| `LIM001` | error | limitations 为空/数量不足/含空项 | 写具体局限 |
| `LIM002` | warn | 局限写成“无” | 写具体局限 |
| `SRC001` | warn | search_log 缺失或数量不足 | 记录 query/tool/date/result |
| `SRC002` | warn | 检索条目缺 query/tool/date 或日期格式错 | 补全 |
| `SRC003` | info | 有证据但没有检索日志 | 补检索日志 |
| `SYS001` | error | 所有桥接都是 speculative；或 standard/deep 没有 plausible/verified 桥接 | 检索源机制，提升至少一条 |
| `SYS002` | warn | 所有桥接评分向量相同 | 独立评分 |
| `SYS003` | warn | 所有桥接都是 P1 | 排序，不是所有都现在做 |
| `SYS004` | warn | 所有评分都是 5 | 用全量程；过度自信会削弱排序 |

## 校验器的边界

- `verified` 桥接证据归属：建议给 `evidence[]` 加 `supports: "source" | "target" | "both" | "context"`。若带标签，`verified` 桥接必须同时有 ≥1 条 `source/both` 与 ≥1 条 `target/both` 的读级已核验证据（`context` 不计入）；未带标签的旧数据只做条数检查并给 `BRG016` warn。目标域只有来源机制证据时，应标 `plausible` 而非 `verified`。
- `BRG017`（warn）：失配点只写“领域不同/背景不同/不完全相同”等空话时提示改写为具体机制或范围条件。
- 在线 DOI/arXiv 核验：离线校验器不发网络请求；需要核真时运行 `python -X utf8 scripts/verify_dois.py <expansion.json>`（走 Crossref/arXiv；429 限流与网络错误返回退出码 2 `inconclusive`，不误判为 DOI 不存在）。
- 只检查结构和格式；离线模式不验证 DOI 是否真实解析（可用 `verify_dois.py` 在线抽检）。
- 不判断桥接的科学正确性、因果识别、统计稳健性。
- 启发式规则（可检验性、条件线索、过度声称）可能误报/漏报；报告中的 `warn`/`info` 需要人工判断。
- 不执行任何网络请求；不修改 `expansion.json`；只写 `--out`/`--md` 指定的文件。
- 不检查 `quote` 是否真的出现在原文中；这需要人工或全文检索。
