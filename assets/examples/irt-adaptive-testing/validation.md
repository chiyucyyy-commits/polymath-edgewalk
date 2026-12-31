# ZPD 学习会话自检报告

- 输入：`assets\examples\irt-adaptive-testing\learning_session.json`
- 模式：`standard`
- 结果：**PASS** — error 0 / warn 0 / info 3

## 统计

| 项目 | 数量 |
|---|---:|
| 来源 | 9 |
| 概念链 | 4 |
| 文章小节 | 7 |
| 已回答问题 | 3 |
| 正文汉字数 | 2454 |
| 参考文献链接数 | 9 |
| 未在正文出现的来源链接 | 0 |

## 发现

### 提示（3）

| 规则 | 位置 | 问题 | 建议 |
|---|---|---|---|
| `EVD008` | `$.sources[2].source_type` | preprint source; mark it as a preprint in the article. | Do not present it as peer-reviewed. |
| `EVD008` | `$.sources[6].source_type` | preprint source; mark it as a preprint in the article. | Do not present it as peer-reviewed. |
| `EVD008` | `$.sources[7].source_type` | preprint source; mark it as a preprint in the article. | Do not present it as peer-reviewed. |

## 说明

本报告只检查结构、来源链接、ZPD 步骤与文章格式；它不判断文章是否讲得对、是否真的适合这位学习者。科学正确性与教学适配仍需按 `references/rubric.md` 与 `references/evaluation-protocol.md` 做人工/独立评审。
