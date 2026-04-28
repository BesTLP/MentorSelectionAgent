---
name: student-management
description: Use to build non-destructive student historical-result management copies, grouped by region and canonical major with one workbook per student.
---

# Student Management

Builds a browsable management copy of historical student result workbooks.

This skill is for history organization, debugging, and pattern review only. Historical student workbooks must not seed production mentor candidates or final workbook evidence.

## Inputs

- Historical result workbooks: `plugins/mentor-selection-agent/knowledge/historical-results/2026.1/*.xlsx|*.xlsm`
- Major alias map: `plugins/mentor-selection-agent/knowledge/disciplines/major-aliases.json`
- Output root: `plugins/mentor-selection-agent/knowledge/student-management/`

## Rules

- Keep source workbooks unchanged.
- Parse filenames as `地区-专业-学生-顾问-日期`.
- Group output as `地区/规范专业/学生名.xlsx` or `.xlsm`.
- Use only explicit aliases from `major-aliases.json` for synonym merging.
- If a student output name collides, append a short source-path hash instead of overwriting.
- Put unparseable files under `_needs-review` and record the warning in `_manifest.json`.

## Command

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" build-student-management --json
```

The command writes `knowledge/student-management/_manifest.json` and generated Excel management copies.

## Output

Report:

- manifest path;
- student file count;
- output file count;
- canonical major grouping;
- duplicate-name handling;
- any `_needs-review` files or warnings.
