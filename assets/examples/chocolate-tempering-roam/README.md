# 真实运行示例：roam 模式研读 2025 巧克力调温论文

这是 2026-12-31 一次独立 Agent 会话的真实交付（非人工润色虚构）：模型在 `polymath-edgewalk` 2.0 引导下，用 `domain_compass.py` 远域抽样选中可可/巧克力调温领域，经 Europe PMC XML 500 后改用 PMC HTML 全文抓取阅读了 Stobbs et al. (2025) *Crystal Growth & Design* 论文（DOI `10.1021/acs.cgd.5c00575`），并发现标题“无剪切”与方法中石磨/翻拌步骤的出入及 `0.1% w/w (25 mg)` 与 250 g 份额的 10 倍换算矛盾。

- `brief.md`：交付给用户的简报原文（仅把沙箱绝对路径替换为相对占位路径），`validate_exploration.py --mode roam` 0 error / 0 warn。
- `ledger.example.json`：该次会话写入的好奇心台账（1 条 `full_text` reading + 1 条 `bridge`，`doi` 只在 reading 上）。
