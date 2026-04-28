# Codex 可安装择导 Plugin 完整计划

## Summary

第一版做成 **内部私有 Codex Plugin 包**。别人 clone 仓库后，在 Codex 中安装 plugin，即可使用完整择导工作流。Plugin 内含 Skill、Python CLI、schemas、总表、历史学生表、规范库、模板和最终 Excel 生成能力。

已抽样现有学生表：`2026.1` 中识别到 129 个含表头文件，前 13 列表头有 63 种变体，但主流仍是现有 13 列模板。因此第一版必须做“表头归一 + 字段规则 + 证据绑定”，不能只靠 prompt。

核心目标：择导效果最好。四个硬门禁并列：**需求匹配、背景/院系不跑偏、知识库与数据准确、表格格式正确**。

## 2026-04-25 Architecture Correction

`mentor-selection-workbook-cn` 是择导核心执行 Skill，不只是最后一步表格整理 Skill。这个 Skill 已经长期投入使用，并包含官方搜索、导师筛选、13 列单元格约束、来源链接、奖学金硬筛、模板比对和 Excel 生成规则。

因此第一版插件采用“核心 Skill + 治理层”的结构：

- `mentor-selection-workbook-cn` 负责实际择导执行、官网搜索、候选筛选、单元格草稿和最终 Excel。
- `mentor-selection-agent` 只负责状态机、门禁、返工次数和产物路径。
- `mentor-requirement-analysis` 在核心 Skill 执行前锁定学生需求、主学科锚点和交叉边界。
- `mentor-source-evidence` 是证据契约层，用于校验核心 Skill 输出的字段模式，不替代核心 Skill。
- `mentor-selection-review` 审核核心 Skill 的候选和单元格输出是否满足学生需求、知识库规则和表格规则。
- `mentor-human-review-pack` 渲染核心 Skill 产出的同一份 `workbook_rows`，人审看到什么，最终 Excel 就用什么。
- `mentor-workbook-generation` 只把人审确认后的 `workbook_rows` 交回 `mentor-selection-workbook-cn` 生成最终 Excel。

## Agent And Skill Design

每个 Agent 都对应一个独立 Skill，但 `mentor-selection-workbook-cn` 是核心执行 Skill。总控和其它 Agent 不承担替代性的择导研究判断，而是围绕核心 Skill 做需求确认、证据约束、Review、人审和自更新。

| Agent | Skill | 职责 |
|---|---|---|
| 核心择导执行 | `mentor-selection-workbook-cn` | 官方搜索、导师筛选、13 列单元格约束、最终 Excel 生成 |
| 总控 Agent | `mentor-selection-agent` | 管理状态机、阶段门禁、返工、产物路径，不替代核心择导 Skill |
| 需求分析 Agent | `mentor-requirement-analysis` | 输出需求分析表，确认主学科、交叉边界、风险 |
| 官网证据抽取 Agent | `mentor-source-evidence` | 校验核心 Skill 输出的官网原文、字段模式和证据绑定，禁止乱总结 |
| 导师选择 Agent | `mentor-candidate-selection` | 调用/遵循 `mentor-selection-workbook-cn` 基于总表召回 + 官网核验生成多候选 |
| 导师 Review Agent | `mentor-selection-review` | 对核心 Skill 的候选和单元格输出做硬门禁 review，不通过触发返工 |
| 人审包 Agent | `mentor-human-review-pack` | 按导师逐个输出最终 13 列草稿和证据包，与最终 Excel 同源 |
| 表格整理 Agent | `mentor-workbook-generation` | 将人审确认后的 `workbook_rows` 交回 `mentor-selection-workbook-cn` 生成最终 Excel |
| 自更新 Agent | `mentor-knowledge-update` | 根据人为错误反馈生成知识库修正建议 |

Plugin 结构采用 `plugins/mentor-selection-agent`，包含 `.codex-plugin/plugin.json`、`skills/`、`scripts/`、`schemas/`、`knowledge/`、`assets/`。仓库新增 `.agents/plugins/marketplace.json` 供 Codex 发现和安装。

## Output Contracts

所有 Agent 输出 JSON，并通过 `JSON Schema + Pydantic` 校验。Markdown、人审表、Excel 都从 JSON 生成，不能反向作为事实源。

统一阶段输出：

```json
{
  "case_id": "string",
  "stage": "requirement_analysis | source_evidence | candidate_selection | review | human_review | workbook | knowledge_update",
  "status": "passed | waiting_human | needs_revision | blocked",
  "inputs": {},
  "outputs": {},
  "evidence": [],
  "risks": [],
  "review_items": [],
  "next_action": {}
}
```

每个最终单元格字段必须绑定证据：

```json
{
  "field": "rp_requirement",
  "content_mode": "verbatim",
  "cell_value": "official text copied into the workbook",
  "source_url": "https://...",
  "source_excerpt": "exact source text",
  "checked_at": "2026-04-25",
  "confidence": "high | medium | low"
}
```

`content_mode` 固定三类：

- `verbatim`：必须复制官网原文，不允许总结或改写。用于 RP/PR/SOP 字数要求、申请材料说明、Degree Requirements、deadline 官方说明、奖学金资格说明。
- `normalized_from_source`：从官网原文抽取后按你们格式整理。用于 IELTS/TOEFL 小分、学费、QS 排名、奖学金名称/截止日期。
- `reasoned_by_ai`：允许 AI 判断，但必须基于证据。用于推荐理由、匹配风险、Review 结论、需求冲突说明。

明确禁止：把官网申请要求、RP 要求、材料要求总结成 AI 自己的话写入表格。AI 只能抽取、复制、格式化或做单独标注的判断。

## Orchestrator Rules

总控 Agent 使用 `case_manifest.json` 管理每个 case：

```text
initialized
-> requirement_analysis
-> waiting_requirement_confirmation
-> candidate_selection
-> source_evidence
-> selection_review
-> candidate_selection_retry | blocked | human_review
-> workbook_generation
-> completed
-> knowledge_update_proposed
```

硬规则：

- 需求分析未人工确认，不能进入导师选择。
- 交叉学科先锚定学生真实学科/院系背景；目标交叉方向只能作为研究对象、方法、应用场景或第二学科。
- 多项强证据可自动转向另一主学院；证据少时必须在需求分析阶段标红并人工确认。
- 导师选择先多召回候选，再由 Review 收敛。
- Review 不通过自动返工，最多 2 轮。
- 候选不足时阻塞，不凑数。
- 人审逐导师进行；未通过人审不能生成最终 Excel。
- confirmed JSON 是最终 Excel 唯一事实源。
- 人为指出错误后，只生成知识库更新建议；人工确认后才写入知识库。

## Data And Workbook Rules

`总表` 和 `2026.1` 随 plugin 打包，仓库按内部私有库设计。`总表` 是多年候选召回库，但官网/官方页面是最终事实依据。

表格字段策略：

- 13 列模板为最终输出标准。
- 历史表头变体必须归一，例如 `截止日期` -> `申请截止日期`，`导师研究方向(论文）` -> `导师研究方向（论文）`，`Statement of Purpose 字数要求` -> `RP字数要求`。
- `申请要求及材料` 按现有格式拆成 IELTS、TOEFL、Degree Requirements、GRE/GMAT、申请材料链接。
- 语言成绩是 `normalized_from_source`：读取官网原文后整理为固定格式，例如 `雅思总分：6.5 | 阅读：6.5 | 听力：6.5 | 口语：6.5 | 写作：6.5`。
- `RP字数要求` 是 `verbatim`：直接复制官网原文段落和链接。
- 导师研究方向可复制官网 research interests；如果官网没有列表，只允许基于已核验证据做 3-5 个关键词摘要，并标记为 `reasoned_by_ai`。
- 推荐理由必须是 AI 判断，但要引用学生需求和导师证据。

## Test Plan

- Plugin 安装：clone 私有库后，Codex 能发现并安装 `mentor-selection-agent`。
- Skill 触发：总控 Skill 能按阶段调用各子 Skill。
- Schema 校验：每个 Agent 缺字段、错状态、错 content mode 时失败。
- 表头兼容：覆盖现有 63 种历史表头变体，统一到 13 列标准。
- 原文规则：RP/申请材料/Degree Requirements 不允许 AI 总结；语言成绩允许结构化整理。
- 交叉学科：测试 AI+英语教育、法律+心理、传播+政治，确认无证据不跑偏。
- 流程门禁：需求未确认不能导师选择；Review 不过最多返工 2 轮；候选不足 blocked。
- 数据一致性：人审简表、confirmed JSON、最终 Excel 来自同一事实源。
- Excel 输出：最终表符合 `mentor-selection-workbook-cn` 的 13 列、合并单元格、来源链接、格式和排序规则。
- 自更新：人为错误反馈只生成修正建议，不自动改原始总表。

## Assumptions

- 第一版不做 Web 工作台，后续再扩展。
- 第一版不接外部 LLM API，由 Codex 作为推理执行者。
- 仓库是内部私有库，允许打包总表和历史学生样例。
- 效果优先于速度；任何硬门禁冲突默认阻塞并请求人工确认。
