# Agent Instructions

本仓库是内部私有 Codex Plugin：`mentor-selection-agent`。后续 Agent 修改时必须保持 plugin 可安装、流程可验证、输出可追溯。

## 核心目标

择导效果最好。以下四项是并列硬门禁：

- 学生需求匹配；
- 背景/院系不跑偏；
- 知识库与官网数据准确；
- 最终表格格式正确。

任一不满足时，不得声称最终交付完成。

## 必须保持的结构

- `.agents/plugins/marketplace.json`：Codex marketplace 入口。
- `plugins/mentor-selection-agent/.codex-plugin/plugin.json`：plugin manifest。
- `plugins/mentor-selection-agent/skills/`：每个 Agent 一个 Skill。
- `plugins/mentor-selection-agent/schemas/`：阶段输出和 case manifest 契约。
- `plugins/mentor-selection-agent/scripts/mentor_selection_cli.py`：状态机、校验、表头归一和辅助产物生成。
- `plugins/mentor-selection-agent/knowledge/`：内部总表、历史结果和规范库。

## Skill 边界

- `mentor-selection-agent` 只做总控编排。
- `mentor-requirement-analysis` 负责需求分析、在对话窗口输出需求确认表，并记录真实阻塞项；默认不生成需求确认文件。
- `mentor-source-evidence` 负责官网证据抽取和字段模式判定。
- `mentor-candidate-selection` 负责候选导师/项目选择。
- `mentor-selection-review` 负责硬门禁 Review。
- `mentor-human-review-pack` 负责逐导师人审包。
- 人审包默认只生成可交互的 `human-review.html`；不要生成 Markdown 人审包，除非用户明确要求。
- `mentor-workbook-generation` 负责把 confirmed JSON 交给最终表格流程。
- `mentor-knowledge-update` 只生成知识库修正建议。
- `mentor-selection-workbook-cn` 是最终 Excel 格式权威，必须复用，不要重写其 13 列 workbook 规则。

## 官方来源规则

字段必须使用 `content_mode`：

- `verbatim`：复制官网原文，不总结、不改写。用于 RP/PR/SOP 字数要求、申请材料、Degree Requirements、deadline 官方说明、奖学金资格说明。
- `normalized_from_source`：从官网原文抽取后按固定格式整理。用于 IELTS/TOEFL、学费、QS 排名、奖学金名称/截止日期。
- `reasoned_by_ai`：AI 判断，但必须引用学生需求和证据。用于推荐理由、风险和 Review 结论。

不得把官网要求总结成 AI 自己的话写入表格。

## 工作流门禁

- 需求分析必须先完成并在对话窗口输出需求表单；默认不阻塞流程。若 40 秒内用户没有修正，自动进入导师选择；只有真实硬阻塞才暂停。
- 交叉学科必须先锚定学生真实学科/院系背景。
- 多项强证据才可自动转向另一主学院；证据少时必须标红并人工确认。
- 导师选择先多召回候选，再由 Review 收敛。
- Review 不通过最多返工 2 轮。
- 候选不足时阻塞，不凑数。
- 人审逐导师进行；未通过人审不能生成最终 Excel。
- confirmed JSON 是最终 Excel 唯一事实源。
- 人为指出错误后，只生成知识库更新建议；人工确认后才写入知识库。

## 验证要求

修改后至少运行：

```powershell
python -m unittest discover -s "plugins\mentor-selection-agent\tests" -v
python "plugins\mentor-selection-agent\scripts\mentor_selection_cli.py" scan-headers "plugins\mentor-selection-agent\knowledge\historical-results\2026.1"
```

预期：

- 单元测试全部通过；
- 历史表头扫描 `unique_normalized_variants` 为 `1`。

如果无法运行验证，必须说明原因，不能声称完成。

## Local Search Tooling

- In this Windows workspace, `rg.exe` may repeatedly fail with `Access is denied`.
- Treat that as a known local tool limitation, not as a task blocker.
- When it happens, switch directly to PowerShell-native search:
  - known text: `Select-String -Path ... -Pattern ...`
  - file listing: `Get-ChildItem -Recurse -Filter ...`
  - targeted reads: `Get-Content`, preferably with `Select-Object -Skip/-First`
- Do not repeatedly announce the `rg.exe` failure in user-facing progress updates unless search is actually blocked. Just use the fallback quietly.
- If a future session proves `rg.exe` is working again, it may be used normally.

## 需求分析测试经验

- 触发信号：用户要求“测试一段学生需求”或检查结构化需求分析输出。
- 正确交付：必须直接返回该学生的完整 `模块 / 字段 / 信息` 结构化需求表；不要只返回纯文字摘要。摘要只能作为表格后的补充。
- 时间瓶颈：Windows PowerShell 管道会把中文 here-string 传给 Python 时变成 `??`，`parse-daily-batch --json` 也可能因控制台 GBK 无法打印 `❌` 等字符而失败，生成的 JSON 还可能带 BOM。
- 正确做法：把测试文本先写入 UTF-8 临时文件，设置 `PYTHONUTF8=1` 和 `PYTHONIOENCODING=utf-8`，用 `parse-daily-batch --input <file> --output <json>` 解析，再用 `utf-8-sig` 读取 JSON。
- 验证方式：先跑定向解析/字段断言，确认结构化表字段没有串行吞下一项；最后才跑完整单测和表头扫描。
- 适用范围：需求分析、批量学生文本解析、含中文/emoji 的 `.txt` 或 `.docx` 输入测试。
