# 运行复盘与契约回归门禁（原“自进化协议”，1.2 更名为务实口径）

本文件说明 `scripts/evolve_skill.py` **能做什么、不能做什么**。

## 1. 定位：它是“复盘记录员 + 契约门禁”，不是自动进化引擎

- **它不会自动改写 `SKILL.md` 或提示词**，也不会把一条新规则写进技能里。
- `propose` 产出的是**基于历史会话字段的统计摘要与人工修改建议清单**（高频 `agent_gaps`、低分维度、被放弃的想法），真正改规则必须由人或 Agent 判断后再改脚本/测试/文档。
- `verify-gate` 比较的是 `eval_benchmark.py` 的**契约与量规符合度分数**（字段完整度、证据结构、分项不退步）。**契约分不退步 ≠ 想法更聪明**：更保守、更规整的平庸输出也可能通过门禁。

因此：**严禁**把 `verify-gate` 通过宣称为“Skill 自进化带来了端到端能力提升”。端到端提升只能按 `references/evaluation-protocol.md` 做 With-Skill vs. Without-Skill 去标签盲评来证明。

## 2. 正确用法（四步）

1. **ingest**：会话结束后把结果（含指纹幂等去重）写入 `evolution_memory.json`，积累真实的失败模式与盲区统计。
2. **propose**：把多轮 `agent_gaps` / `failure_modes` 汇总成待办建议（例如“这类主题经常缺目标域证据，考虑在检索步骤加一条目标域关键词检查”）。
3. **人审后先改机制**：优先把建议写成 `validate_*.py` 规则、单测夹具或检索步骤里的一个检查项；只有自动化抓不住、且经验证明值得的判断才写进 `SKILL.md` 散文。
4. **verify-gate 仅作底线回归**：确认修改后结构契约与既有维度不退步（`--max-dim-drop 0.0`），再单独跑盲评确认想法质量有没有提升。

## 3. 命令

```bash
python -X utf8 scripts/evolve_skill.py ingest --memory session/evolution_memory.json --session session/learning_session.json --article session/article.md
python -X utf8 scripts/evolve_skill.py propose --memory session/evolution_memory.json --out session/evolution_proposals.json --md session/evolution_proposals.md
python -X utf8 scripts/evolve_skill.py verify-gate --baseline old.json --candidate new.json --baseline-article old_art.md --article new_art.md --max-dim-drop 0.0
```

退出码：0 通过 / 1 门禁不通过 / 2 输入损坏或跨轨道比较。
