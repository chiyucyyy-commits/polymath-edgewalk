# 外部基准测试与跨领域认知增效评估（External Benchmarks & Literature Grounding）

本文件将 `polymath-edgewalk`（博学者的边界漫步）的双轨道设计（研究轨 `EDGE-5` 与学习轨 `ZPD-6`）映射到经典认知科学理论与 2024–2026 年的外部学术基准及实证研究，并明确区分：**哪些契约符合度可以通过本地确定性脚本衡量，哪些端到端效果必须通过受控盲评与延迟测验验证**。

## 1. 外部基准与实证文献映射

### 1.1 跨学科 / 跨领域关联与科学发现基准

| 基准 / 论文 | 核心评测维度 | 关键发现 | 本 Skill 对应的设计 |
|---|---|---|---|
| **ResearchBench** (*Inspiration-Based Task Decomposition*, 12 学科) | 灵感检索（inspiration retrieval）→ 假设组合（hypothesis composition）→ 假设排序（hypothesis ranking） | 跨领域灵感若缺乏结构化组合与排序门禁，模型容易输出表面拼贴 | `EDGE-5` 的 8 类边界扫描 + 8 类桥接操作符 + 5 维加权评分与 P1/P2/P3 排序 |
| **DiscoveryBench** (`allenai/discoverybench`) | 数据驱动科学假设发现、变量关系与可检验性 | 模型能生成流畅假设，但在精确变量映射与可证伪条件上失分明显 | 桥接卡强制 `mapping[]`（源→目标→机制关系）、`testable_prediction` 与 `kill_criterion` |
| **LiveIdeaBench** (`x66ccff/liveideabench`, *Nature Communications*) | 极少上下文下的科学发散创造力：原创性、可行性、流畅性、灵活性、清晰度 | 高原创性常伴随低可行性，需要显式权衡 | `rubric.md` 同时约束 `novelty`（0.15）与 `feasibility`（0.15）+ `evidence`（0.25） |
| **SciMON** (Wang et al., ACL 2024) & **ResearchAgent** (2024) | 相对已有文献的迭代新颖性优化 + 多智能体同行评审压测 | 仅靠单轮生成容易重复旧观点，需检索去重 + 批判压测 | `learning_ledger.py` 去重（含 CJK bigram 模糊匹配）+ `EDGE-5` 压力测试（竞争解释/红队问题） |
| **HeurekaBench** (`sc-HeurekaBench`, ICLR) | 面向真实科研工作流的 AI 合作科学家多步探索与验证 | 在智能体循环中加入专门的审查/批评模块（critic loop）可显著减少不成立或格式失范的结论（开源模型最高改善约 22%） | 双轨确定性校验器 + `STR` 反例/竞争解释压测与 `keep/revise/drop` 裁决 |
| **Gentner (1983) Structure-Mapping Theory** (*Cognitive Science*, 7(2), 155–170) | 深层关系结构映射 vs. 表面属性相似；负迁移与失配边界识别 | 缺乏显式结构对齐时，类比容易退化为表面隐喻并忽略断裂点 | 强制关系型 `mapping[]`、`disanalogies`、`where_it_breaks` 与 `negative_transfer` 检查 |

### 1.2 认知提升 vs. 认知卸载（Anti-Deskilling & ZPD）

“读完觉得很有启发”不等于“真正提升了认知”。2025–2026 年的实证研究分别从教学对齐、长期留存、卸载类型与元认知干预四个角度揭示了 LLM 辅助学习的风险与护栏：

- **TutorBench**（Srinivasa et al., Scale AI, 2025, arXiv:2510.02663；1,490 条人工策展样本）与 **Google LearnLM**：指出通用前沿模型普遍存在 **“过度帮忙陷阱（Over-Helpfulness Trap）”**——直接给出完整答案，跳过维果茨基最近发展区（ZPD）所需的引导支架。
- **Barcaui, A. (2025)**（*ChatGPT as a cognitive crutch: Evidence from a randomized controlled trial on knowledge retention*, *Social Sciences & Humanities Open*；$n=85$ 完成全程的随机对照实验）：在学习结束 **45 天**后的无预警延迟留存测验中，无限制使用 ChatGPT 组的平均正确率显著低于传统学习组（**57.5% vs. 68.5%**，$p = .002$，Cohen's $d = 0.68$），表明缺乏支架约束的 AI 依赖会削弱深层编码与长期留存。
- **Zhu, Q., Li, X., Dong, Y., Chang, P., & Fan, M. (2026)**（*Not all cognitive offloading is equal: distinguishing dependent and autonomous offloading to generative AI*, *Frontiers in Psychology*）：三波次追踪研究区分了**依赖型认知卸载（dependent offloading）**（把核心推理与判断权让渡给 AI，引发认知主导权转移并削弱内在动机与深度加工）与**自主型认知卸载（autonomous offloading）**（把 AI 当作脚手架，人类保留认知主导权与批判性核验），并警示两种模式短期效率相近，容易掩盖长期能力退化。
- **Maier, S., Schwabe, K., Schneider, M., & Feuerriegel, S. (2026)**（*Designing Against Deskilling: Metacognitive Feedback Reduces Cognitive Offloading to LLM Assistants*, arXiv:2609.20143，$N=704$ 预注册实验）：实证证明在界面与交互中提供**元认知反馈**可将完整答案卸载率显著降低（OR = 0.47），并提升后续无 AI 辅助测验表现（OR = 1.51）。

**对本 Skill 的意义**：`ZPD-6` 轨道的“先真实案例与直觉反问 → 三层难度定标（独立/跳一跳/暂不碰）→ 类比断裂点 → 三问附答检索练习 → `agent_gaps` 元认知暴露 → `learning_ledger.py review` 自适应间隔复习”，对应上述文献倡导的**自主型脚手架与反去技能化（anti-deskilling）设计**。

### 1.3 智能体 / Harness / 项目实效基准

- **SkillsBench**（`benchflow-ai/skillsbench`, 2025–2026）：通过配对 **With-Skill vs. Without-Skill** 沙箱评测发现：
  - 经过人工策展、聚焦清晰流程的结构化 Skill 平均带来 **+16.2 至 +16.6 个百分点**的任务通过率提升（强流程约束领域如医疗 +51.9 pp、制造 +41.9 pp）；
  - 模型临时**自生成 Skill 几乎无平均增益**（甚至略有负效应）；
  - 简洁聚焦的流程与可执行校验优于冗长百科式文档。

## 2. 四维契约与量规符合度评测（`scripts/eval_benchmark.py`）

本仓库提供确定性评测脚本 `scripts/eval_benchmark.py`，对结构化产物从 4 个文献对齐维度（每维 0–100 分）计算**契约与量规符合度（`contract_and_rubric_conformance`）**，并支持**同轨道对称对比**（`--compare`）：

1. **`cross_domain_association`（跨领域结构关联）**：边界类型多样性、源领域/操作符多样性、非空洞关系映射深度、失配/断裂点覆盖率、可证伪放弃条件。
2. **`knowledge_expansion_grounding`（知识拓展与证据扎实度）**：去重新颖性（`unknown_unknowns` / `new_terms`）、读级已核验来源比例（拒绝仅 `metadata` 充数）、检索日志可追溯性、零占位符/零未否定夸大宣传。
3. **`cognitive_augmentation_anti_offloading`（反认知卸载与 ZPD 支架完整度）**：主动思考与反问密度、三层难度定标、元认知透明度（`agent_gaps` / `before→after` 认知更新 / `discarded`）、自适应复习调度就绪度。
4. **`four_stakeholder_utility`（四方契约效用矩阵）**：分别检查对 **Project（项目决策与最小验证）**、**Agent（检索留痕与盲区暴露）**、**Harness（确定性 JSON 契约与零校验错误）**、**User（失配边界、三层定标与检索练习）** 的结构化交付完整度。

```bash
# 单次研究轨评估
python -X utf8 scripts/eval_benchmark.py assets/examples/job-matching/expansion.json

# 单次学习轨评估
python -X utf8 scripts/eval_benchmark.py assets/examples/irt-adaptive-testing/learning_session.json \
  --article assets/examples/irt-adaptive-testing/article.md

# 同轨道版本回归对比（研究轨）
python -X utf8 scripts/eval_benchmark.py --compare baseline_expansion.json candidate_expansion.json

# 同轨道对称版本回归对比（学习轨：基线与候选均传入各自文章）
python -X utf8 scripts/eval_benchmark.py --compare base_learning.json cand_learning.json \
  --baseline-article base_article.md --article cand_article.md

# 内置区分度自测（验证真实示例显著高于反面夹具）
python -X utf8 scripts/eval_benchmark.py --self-test
```

## 3. 确定性评分的严格边界（严禁将契约分冒充端到端效果提升）

`eval_benchmark.py` 能客观筛除“表面隐喻、无来源编造、缺少断裂点与落地动作”，并防止 Skill 迭代时发生结构退化，但**必须遵守以下方法论红线**：

1. **禁止循环论证（Circular A/B Claim）**：不使用本 Skill 的基线模型输出的是自由文本，不会天然生成本 Skill 私有的 JSON 字段；若直接把无 Skill 输出喂给 `eval_benchmark.py`，低分或 0 分反映的是**格式缺失**，**绝不能**将此类分差宣称为“Skill 端到端效果提升 +X 分”。
2. **端到端 With-Skill vs. Without-Skill 实效验证**：必须按 [`references/evaluation-protocol.md`](evaluation-protocol.md) 在同一问题、同一模型、同一检索工具下，对去标签的两份可读报告/文章做**独立盲评**与客观要素计数。
3. **科学正确性与长期留存**：机制是否成立仍需领域专家与文献全文核查；人类长期留存与反去技能化效果需按 Barcaui (2025) / Maier et al. (2026) 口径，在 7 天与 30–45 天后做**无 AI 辅助的延迟迁移测验**。
