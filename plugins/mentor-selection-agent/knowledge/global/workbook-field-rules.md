# Workbook Field Rules

The final workbook uses the existing `mentor-selection-workbook-cn` skill as the formatting authority.

## Canonical Columns

1. 学校名称（中英文）
2. 2026QS综合排名
3. 申请截止日期
4. 专业名称（中英文）
5. 专业链接
6. 申请要求及材料
7. RP字数要求
8. 导师研究方向（论文）
9. 推荐理由
10. 导师邮箱
11. 导师官网链接
12. 学费
13. 奖学金项目

## Header Normalization

Historical headers must normalize into the canonical 13 columns. Examples:

- `截止日期` -> `申请截止日期`
- `2026 QS综合排名` -> `2026QS综合排名`
- `导师研究方向(论文）` -> `导师研究方向（论文）`
- `Statement of Purpose 字数要求` -> `RP字数要求`

## Content Modes

Use `references/field-content-policy.md` as the field-level evidence policy.
