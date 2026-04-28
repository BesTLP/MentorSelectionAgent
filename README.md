# Mentor Selection Agent

内部私有 Codex Plugin，用于自动化留学研究型项目择导：从学生需求分析、导师候选召回、官网证据抽取、硬门禁 Review、人审包生成，到最终 13 列中文择导 Excel 表格整理。

> 本仓库打包了内部总表和历史学生结果样例，默认按私有仓库使用，不适合公开发布。

## 核心设计

整个择导执行建立在成熟的 `mentor-selection-workbook-cn` Skill 之上。它是核心择导引擎，负责官方搜索、导师筛选、单元格内容约束、来源链接、奖学金硬筛、模板比对和最终 Excel 生成。

本 Plugin 在它外面补一层可安装、可追踪、可 Review 的 Agent 工作流：先做需求确认，再调用核心 Skill 做择导和 13 列草稿，随后做硬门禁 Review、人审包、最终 Excel 和知识库更新建议。不要把其它子 Agent 理解成要替代 `mentor-selection-workbook-cn` 重新做一套择导逻辑。

## 能做什么

- **总控流程**：用 `case_manifest.json` 管理每个学生 case 的阶段、门禁、返工次数和产物路径。
- **需求分析**：先输出需求分析表，确认主学科、交叉方向、禁止跑偏边界和人工确认项。
- **交叉学科择导**：默认锚定学生真实学科/院系背景，不因 AI、法律、心理、传播等关键词自动跑偏到跨度过大的学院。
- **导师候选选择**：以 `mentor-selection-workbook-cn` 为核心执行 Skill，用内部 `总表` 召回候选，再用官网/官方来源做最终核验。
- **官网证据抽取**：校验核心 Skill 的输出字段，分为 `verbatim`、`normalized_from_source`、`reasoned_by_ai`，防止把官网要求总结成 AI 自己的话。
- **硬门禁 Review**：直接审核核心 Skill 产出的候选和 13 列单元格草稿；需求匹配、背景不跑偏、数据准确、表格格式四项并列，任一失败就返工或阻塞。
- **逐导师人审包**：每个导师按最终 Excel 的 13 列草稿逐项审核，和最终 Excel 使用同一份 `workbook_rows`。
- **最终 Excel 生成**：把人审确认后的 `workbook_rows` 交回成熟的 `mentor-selection-workbook-cn` Skill，保持 13 列模板、合并单元格、来源链接和格式规则。
- **知识库自更新建议**：人为指出错误后只生成修正建议，人工确认后再更新知识库。

## Plugin 结构

```text
.agents/plugins/marketplace.json
plugins/mentor-selection-agent/
  .codex-plugin/plugin.json
  skills/
    mentor-selection-agent/
    mentor-requirement-analysis/
    mentor-source-evidence/
    mentor-candidate-selection/
    mentor-selection-review/
    mentor-human-review-pack/
    mentor-workbook-generation/
    mentor-knowledge-update/
    mentor-selection-workbook-cn/
    mentor-management/
    student-management/
  scripts/
  schemas/
  references/
  knowledge/
```

## Knowledge Management

- `$mentor-management` builds mentor management workbooks from `knowledge/source-workbooks/总表`, grouped as `knowledge/mentor-management/<地区>/<学校>/<规范专业>/导师表.xlsx`.
- `$student-management` builds non-destructive historical student management copies from `knowledge/historical-results/2026.1`, grouped as `knowledge/student-management/<地区>/<规范专业>/<学生名>.xlsx`.
- `$mentor-management` also writes `knowledge/mentor-management/_index.json` and `_index.xlsx`; future total-table search should query this index first, then open the matched management workbook/source row instead of full-scanning all regional total tables.
- Mentor/source workbook formatting is template-first: source total tables and generated management copies use the 13-column `mentor-selection-workbook-cn/assets/latest-template.xlsx` layout. Legacy extra columns such as `WRITING SAMPLE` are projected into their canonical column without dropping text.
- Both management commands use explicit major synonyms from `knowledge/disciplines/major-aliases.json`.

```powershell
python "plugins\mentor-selection-agent\scripts\mentor_selection_cli.py" build-knowledge-management --json
python "plugins\mentor-selection-agent\scripts\mentor_selection_cli.py" format-source-workbooks --source-root "plugins\mentor-selection-agent\knowledge\source-workbooks\总表" --in-place --json
python "plugins\mentor-selection-agent\scripts\mentor_selection_cli.py" search-mentor-management-index --query "communication AI" --json
```

## 安装使用

1. Clone 本私有仓库到本地。
2. 确认 Codex 已安装/启用 `Browser Use` 和 `Superpowers`。导师搜索默认依赖这两个 companion plugin：`Browser Use` 用于官网导航、导师主页核验和动态页面检查；`Superpowers` 用于计划、调试、测试和完成前验证。可运行：

```powershell
python "plugins\mentor-selection-agent\scripts\mentor_selection_cli.py" check-plugin-dependencies --json
```

若缺失，可先尝试：

```powershell
python "plugins\mentor-selection-agent\scripts\mentor_selection_cli.py" check-plugin-dependencies --install --json
```

如果当前 Codex 版本不支持命令行安装 plugin，请在 Codex 插件界面安装/启用 `Browser Use` 与 `Superpowers`。缺失时导师搜索阶段应阻塞，而不是降级为普通网页搜索或临时 prompt 流程。

3. 在 Codex 中安装/启用本仓库 marketplace 中的 `mentor-selection-agent` plugin。
4. 在对话中触发：

```text
Use $mentor-selection-agent to start a new mentor-selection case.
```

最终表格阶段会通过 `mentor-workbook-generation` 调用并复用 `$mentor-selection-workbook-cn`。

人审阶段可直接在 Codex 中打开交互式人审表：

```powershell
python "plugins\mentor-selection-agent\scripts\mentor_selection_cli.py" open-human-review `
  --stage-output "cases\example-case\stages\human_review.json" `
  --output "cases\example-case\stages\human_review.confirmed.json" `
  --json
```

该命令会自动选择本机可用端口并输出 `localhost` URL；在 Codex 中用 `@browser-use` 打开后，可直接勾选导师、填写重新搜索路线并提交写回 JSON。

## 本地验证

运行单元测试：

```powershell
python -m unittest discover -s "plugins\mentor-selection-agent\tests" -v
```

扫描历史表头归一：

```powershell
python "plugins\mentor-selection-agent\scripts\mentor_selection_cli.py" scan-headers "plugins\mentor-selection-agent\knowledge\historical-results\2026.1"
```

更多测试命令见：

- `plugins/mentor-selection-agent/references/testing-guide.md`
- `plugins/mentor-selection-agent/references/implementation-plan.md`

## 关键原则

- 需求分析未确认，不进入导师选择。
- 候选不足时阻塞，不凑数。
- Review 最多自动返工 2 轮。
- 人审未通过，不生成最终 Excel。
- confirmed JSON 是最终 Excel 的唯一事实源。
- 官网 RP/申请材料/Degree Requirements 等字段必须复制原文，不允许 AI 总结。
- `mentor-selection-workbook-cn` 是最终 workbook 格式权威，不要另写一套表格规则。
