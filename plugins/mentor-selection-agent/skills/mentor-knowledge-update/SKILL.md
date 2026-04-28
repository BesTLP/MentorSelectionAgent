---
name: mentor-knowledge-update
description: Use when a human points out a mentor-selection error and the system must classify the error, locate the likely knowledge or rule source, and propose a safe update without directly modifying original tables.
---

# Mentor Knowledge Update

Human feedback creates an update proposal, not an automatic write to original data tables or historical student workbooks.

If the human explicitly identifies a reusable workflow, Skill, format-contract, or validation-rule defect, the agent should update the relevant plugin rule files and tests in the current working branch after recording the feedback. Original total tables and historical student result files still require explicit confirmation before being modified.

## Error Classes

- requirement analysis error;
- candidate selection error;
- source data error;
- knowledge rule error;
- workbook format error.

## Output

Return `knowledge_update` JSON with:

- feedback summary;
- affected case and mentor if known;
- likely source file or rule;
- proposed correction;
- evidence supporting the correction;
- whether original total tables need human-approved backfill.
- whether the reusable Skill/format/CLI contract was updated in the current branch.

Never modify original total tables or historical student workbooks without explicit human confirmation.
