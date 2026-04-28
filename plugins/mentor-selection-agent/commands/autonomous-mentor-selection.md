---
description: Run a mentor-selection case without asking the user for gate confirmations; the AI records autonomous decisions and still enforces evidence, review, and workbook checks.
---

# /autonomous-mentor-selection

Run one mentor-selection case end to end with AI-owned gate decisions.

## Arguments

- `case_id`: case folder name to create or continue.
- `brief_file`: student brief file. Required when creating a new case.
- `cases_root`: optional cases root. Defaults to `cases`.
- `final_workbook`: optional final workbook path.

## Preflight

1. Confirm the workspace is the `mentor-selection-agent` plugin repository and that `plugins/mentor-selection-agent/scripts/mentor_selection_cli.py` exists.
2. Check `git status --short` and note any existing user changes before editing or generating artifacts.
3. If `case_manifest.json` already exists for `case_id`, continue from that state. Otherwise initialize the case from `brief_file`.
4. Do not ask the user for confirmation. This command is the explicit authorization for the AI to decide requirement confirmation and final workbook approval.
5. Never lower the quality gates: candidate shortfall blocks, official-source evidence is required, review retries are capped at two, and final workbook rows must pass deterministic validation.

## Plan

1. Initialize or load the case manifest.
2. Enable autonomous mode in the manifest so every AI gate decision is auditable.
3. Run requirement analysis and record the AI requirement decision.
4. Build a broad candidate pool, including every user-provided mentor in `candidate_review_rows`.
5. Run candidate selection through `mentor-selection-workbook-cn`, then validate source evidence and content modes.
6. Run hard-gate review. Retry candidate selection at most two times if review fails.
7. Generate the human-review pack as an audit artifact, but approve it with `actor=ai_autonomous` only when every final `workbook_rows` item passes review and content validation.
8. Generate and finalize the workbook from confirmed JSON.

## Commands

Use the repo-local CLI for state and deterministic checks.

Initialize when needed:

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" init-case --case-id $case_id --brief-file $brief_file --cases-root $cases_root
```

Enable the non-interactive mode:

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" enable-autonomous-mode --manifest $manifest --note "AI autonomous command: no user confirmation requested"
```

When the AI has completed requirement analysis and accepts the requirement contract:

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" confirm-requirements --manifest $manifest --actor ai_autonomous --note "AI confirmed requirement contract from evidence and student brief"
```

Before workbook generation, validate the exact JSON that will become the workbook:

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" validate-workbook-content --stage-output $human_review_stage
```

Approve final rows without asking the user only after validation passes:

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" approve-human-review --manifest $manifest --confirmed-json $confirmed_json --actor ai_autonomous --note "AI approved final workbook_rows after autonomous review"
```

Finalize from the same reviewed data:

```powershell
python "plugins/mentor-selection-agent/scripts/mentor_selection_cli.py" finalize-workbook --stage-output $human_review_stage --preview-workbook $preview_workbook --confirmed-json $confirmed_json --output $final_workbook
```

## Verification

- Run `validate-stage` for each generated stage JSON.
- Run `validate-workbook-content` before any AI approval of workbook rows.
- Run `scan-headers` on historical results after code or workbook-format rule changes.
- Compare the final workbook against the confirmed JSON through `finalize-workbook`; do not hand-copy workbook values.
- If candidate shortfall, missing official evidence, format drift, or medium/low fit remains, stop in `blocked` instead of filling weak rows.

## Summary

Report:

- case id and final state;
- whether autonomous mode was enabled;
- requirement confirmation actor and workbook approval actor;
- selected mentors and any rejected/deferred user-provided mentors;
- verification commands run and their results;
- output paths for human-review pack, confirmed JSON, preview workbook, and final workbook.

## Next Steps

If the run blocks, give the exact blocker and the smallest evidence or source-search action needed to unblock it. If the run completes, suggest a later manual audit of the generated human-review pack, but do not wait for that audit inside this command.
