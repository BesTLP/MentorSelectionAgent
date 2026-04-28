---
name: mentor-workbook-generation
description: Use after human review confirms the selected mentors. This prepares confirmed JSON for final workbook generation and must reuse the existing mentor-selection-workbook-cn skill for the actual 13-column Chinese workbook rules.
---

# Mentor Workbook Generation

This skill is a final bridge into `mentor-selection-workbook-cn`.

`mentor-selection-workbook-cn` is the workbook and cell-rule authority. This skill must not reconstruct the workbook from summaries, Markdown, or ad hoc candidate lists.

## Required Reuse

Always invoke and follow `mentor-selection-workbook-cn` for the final workbook's:

- 13 canonical columns;
- grouped headers;
- merged shared cells;
- school/program/mentor field formatting;
- visible source URL conventions;
- latest template comparison.

Do not duplicate or replace those workbook rules here.

## Pattern B Builder

When final rows are assembled from structured official evidence, use `build_requirement_pattern_b` to create the `申请要求及材料` cell. The payload should contain IELTS, TOEFL, optional PTE, Degree Requirements, GRE/GMAT, and application-material link data. Missing score components are rendered as `无`, while every non-GRE section must keep a visible source URL after the content.

## Inputs

- Human-confirmed JSON containing the reviewed `outputs.workbook_rows`.
- Evidence records with content modes.
- Existing template asset from `mentor-selection-workbook-cn`.

## Rules

- Before opening human review in the default fast path, run `validate-finalization-ready --stage-output <human_review_or_candidate_pool.json>` and fix any missing/invalid `outputs.workbook_rows`. This moves Pattern B, deadline/RP, tuition, scholarship, mentor-publication, and evidence-binding work before the reviewer clicks submit.
- Fastest post-review delivery command is `build-final-workbook-from-human-review --stage-output <human_review.json> --submission-json <human-review-submission.json> --confirmed-json <workbook.confirmed.json> --output <final.xlsx>`. It applies the checkbox submission, filters checked `workbook_rows`, validates content once, writes the final workbook, and writes confirmed JSON without creating a separate `workbook.json` or `.preview.xlsx`.
- If the reviewer does not reply during the 2-minute human-review window, use `build-final-workbook-from-human-review --stage-output <human_review.json> --default-approved-after-timeout 120 --confirmed-json <workbook.confirmed.json> --output <final.xlsx>` to generate the final workbook from the current checked rows.
- In daily batch mode, `run-daily-batch` applies the same timeout-default path with `default-approved-after-timeout 120`, writes the final workbook directly, and does not create `.preview.xlsx`.
- Default final delivery command for already-confirmed stage JSON is `build-final-workbook --stage-output <human_review.confirmed.json> --confirmed-json <workbook.confirmed.json> --output <final.xlsx>`. Use `generate-workbook` plus `finalize-workbook` only for explicit preview/debug workflows.
- Main controller merges `workbook_row_fragment` objects from read-only subagents into final `workbook_rows`; workbook-generation subagents do not write files.

- Generate the workbook only from confirmed JSON.
- Do not use the human review Markdown as the fact source.
- Use the same `workbook_rows` that were prepared before human review. Do not regenerate a different row set after approval unless review explicitly requested a revision.
- After the reviewer confirms mentors, the final phase must not perform official research, Pattern B construction, source extraction, or manual row synthesis; it should only apply the submission, filter rows, validate, and write Excel.
- Preserve `verbatim` official text exactly, except for line breaks required by the workbook cell.
- Format `normalized_from_source` fields according to the existing workbook rules.
- In the default fast path, render Excel directly from the approved confirmed JSON. Do not create a second workbook-stage JSON if it would duplicate the confirmed JSON, and do not keep preview workbooks unless the user explicitly requests a preview or an Excel file lock forces a revision copy.
- Before exporting Excel, run the workbook content gate: school names must use Chinese-first historical order; deadline cells must start with `仅供参考`, contain copied `source_excerpt` text, and include a visible URL directly after the copied content; RP cells must contain copied `source_excerpt` text and a visible URL directly after the copied content; `申请要求及材料` must follow historical-results numbered sections, either compact `1.语言要求` / `2.学位和成绩要求` / `3.具体申请材料` or detailed `1.雅思` / `2.托福` plus degree/materials/testing blocks, with a visible URL after each content block; every mentor cell must use the historical `*注：` label and include a non-empty `文章：` block unless no-publication evidence is bound.
