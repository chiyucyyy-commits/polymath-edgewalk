# 玻尔科学空间知识/文献库融合（Bohrium Integration）

本文件规定 ZPD-6 学习轨如何优先使用玻尔科学空间（Bohrium / SciX）的知识与文献能力，并在不可用时如何降级、如何如实记录。

## 1. 先探测能力

运行：

```bash
python -X utf8 scripts/knowledge_probe.py --out bohr_probe.json
```

它会只读检查：

- `bohr` CLI 是否存在、是否登录（`bohr auth status`）；
- `bohr paper search` / `bohr kb list` / `bohr kb search` / `bohr wiki search` / `bohr lkm search` / `bohr pdf parse` 是否可用（`--help` 返回 0）；
- 当前账号有哪些知识库（`bohr kb list -o json`）；
- 推荐路径与降级工具。

`--require-bohr` 可在“必须用玻尔”的场合把“不可用/未登录”变成退出码 1。

## 2. 工具分工

| 需求 | 首选（玻尔） | 说明 |
|---|---|---|
| 用户自己的文献/笔记库 | `bohr kb list` → `bohr kb search <kb_id> "<query>"` | 需要先有知识库；没有就跳过，不要假装用了 |
| 学术论文检索 | `bohr paper search "<question>" --word "<kw>" --word "<kw>" --size 10 -o json` | 用完整自然语言问题 + 关键词；普通档优先，增强档更贵 |
| 科学概念/术语入门 | `bohr wiki search "<term>" --lang zh-CN -o json` | SciencePedia 是入门/教学辅助，不替代一手论文 |
| 论断/推理链/证据图谱 | `bohr lkm search "<query>" --scopes conclusion,abstract --top-k 10 -o json` | 适合找“谁在什么条件下得出什么结论”；score 不是置信度 |
| PDF 结构化解析 | `bohr pdf parse <file> ...` / `bohr lkm extract` | 需要读全文/表格/公式时使用；具体参数见 `--help` |
| 本地/离线 | `pdftotext`、本地 Markdown/JSON | 不上传敏感数据 |

## 3. 计费与确认

- 玻尔的 `paper search`、`wiki search`、`lkm search` 等是计费/配额操作；CLI 在非交互环境会要求 `--yes` 确认。**先查价**：

```bash
bohr billing pricing --resource paper
bohr billing pricing --resource wiki
bohr billing pricing --resource lkm
bohr billing balance
```

- 优先用普通档（`bohr paper search` 默认 `--type 0`），不要一上来用增强档；不要循环刷同一查询。
- 有免费配额时（例如 wiki/lkm 的月度配额）优先用配额；记录实际使用的工具。
- 如果 `bohr` 未登录、余额/光子不足或命令不可用，**停止依赖玻尔的步骤**，改用 fallback，并在 `bohrium.reason` 与 `limitations` 如实写明。

## 4. 知识库（KB）的用法

- 用户已有 KB：在 `learning_session.json` 的 `bohrium.knowledge_bases` 里记录 KB id/name；检索时用 `bohr kb search <kb_id> "<query>" -o json`。
- 用户没有 KB：`bohr kb list` 为空是正常情况；不要为了“用上 KB”而擅自创建/上传。可以建议用户把常用论文/笔记建成 KB；得到明确授权后再 `bohr kb create` / `bohr kb upload`。
- KB 返回的片段要回到原文/来源核对；不要把检索片段直接当“已读全文”。
- 不把个人简历、账号、未公开论文/日志上传到公共 KB；上传前脱敏并确认授权。

## 5. 从检索结果到 `sources[]`

`bohr paper search -o json` 的条目通常含 `title`、`authors`、`doi`、`paperUrl`、`publicationEnName`、`coverDateStart`、`enAbstract`/`zhAbstract` 等字段。映射规则：

| 字段 | 写入 |
|---|---|
| 标题 | `citation` / `claim` 的上下文 |
| 作者 + 年份 + 期刊 | `citation` |
| `doi` / `paperUrl` | `identifier` / `url`（优先 `https://doi.org/<doi>`） |
| 摘要/摘录 | `quote`（只摘支持 claim 的最短句） |
| 检索到的层级 | `access: "abstract"` 或 `"excerpt"`（不要写 `full_text`，除非真的读了全文） |
| 检索日期 | `retrieved_at` |
| 是否核对 | `verified: true` 仅当 DOI/URL 可解析且摘要/摘录确实支持 claim |

`bohr wiki search` 的条目是百科/教学条目：可作 `source_type: "web"`、`access: "excerpt"` 的辅助来源；关键理论/数字要回到一手论文或权威综述。

`bohr lkm search` 的 claim/reasoning 结果是图谱抽取：可作为线索，但要尽量回到原论文核对；在 `locator` 写明“LKM claim <id> / 原论文 p.X”。

## 6. Fallback

当玻尔不可用/未登录/没有 KB 时：

1. `paper_search`（标题/关键词/摘要/DOI）；
2. `web_search`（综述、标准、作者主页、出版商页面）；
3. `web_fetch`（Crossref/OpenAlex/arXiv API 或页面正文）；
4. 本地 PDF/项目文档（`pdftotext`、`read`）。

在 `bohrium` 块写：

```json
{
  "used": false,
  "knowledge_bases": [],
  "tools": ["paper_search", "web_search"],
  "reason": "bohr CLI 未登录 / 无知识库 / 本次只需本地项目文档"
}
```

不要写 `used: true` 但实际上没调用玻尔工具；校验器会检查 `tools` 与 `search_log` 里是否出现 `bohr`。

## 7. 本项目的实际探测结果（2026-12-24 示例）

- `bohr` CLI v3.3.0 已登录（`managed_access_key`），探测时余额 2,345，检索后 2,280。
- `bohr kb list` 返回 0 个知识库；因此示例用 `bohr wiki search` + `bohr paper search` + `bohr lkm search`，再用 `paper_search`/Crossref 核对经典文献元数据。
- `bohr wiki search "item response theory" --lang zh-CN` 返回「项目反应理论」「项目差异功能 (DIF)」等条目；`bohr wiki article item_response_theory` 报 `Article not found`，所以没有把它当作已读全文，只作为检索线索。
- 这些探测结果写入 `bohrium` 块与 `limitations`，不声称“用了知识库”。

> 注意：上面的余额/返回结果是本次运行的快照；换环境/换账号后要重新探测，不要写死在 Skill 里。
