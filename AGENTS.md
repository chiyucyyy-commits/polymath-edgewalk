# AGENTS.md — polymath-edgewalk

定位：跨学科知识迁移与前沿文献精读技能，核心准则为“每一次对话皆有新知与真得——在异域机制中觅得非显然之关联，持续开拓未知疆界，精读前沿文献，以他山之石攻此域之困，学无止境”。

本仓库根目录即 `polymath-edgewalk` 2.0 起的唯一规范源（canonical source）。

## 常用命令
- 离线体检：`python -B -X utf8 scripts/init_session.py --doctor`
- 全量单测：`python -B -X utf8 -m unittest discover -s tests`
- 校验器自测：`validate_exploration.py --self-test`、`validate_expansion.py --self-test`、`validate_learning.py --self-test`、`eval_benchmark.py --self-test`
- 白名单打包：`python -B -X utf8 scripts/build_release.py --out dist/polymath-edgewalk.zip`
- 受管同步：`python -B -X utf8 scripts/sync_copies.py --source . --target <目标技能目录>`（维护 `.sync-manifest.json` 并执行目标目录 `doctor` 复验）

## 工程约束
- **零依赖可移植**：Python 3.10+ 纯标准库，兼容 Windows / Linux / macOS；单元测试零联网（走 fixture 或 `--input-json` / `--input-xml`）。
- **变更验证**：调整 `SKILL.md` 触发条件或核心行为时，配合场景对照与全量单测验证；契约校验分不替代端到端盲评。
- **证据溯源与作用域隔离**：严格对齐 `full_text / excerpt / abstract / metadata` 读级与论断边界；运行时台账与下载文献写入用户工作目录，绝不写入 Skill 安装目录，亦不扫描外部无关目录。
- **便携与隐私纪律**：严禁提交本机绝对路径、凭据、API 密钥、个人备份（`backups/`）或运行时产物（`.polymath/`、`dist/`）。
