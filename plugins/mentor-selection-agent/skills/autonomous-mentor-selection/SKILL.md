---
name: autonomous-mentor-selection
description: Use when the user wants mentor selection to run without user confirmation, with AI making requirement and final workbook gate decisions while preserving evidence, review, candidate-shortfall, and workbook validation gates.
---

# Autonomous Mentor Selection

This is the stable plugin entry for fully AI-driven mentor selection. It is the non-interactive wrapper around `mentor-selection-agent`, not a replacement for the core workflow.

Use this skill when the user says they do not want requirement confirmation, human review approval, or other gate prompts, and wants the AI to decide the case end to end.

## Core Rule

Do not ask the user for confirmation during this workflow. The user's request to use this skill is the authorization for AI-owned gate decisions.

This exception is narrow:

- Keep all hard quality gates.
- Block on candidate shortfall instead of filling weak candidates.
- Preserve official-source evidence requirements.
- Preserve `content_mode` rules.
- Preserve review retry limit.
- Validate `workbook_rows` before approving workbook generation.
- Record AI gate decisions with `actor=ai_autonomous`.
- In daily batch execution, unresolved students become `needs_attention` with an actionable reason; do not stop the batch or mark other students blocked.
- In daily batch execution, keep heavy work serial by default. Requirement parsing and case-directory bookkeeping may be pipelined, but mentor recall, official browsing, review, and workbook generation should process one student at a time unless the user explicitly requests higher throughput and the batch is small.
- Protect memory: never dump full mentor-management indexes, large JSON files, full workbook rows, or long search payloads into chat/terminal output. Use bounded summary commands and small limits.

## Required Flow

1. Load or initialize the case manifest.
2. Run:

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" enable-autonomous-mode --manifest $manifest --note "AI autonomous skill: no user confirmation requested"
```

3. Follow `mentor-selection-agent` for state orchestration.
4. Follow `mentor-requirement-analysis`, then record the AI requirement decision:

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" confirm-requirements --manifest $manifest --actor ai_autonomous --note "AI confirmed requirement contract from evidence and student brief"
```

5. Follow `mentor-candidate-selection` and `mentor-selection-workbook-cn` for candidate recall, official verification, and draft `workbook_rows`.
6. Follow `mentor-source-evidence` and `mentor-selection-review`.
7. If review fails, retry candidate selection at most two times. If still failing, block.
8. Generate the human-review pack as an audit artifact. Do not wait for a human.
9. Before AI approval, run:

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" validate-workbook-content --stage-output $human_review_stage
```

10. Approve only if validation passes:

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" approve-human-review --manifest $manifest --confirmed-json $confirmed_json --actor ai_autonomous --note "AI approved final workbook_rows after autonomous review"
```

11. Finalize the workbook from confirmed JSON.

## Output

Report:

- final case state;
- whether autonomous mode is enabled;
- requirement and workbook approval actors;
- selected mentors;
- rejected/deferred user-provided mentors if any;
- blockers if the workflow cannot safely complete;
- `needs_attention` cases in daily batch mode, including the smallest next action;
- validation commands and results;
- final artifact paths.
