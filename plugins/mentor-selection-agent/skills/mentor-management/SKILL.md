---
name: mentor-management
description: Use to build non-destructive mentor management workbooks from internal regional total tables, grouped by region, school, and canonical major.
---

# Mentor Management

Builds a browsable management copy of the internal mentor total tables.

This skill is for knowledge-base organization and fast total-table lookup. Its index is generated from `knowledge/source-workbooks/总表`, so candidate recall may search the index first and then inspect the narrowed management workbook/source row. It still does not provide final official evidence for selected mentors.

## Inputs

- Source total tables: `plugins/mentor-selection-agent/knowledge/source-workbooks/总表/*.xlsx`
- Major alias map: `plugins/mentor-selection-agent/knowledge/disciplines/major-aliases.json`
- Output root: `plugins/mentor-selection-agent/knowledge/mentor-management/`

## Rules

- Source workbook content is preserved, but source total tables may be reformatted in place with `format-source-workbooks` when they need to be browsed directly.
- Group output as `地区/学校/规范专业/导师表.xlsx`.
- Put all rows for the same region, school, and canonical major in the same workbook.
- Use only explicit aliases from `major-aliases.json` for synonym merging.
- Use the nearest previous non-empty school and major cells for continuation rows, but copy the original row values as-is.
- Align generated workbooks to `mentor-selection-workbook-cn/assets/latest-template.xlsx`, not to legacy source-table styling. Project legacy/extra columns into the canonical 13-column shape and keep non-empty extra-column text inside the mapped canonical column.
- Merge shared school/program cells across continuation rows so same-school same-program mentor groups open in the expected table format.
- Keep non-empty source rows traceable through `_manifest.json`; rows that cannot be assigned go under `_needs-review`.
- Write `_index.json` and `_index.xlsx` as the first lookup surface for total-table search. Each mentor hit must include region, school, canonical major, mentor name, homepage, source path/row, management path/row, warnings, and search text. Search the index before opening full regional source workbooks.

## Command

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" build-mentor-management --json
```

The command writes `knowledge/mentor-management/_manifest.json`, `knowledge/mentor-management/_index.json`, `knowledge/mentor-management/_index.xlsx`, and generated Excel management copies.

Normalize the browsable source total tables themselves when needed:

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" format-source-workbooks --source-root "plugins/mentor-selection-agent/knowledge/source-workbooks/总表" --in-place --json
```

Search the index before opening workbooks:

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" search-mentor-management-index --query "communication AI" --json
```

## Output

Report:

- manifest path;
- index JSON/XLSX paths and index hit count when searching;
- source workbook count;
- classified row count;
- mentor row count;
- output workbook count;
- any `_needs-review` rows or warnings.
