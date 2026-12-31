# 探索台账规范（Curiosity Ledger Spec）

## 1. 定位与状态语义

探索台账（Curiosity Ledger）是实现跨会话连续探索与知识去重的**唯一持久化状态源**。台账记录探索轨迹、实读文献与假说演进，以 `status` 字段刻画认知置信状态：

- `read`：已完成阅读的文献记录（`reading` 默认值）；
- `plausible`：源机制已核验、目标域待实证的迁移假说（`bridge` 默认值）；
- `speculative`：尚处线索阶段或源机制未核验的假说；
- `tested`：已在目标域完成最小判别性实验；
- `rejected`：已被实验证伪或因同构重命名而放弃。

仅在 `curiosity_ledger.py add` 返回 `"added": true` 后报告“已写入台账”；只读或禁写环境下，于简报末尾输出标准增量 JSON 并标明“本次未落盘”。

## 2. 路径解析与作用域隔离

路径解析优先级：
1. CLI 参数 `--ledger <path>`；
2. 环境变量 `POLYMATH_LEDGER`；
3. 当前工作目录 `.polymath/curiosity_ledger.json`。

**工程约束**：
- **与安装目录解耦**：台账归属用户工作区，绝不写入 Skill 安装目录；
- **严格作用域隔离**：脚本仅读写指定 JSON 文件，不扫描用户主目录或其他项目的文档库（历史文章库迁移属显式可选操作，由 `learning_ledger.py` 独立处理）；
- **原子持久化**：`save_ledger` 经同目录临时文件 + `os.replace` 原子替换；无跨进程锁，并发会话应各自写入独立文件后再合并。

## 3. 数据结构（Schema v2.0）

顶层结构：`{"schema_version": "2.0", "updated_at": "<ISO-8601 UTC>", "entries": [...]}`。

`entries[]` 核心字段（脚本自动补全 `id` 与 `timestamp`）：

| 字段 | 取值与类型 | 语义说明 |
|---|---|---|
| `kind` | `reading` / `bridge` / `insight` | 文献精读记录 / 远域迁移桥 / 独立认知洞察 |
| `source_domain` | string（必填） | 源域标识，优先使用图集 `id`（如 `mycorrhizal_networks`）以供频次统计 |
| `source_family` | string | 图集 `family` 标识，用于监测领域族多样性 |
| `target_context` | string | 目标命题或应用场景概述 |
| `signatures` | string[] | 关联结构签名标签 |
| `title` | string | 文献标题或迁移桥名称 |
| `doi` | string（自动规范化） | 精确去重主键；同时支持 `arxiv_id` 与 arXiv URL 识别 |
| `url` | string | 文献落地页或全文链接 |
| `access` | `full_text` / `excerpt` / `abstract` / `metadata` / `none` | 实读证据级别（`none` 仅限无直接文献支撑的 `bridge`） |
| `mechanism` | string | 核心机制陈述（同时参与模糊去重） |
| `disanalogy` | string | 反类比边界与失效条件（`bridge` 必填建议） |
| `native_concept` | string | 目标域等价概念及增量（`bridge` 必填建议） |
| `surprise` | int (1–5) | 依 `surprise-engine.md` 锚点自评 |
| `status` | `read` / `plausible` / `speculative` / `tested` / `rejected` | 证据与验证状态 |
| `next_question` | string | 驱动下一阶段探索的可检索具体问题 |

## 4. 去重语义与 `reading` / `bridge` 分工

`append_entry` 执行两级查重：
- **全局跨 kind 精确去重**：规范化后的 `doi` 或 `arxiv_id` 命中已有条目时拒绝写入（返回 `added: false, duplicate_exact: true`，除非显式 `--allow-repeat`）；
- **字符 bigram Jaccard 模糊查重**：`title` 或 `mechanism` 相似度 ≥ `0.55` 时于 `duplicates` 返回预警，提示审视是否机制雷同。

**写入约定**：
- `reading` 独占文献 DOI/arXiv 主键；
- `bridge` 的 `doi` 留空，以 `title`、`mechanism` 记录迁移逻辑，可于 `target_context` 注明关联的 `reading` id，从而支持单篇文献衍生多座独立迁移桥而不触发 DOI 冲突；
- 写入 `bridge` 前后可执行 `curiosity_ledger.py check --kind bridge --mechanism "..."` 排查语义重复。

## 5. 认知前沿推进机制（Epistemic Frontier Loop）

持续学习表现为“旧问收敛 × 新问衍生”的迭代状态机：

1. **起始态检视**：运行 `stats` 审视 `open_questions`、`domain_counts` 与 `reading_by_access`（监测是否长期滞留摘要级阅读）。
2. **前沿推荐（`frontier`）**：
   - `underexplored_domains`：优先推荐未曾收录且与目标签名有交集的源域，次以无交集远域补足，自动剔除频次 ≥ 3 的过载域；
   - `open_questions`：汇集最近 5 条去重后的未竟问题；用户未指定新命题时优先承接其一续探；
   - `repeat_candidates`：列出 `(source_domain, 规范化机制)` 出现 ≥ 2 次的组合，作为本轮显式避让清单。
3. **收尾设问**：每轮至少沉淀 1 条可检索或可实验检验的 `next_question`（如“菌丝行波密度平台在三维异质土壤中是否保持稳定？检索土壤原位 microCT 实验”）。
4. **实证状态闭环**：获得目标域实验反馈后，追加 `insight` 或带 `status: tested` / `rejected` 的复测记录，使台账演进为可修正的研究日志。

## 6. 统计口径约定

`stats` 输出中，`by_access` 汇总所有非空 `access` 条目（含 `bridge`）；汇报实际精读文献篇数时一律采用 **`reading_by_access`**（仅统计 `kind == "reading"`）。
