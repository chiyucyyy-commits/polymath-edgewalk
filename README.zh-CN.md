# polymath-edgewalk（通识探微 · 跨域格致）

> **每一次对话皆有新知与真得——在异域机制中觅得非显然之关联，持续开拓未知疆界，精读前沿文献，以他山之石攻此域之困，学无止境。**

[English](README.md) | 简体中文

`polymath-edgewalk` 是一款面向智能体环境（兼容 Agent Skills 规范，如 Bohrium、Kimi Code、Claude Code）的跨学科知识迁移与前沿文献精读技能。本项目独立维护，仓库根目录即标准 Skill 包根目录，纯 Python 3.10+ 标准库实现，零第三方运行时依赖。

## 2.0 架构核心

2.0 版本以**高密度知识增益（Epistemic Gain）**为第一性目标，围绕跨学科机制迁移、近期文献实证精读与持久前沿探索重构：

- **三轨格致模式**：`solve` 异域求解、`roam` 拓疆精读、`weave` 异脉织联；零阻断单轮交付完整新知，ZPD 教学支架仅按需叠加。
- **远域关联引擎（Surprise Engine）**：内置 33 项关系不变量签名与 90 域（29 学科族）图集；实施高频先验抑制（默认排除演化、蚁群、市场、免疫、生态位等泛化隐喻）、计算机近域降权与台账频次衰减，以“结构签名检索 × 无约束远域采样”双轨生成非显然候选域。
- **前沿文献实证精读**：集成 OpenAlex / Europe PMC / Crossref / arXiv 四源检索与开放全文提取，自动过滤台账已读文献；锚定近 24 个月前沿成果，严格区分 `full_text` / `excerpt` / `abstract` / `metadata` 证据溯源级别。
- **认知前沿状态机（Curiosity Ledger）**：持久化记录实读文献、远域迁移桥、源域分布、意外度评分、反类比边界、验证状态与 `next_question`，实现跨会话去重与问题延续。
- **轻量交付与结构校验**：默认输出紧凑 Markdown《跨域格致简报》，配 `validate_exploration.py` 核验结构完备性与读级一致性，同时保留 1.x JSON 契约供归档与回归评测。

## 目录结构

```text
SKILL.md                        # 技能主规范（Agent 加载入口）
references/                     # 方法论协议与 CLI 手册（按需加载）
  surprise-engine.md            # 结构映射、高频先验抑制与意外度锚点
  deep-reading-protocol.md      # 时效窗口、三阶批判性精读与降级树
  curiosity-ledger-spec.md      # 探索台账 Schema、去重语义与前沿推进
  cli-cookbook.md               # 全量脚本参数与工程化命令参考
assets/
  domain_atlas.json             # 90 域 / 29 族 / 33 结构签名图集
  exploration_brief.template.md # 2.0《跨域格致简报》模板
scripts/                        # 纯标准库 Python 工具集
tests/                          # 离线单元测试（unittest）
test-prompts.json               # 触发与边界评估样本
docs/                           # 项目路线图
```

## 安装与接入

本项目遵循开放 [Agent Skills](https://agentskills.io) `SKILL.md` 规范，可直接放入主流智能体技能目录（Claude Code、Codex、GitHub Copilot、Cursor、Kimi Code、Bohrium）：

```bash
# 方式一：直接克隆至技能目录
git clone https://github.com/chiyucyyy-commits/polymath-edgewalk.git ~/.agents/skills/polymath-edgewalk
# 或项目级目录：.claude/skills/polymath-edgewalk / .github/skills/polymath-edgewalk

# 方式二：使用内置白名单同步脚本分发至多个目标目录
python -B -X utf8 scripts/sync_copies.py --source . --target "<目标技能目录>"
```

## 快速自检

```bash
python -B -X utf8 scripts/init_session.py --doctor
python -B -X utf8 -m unittest discover -s tests
python -B -X utf8 scripts/validate_exploration.py --self-test
```

## 核心工具概览

| 脚本 | 职责 |
|---|---|
| `curiosity_ledger.py` | 探索台账管理（`init` / `add` / `check` / `frontier` / `stats`）：DOI/arXiv 精确去重、bigram 模糊查重、原子写入 |
| `domain_compass.py` | 远域罗盘（`list-signatures` / `list-domains` / `sample`）：结构签名与无约束双轨可复现采样 |
| `paper_harvest.py` | 四源前沿文献采集与开放全文/摘要提取，支持 `--exclude-seen` 及离线 `--input-json` / `--input-xml` |
| `validate_exploration.py` | 2.0 Markdown 简报结构完备性与证据分级一致性校验 |
| `validate_expansion.py` / `validate_learning.py` | 1.x JSON 契约校验器（归档与回归评测） |
| `eval_benchmark.py` / `evolve_skill.py` | 契约量规评测与非回归门禁 |
| `verify_dois.py` | 在线 DOI / arXiv 标识符存在性核验 |
| `build_release.py` / `sync_copies.py` | 白名单发布打包与带 manifest 的多端安全同步 |

## 打包与同步

```bash
python -B -X utf8 scripts/build_release.py --out dist/polymath-edgewalk.zip
python -B -X utf8 scripts/sync_copies.py --source . --target "<目标技能目录>"
```

## 安全、隐私与方法学边界

- **零第三方依赖**：全部脚本基于 Python 3.10+ 标准库实现，无外部供应链风险。
- **严格作用域隔离**：运行时台账（`.polymath/curiosity_ledger.json`）与下载文献一律写入用户工作目录（绝不写入 Skill 安装目录），不扫描外部用户目录、`.env` 或凭据存储。
- **方法学边界**：结构校验器核验格式完备性与证据分级一致性，类比的科学有效性须经目标域最小判别性实验证伪检验；跨会话连续性由探索台账文件承载；开放检索受数据源限流与出版商访问权限约束，遇限流或付费墙时依降级树如实标注读级。
