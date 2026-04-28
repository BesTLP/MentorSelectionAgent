---
name: mentor-selection-agent
description: Use when running the full internal graduate mentor-selection workflow as an installable Codex plugin. This orchestrates requirement analysis, source evidence extraction, candidate selection, review, human review packaging, workbook generation, and knowledge update proposals.
---

# Mentor Selection Agent

This is the top-level orchestrator. It manages state, gates, retries, and artifact paths. It does not perform specialist research or workbook judgment itself.

`mentor-selection-workbook-cn` is the core mentor-selection execution skill. It already contains the mature search, mentor-selection, cell-level constraints, and final Excel generation rules. All candidate research, official-source extraction, draft workbook rows, and final workbook formatting must be based on that skill. The other skills are governance layers around it: requirement parsing before execution, evidence-contract validation during execution, hard review after execution, human review packaging, and knowledge-update proposals.

Do not fork or replace the `mentor-selection-workbook-cn` rules with a second prompt-only selection workflow.

## Required Runtime Plugins

Every mentor-search run requires these companion Codex plugins:

- `browser-use` / `@browser-use` from `openai-bundled`: default browser/navigation surface for official university pages, mentor pages, dynamic pages, PDFs, and source verification.
- `superpowers` / `@superpowers` from `openai-curated`: default engineering workflow layer for planning, TDD, systematic debugging, execution discipline, and verification.

Before starting requirement analysis, candidate search, source evidence extraction, or workbook generation, run:

```powershell
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py check-plugin-dependencies --json
```

If either plugin is missing, rerun with `--install` for best-effort auto-install. If Codex does not expose a plugin install command in the current environment, block the workflow and instruct the user to install Browser Use and Superpowers from Codex plugins. Do not silently continue with generic browsing or ad hoc workflow discipline.

## Required Specialist Skills

- `mentor-selection-workbook-cn`: core execution engine for official search, mentor selection, 13-column cell construction, visible source URLs, template matching, and final workbook generation.
- `mentor-requirement-analysis`: produces the per-student structured requirement table used as the direct mentor-selection input.
- `mentor-source-evidence`: validates and labels official evidence from the workbook engine as `verbatim`, `normalized_from_source`, or `reasoned_by_ai`.
- `mentor-candidate-selection`: invokes the workbook engine to select multiple candidate programs and mentors from current official sources plus the approved total table; historical student result sheets are only debugging/evaluation material.
- `mentor-selection-review`: applies hard gates and decides pass, retry, or block.
- `mentor-human-review-pack`: renders candidate audit rows with per-row checkboxes, and can generate an interactive HTML review artifact with a route-adjustment textbox and submit button.
- `mentor-workbook-generation`: passes human-confirmed JSON back into `mentor-selection-workbook-cn` for final Excel generation.
- `mentor-knowledge-update`: proposes knowledge updates from human error feedback.
- `mentor-management`: builds non-destructive mentor management workbooks from the internal total tables, grouped by region, school, and canonical major.
- `student-management`: builds non-destructive student historical-result management copies, grouped by region and canonical major with one workbook per student.

## State Machine

Use `case_manifest.json` as the single workflow state file.

Valid state flow:

```text
initialized
-> requirement_analysis
-> waiting_requirement_confirmation
-> candidate_pool
-> candidate_selection
-> source_evidence
-> selection_review
-> candidate_selection_retry | blocked | human_review
-> workbook_generation
-> completed
-> knowledge_update_proposed
```

Hard gates:

- Do not enter candidate selection until the per-student structured requirement table is complete. Requirement analysis does not block by default: normalize the brief into the fixed `模块 / 字段 / 信息` table, leave missing fields blank, and proceed automatically. Do not wait on a timed confirmation window. Use human confirmation only for real blockers such as contradictory degree/intake instructions, missing final count, ambiguous hard quotas, complex interdisciplinary routing that needs anchor/boundary confirmation, or required files/lists that were promised but not provided.
- If the user does not explicitly state the application level, default the case to PhD mentor selection. Requirement analysis must not block solely because the degree level is absent; it should record the PhD default and only ask the user to correct it if needed.
- Missing optional student information must not block the workflow. If background, RP, language score, publications, work experience, target count, seed mentor URL, or blacklist is omitted, record the corresponding field as not provided/none stated and continue with the stated academic direction and constraints.
- The only supported non-interactive exception is the `/autonomous-mentor-selection` command. It must first run `enable-autonomous-mode`, then record gate decisions with `actor=ai_autonomous`; all evidence, review, candidate-shortfall, retry-limit, and workbook validation gates still apply.
- When the user explicitly provides mentor URLs or names, requirement analysis only records them; it does not decide whether they are usable. Candidate selection must de-duplicate them into `outputs.candidate_review_rows` with `mentor_homepage_url`, `seeded_by_user: true`, `provided_count`, `provided_urls`, `review_decision`, and evidence-backed `non_selection_reason` when not selected.
- Do not generate the final workbook until human review has approved the confirmed JSON.
- Human review uses a 2-minute human-review window by default. After `human-review.html` is opened, wait up to 120 seconds for corrections or checkbox submission; if no response arrives, treat the current checked rows as approved and immediately generate the final workbook with the timeout-default path.
- Human review approval is checkbox-driven: only candidates with `candidate_review_rows[].human_review_checked=true` enter final workbook generation. A `review_decision=selected` row can still be rejected by the human if unchecked. Unchecked selected candidates do not satisfy quotas and must be recorded as human rejected rather than silently reused. If checked candidates do not satisfy required region/school/total quotas, write `human_review_quota_shortfalls` and transition back to candidate supplementation/retry for new candidates.
- Human review rejection is a separate status layer, not a rewrite of AI fit. When a selected row is unchecked, preserve its original `review_decision`, `fit_level`, `selection_reason`, `matched_user_terms`, and evidence fields; set `human_review_status=human_rejected` and record `human_rejection_reason` only if the reviewer supplied one. If no reason is supplied, keep it visible as human rejected without a stated reason.
- Do not invent candidates to satisfy a target count. If there are not enough qualified candidates, return `blocked`.
- Before returning `blocked` for candidate shortfall, require the candidate-selection stage to record recall coverage across department pages, university-wide expert directories, accepted cross-faculty secondary directions, Chinese/English keyword searches, and research postgraduate supervisor lists/PDFs.
- Default to `recall_plan.workflow_mode=fast_workbook`: use total-table-first recall, current official verification for selected mentors, and direct workbook-row construction. Do not require a per-school recall matrix for ordinary fixed-school cases unless the user asks for full audit, a shortfall/blocker must be justified, or the stage sets `workflow_mode=full_audit`.
- In `workflow_mode=full_audit`, or when documenting candidate shortfall, search every listed school fully before selecting the final quota row(s). Require `recall_coverage.school_recall_rows`, `recall_plan.required_surface_types`, and `school_recall_rows[].surface_statuses` to show full recall completion for every target school.
- Candidate recall must start with the total-table index: `knowledge/mentor-management/_index.json`, generated from `knowledge/source-workbooks/总表`. If the index is missing or stale, run `build-mentor-management` first. The candidate pool must set `recall_plan.source_workbook_first=true`, `recall_plan.source_workbook_policy=required_first_recall_reference`, and `recall_plan.source_workbook_index_first=true`, then record the index search as the first `recall_coverage.search_audit_rows` group with matched management workbook paths plus original `source_path`/`source_row`. Do not full-scan all regional total workbooks unless the index is unavailable or produces an audited no-match that requires fallback. If the total table/index is missing, unreadable, or not searched, return `blocked` instead of silently continuing with web search.
- Total-table hits are recall candidates, not final facts. Every total-table mentor hit must appear in `outputs.candidate_review_rows` or in a hard-rejected list with an evidence-backed hard-constraint reason. Selected rows still require current official web evidence. Historical-results student sheets are only debugging/evaluation fixtures; they must not seed selected candidates, `selection_evidence_fields`, or workbook rows.
- Retry candidate selection at most two times after review failure.
- `outputs.candidate_review_rows` is the human audit surface. Every row must include `mentor_homepage_url` pointing to the official mentor profile, official staff directory entry, or user-provided mentor page/PDF when that is the only profile evidence. `outputs.workbook_rows` is the only final 13-column Excel source.
- In default `fast_workbook` mode, prepare and validate `outputs.workbook_rows before human-review`; run `validate-finalization-ready` before opening `human-review.html`. Human review must not be used as a signal to start building final table cells.
- User-provided mentors must be visible in human review even when rejected, deferred, or still needing research. They must not enter the final Excel unless `review_decision` is `selected` or a human explicitly approves the exception.
- Human feedback creates a knowledge update proposal; it must not directly modify the original workbooks.
- If human feedback exposes a reusable workbook-format, agent-rule, or skill-contract error, route it immediately to `mentor-knowledge-update`, update `mentor-selection-workbook-cn` / `references/workbook-format.md` / CLI gates after human confirmation or explicit instruction, then regenerate the affected human-review JSON, Markdown, and Excel from `outputs.workbook_rows`.

## Subagent Fast Workflow

Use 2-4 read-only research subagents for ordinary fixed-school cases when the runtime supports parallel agents and the case has independent school or field groups. The main controller decides whether to enable subagents based on task shape, source complexity, and time pressure; do not ask the user to decide whether subagents should be turned on. Main controller keeps final decisions: requirement confirmation, school/discipline boundaries, final mentor selection, stage JSON writes, `human-review.html`, confirmed JSON, and final Excel generation.

Default dispatch:

- school-group research subagents: split the target list into independent groups of 2-4 schools and ask each subagent to verify official candidate evidence, PhD/JSD/SJD route support, mentor fit, and recent-publication evidence from the last three years;
- field-evidence subagents: use only when official requirement extraction is the bottleneck, such as Pattern B language/application-material blocks, deadline/RP, tuition, and scholarship fields;
- final review subagent: use for high-risk or pre-delivery review only; it checks hard gates and reports findings, but the main controller applies the decision.

Subagents are research accelerators, not artifact owners. They must return structured notes and official URLs only; they must not write stage JSON, confirmed JSON, review HTML, Markdown mirrors, or Excel files. Historical-results sheets may be used only for format comparison or debugging, never as final selected evidence. If subagents report a shortfall, keep the shortfall visible and do not pad the list.

Do not route "whether to use subagents" to human confirmation. Human confirmation is reserved for real requirement blockers, hard quota ambiguity, route exceptions, or final candidate approval. If a case is naturally parallelizable, dispatch subagents directly and continue the main-thread work while they run.

Model defaults: subagents use `gpt-5.5`. The main controller chooses `reasoning_effort` by task difficulty: high for official research and ordinary review, lower only for mechanical formatting/extraction when supported, and xhigh for difficult route/evidence conflicts or pre-delivery hard-gate review.

## Daily Batch Workflow

Use daily batch mode when the user provides a Word document or pasted text containing multiple student briefs. The batch controller parses all students first, writes a daily overview, then processes each student independently. Batch mode must preserve every `human-review.html`, must not generate Markdown human-review packs by default, and must use final Excel as the delivery artifact when a student's `workbook_rows` are already ready.

Default execution is a memory-safe pipeline, not full parallel execution. Parse and normalize all student requirements up front, then run heavy mentor recall, official-source browsing, review, and workbook generation one student at a time. While one student is in heavy mentor selection, the next student's lightweight requirement parsing, round normalization, case-directory preparation, and exclusion-policy setup may already be prepared because those steps do not open browsers, large indexes, or workbooks.

Default batch command sequence:

```powershell
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py parse-daily-batch --input path/to/requirements.docx --date YYYY-MM-DD --output daily_runs/YYYY-MM-DD/batch_requirements.json
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py run-daily-batch --batch-json daily_runs/YYYY-MM-DD/batch_requirements.json --cases-root cases --concurrency 1 --auto-final-timeout 120
```

For one-command intake, run:

```powershell
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py run-daily-batch --input path/to/requirements.docx --date YYYY-MM-DD --cases-root cases --concurrency 1 --auto-final-timeout 120
```

Batch requirements:

- parse Word `.docx` and `.txt`/pasted-text files into `batch_requirements.json`;
- detect declared student count versus parsed student count and show mismatches in `daily_runs/YYYY-MM-DD/index.html`;
- parse the current selection round from `择导类型`, `当前择导轮数`, or similar fields into `selection_round.current_round` and write batch artifacts under `学生/第 k 轮/择导结果`;
- parse previous-round avoidance into `exclusion_policy`, including `avoid_previous_mentors`, `mentor_rounds_to_avoid`, `mentor_round_labels_to_avoid`, and collected `excluded_mentor_names`;
- when `avoid_previous_mentors=true` and the current round is `k`, default `mentor_rounds_to_avoid` to all prior rounds `1..k-1` unless the brief explicitly names different avoided rounds;
- before finalizing a batch case, read prior `学生/第 k 轮/择导结果` Excel files for the same student, collect mentor names, and mark the current case `needs_attention` if a selected candidate reuses an excluded previous-round mentor;
- treat school/region/direction quotas as hard quotas, but the batch default must not block any student or stop the batch;
- when hard quotas, official evidence, PhD route evidence, or ready `workbook_rows` are missing, mark that student `needs_attention` with the smallest actionable reason instead of `blocked`;
- continue all other students even when one student is `needs_attention`;
- generate one structured requirement table per student and preserve it as each case's direct demand-source for mentor search;
- run outer student concurrency at 1 by default; stability and memory safety take priority for 10-20 student daily batches, and the main controller may only raise concurrency deliberately for small, low-risk batches;
- keep a lightweight pipeline: parse and normalize the next students' requirements, output directories, round labels, and exclusion policies up front while the current student enters mentor selection; do not overlap heavy mentor recall, browser research, official verification, or final workbook generation by default;
- after `human-review.html` is generated, use the current checked rows and `--default-approved-after-timeout 120` if no human reply arrives.

## Memory-Safe Batch Operation

Never print or paste large knowledge files, full workbook dumps, or full mentor-management index entries into chat or terminal output. In particular, do not use `Get-Content -Raw` on `knowledge/mentor-management/_index.json`, historical workbook exports, or daily summaries that contain embedded row text. Use bounded CLI helpers and summary fields instead.

For mentor-management lookup, prefer:

```powershell
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py search-mentor-management-index --query "education cross-border" --match any --limit 20 --json
```

Keep `--limit` small for exploration, use `--match any` for broad recall, and do not request full hit payloads unless debugging a single known record. If more evidence is needed, open only the matched `output_path` or official URL for that candidate.

## CLI Helpers

Use `scripts/mentor_selection_cli.py` for deterministic checks:

```powershell
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py parse-daily-batch --input path/to/requirements.docx --date YYYY-MM-DD --output daily_runs/YYYY-MM-DD/batch_requirements.json
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py run-daily-batch --batch-json daily_runs/YYYY-MM-DD/batch_requirements.json --cases-root cases --concurrency 1 --auto-final-timeout 120
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py run-daily-batch --input path/to/requirements.docx --date YYYY-MM-DD --cases-root cases --concurrency 1 --auto-final-timeout 120
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py validate-stage path/to/stage.json
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py validate-manifest path/to/case_manifest.json
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py enable-autonomous-mode --manifest path/to/case_manifest.json --note "AI autonomous command"
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py confirm-requirements --manifest path/to/case_manifest.json --note "confirmed in chat"
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py confirm-requirements --manifest path/to/case_manifest.json --actor ai_autonomous --note "AI confirmed in autonomous command"
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py validate-finalization-ready --stage-output cases/example-case/stages/candidate_pool.json
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py human-review-pack --stage-output cases/example-case/stages/candidate_pool.json --html-output cases/example-case/human-review.html
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py open-human-review --stage-output cases/example-case/stages/human_review.json --output cases/example-case/stages/human_review.confirmed.json --json
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py apply-human-review-submission --stage-output cases/example-case/stages/human_review.json --submission-json cases/example-case/human-review-submission.json --output cases/example-case/stages/human_review.confirmed.json
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py serve-human-review --stage-output cases/example-case/stages/human_review.json --output cases/example-case/stages/human_review.confirmed.json --port 8765
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py build-human-review --case-dir cases/example-case --config cases/example-case/case_data/human_review.json --update-manifest
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py approve-human-review --manifest path/to/case_manifest.json --confirmed-json path/to/confirmed.json --note "approved in chat"
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py approve-human-review --manifest path/to/case_manifest.json --confirmed-json path/to/confirmed.json --actor ai_autonomous --note "AI approved in autonomous command"
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py build-final-workbook-from-human-review --stage-output cases/example-case/stages/human_review.json --submission-json cases/example-case/human-review-submission.json --confirmed-json cases/example-case/stages/workbook.confirmed.json --output cases/example-case/final.xlsx
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py build-final-workbook --stage-output cases/example-case/stages/human_review.confirmed.json --confirmed-json cases/example-case/stages/workbook.confirmed.json --output cases/example-case/final.xlsx
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py scan-headers "plugins/mentor-selection-agent/knowledge/historical-results/2026.1"
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py build-mentor-management --json
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py search-mentor-management-index --query "communication AI" --json
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py build-student-management --json
python plugins/mentor-selection-agent/scripts/mentor_selection_cli.py build-knowledge-management --json
```

## Output Contract

Every specialist stage must output the common stage JSON shape documented in `schemas/stage-output.schema.json`. Review and Excel artifacts must be generated from JSON, not used as the fact source.

For human review and workbook generation, keep two surfaces separate. The default human-review artifact is interactive HTML rendered from `outputs.candidate_review_rows`, grouped by school, with each school table ordered as selected, deferred, rejected, then needs-research. Each row includes a checkbox plus human status/reason columns. Homepage and evidence cells must include both a clickable link label and the raw URL text, so reviewers can open and copy the exact source. Markdown mirrors are optional debug/portable artifacts only when explicitly requested. Interactive HTML review adds checkbox inputs, per-row rejection-reason inputs, a `researchRouteAdjustment` textbox, and a submit button that produces a structured submission JSON. To open directly in Codex across different computers, run `open-human-review` rather than hardcoding Python paths or ports; it uses the current interpreter and an available localhost port, then returns a URL for `@browser-use` to open. The canonical fact object for Excel is `outputs.workbook_rows`; it must be prepared and validated before human review, stays in confirmed JSON, and is rendered only by workbook-generation tools, not inside the candidate human-review artifact. Final Excel must render only checked and approved `outputs.workbook_rows`.

For candidate-pool readiness in the default `fast_workbook` mode, the hard machine checks are total-table-first recall and official current-source evidence for selected mentors. In `full_audit` mode, full recall is not a prose claim: each target school must have a surface matrix covering the required surface types, with specific audit row ids and either candidate ids or no-match reasons. If this matrix is incomplete in `full_audit`, route back to candidate selection instead of opening human review.

## Artifact Policy

Default `fast_workbook` cases should keep only the artifacts needed for traceability and handoff:

- Keep: `case_manifest.json`, core stage JSONs, the confirmed JSON that is the Excel fact source, and the final workbook.
- Generate review HTML only when a human review gate is active or the user asks to inspect it in browser.
- Generate Markdown mirrors only when the user needs a portable text review pack; do not create both Markdown and HTML by default.
- Do not write both `workbook.json` and `workbook.confirmed.json` when they would be byte-for-byte identical. Prefer the confirmed JSON as the single workbook fact artifact.
- Treat `human-review-session.json`, preview workbooks, temporary server state, screenshots, and intermediate exports as disposable runtime artifacts. They may be skipped in normal runs and cleaned after approval unless the user asks to preserve audit evidence.
- Full audit mode may keep richer recall matrices and review packs, but ordinary fast-path cases should not materialize unused per-school surfaces or duplicate renderings.

When a human points out that an Excel cell's display format does not match historical-results conventions, treat that as a system-rule defect, not only a case-data defect. The orchestrator must not continue producing variants until the reusable format rule and verification gate have been updated or a `knowledge_update` proposal has been created.
