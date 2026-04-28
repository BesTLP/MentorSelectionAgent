# Orchestrator State Machine

The orchestrator uses `case_manifest.json` as the state source.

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

## Gate Rules

- Requirement analysis must be human-confirmed before candidate selection.
- `mentor-selection-workbook-cn` is the core execution skill for candidate research, official-source search, draft 13-column workbook rows, and final Excel generation. The orchestrator and specialist skills add gates around it; they must not fork a separate selection/workbook rule set.
- Candidate selection may retry at most twice after review failure.
- Selection review decides whether the candidate pool and draft workbook rows can move to human review. Missing final Excel cell evidence should be visible in `outputs.workbook_rows` and recorded as a `workbook_generation` blocker.
- Human review must approve the confirmed JSON before workbook generation.
- Workbook generation requires human approval plus complete final field evidence binding. The final Excel must render from the same `workbook_rows` reviewed by the human.
- Block instead of filling weak candidates.
- Knowledge updates are proposals until a human approves them.
