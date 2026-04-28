---
name: mentor-candidate-selection
description: Use to select mentor and program candidates after confirmed requirement analysis, using internal total tables as recall sources and official pages as final evidence.
---

# Mentor Candidate Selection

This skill is a governance wrapper around `mentor-selection-workbook-cn`.

Use `mentor-selection-workbook-cn` as the actual selection engine for official search, mentor selection, draft workbook-cell construction, and cell-level constraints. Do not create a parallel candidate-selection prompt that bypasses the mature workbook skill.

Before candidate recall or official-source search, verify the required companion plugins with `check-plugin-dependencies`. Use `@browser-use` as the default browser surface for official site navigation and mentor-page verification, and use `@superpowers` as the default workflow discipline layer. If either plugin is missing and best-effort auto-install fails, return `blocked` instead of continuing with a weaker search process.

Select more candidates than the final target, then let review converge the list.

## Inputs

- Confirmed `requirement_analysis` JSON.
- `mentor-selection-workbook-cn` instructions, especially its workflow, output rules, funding hard filter, and latest 13-column template rules.
- Official university, faculty, supervisor, programme, people-search, and publication sources for the current case.
- Internal total tables under `knowledge/source-workbooks/总表`. These are approved candidate recall/reference assets, but do not open every regional total table for a broad full scan by default.
- Generated mentor-management index under `knowledge/mentor-management/_index.json` plus the browsable `knowledge/mentor-management/_index.xlsx`. This is the first lookup surface for total-table recall. Search it first, then open only the matched `导师表.xlsx` management copy or original `source_path`/`source_row` recorded by the index. If the index is missing or stale, run `build-mentor-management` before candidate recall. Every selected candidate still needs current official-source verification before human review or workbook generation.
- Historical student outcomes under `knowledge/historical-results/2026.1`, only as plugin debugging, regression testing, and manual error-analysis material. Historical student sheets must not be used as a production candidate source.
- Generated student-management copies under `knowledge/student-management` inherit the same debug/evaluation-only restriction as the historical source workbooks.
- Official source evidence produced or validated with `mentor-source-evidence`.

## Rules

- Build the candidate pool from the current student's confirmed requirements by checking the internal total tables first, then expanding with current official surfaces. The total tables may seed candidate names and programme leads, but official pages remain the final evidence authority.
- When the confirmed or defaulted degree type is PhD, screen PhD/research-supervision routes first. Do not select taught LLM-only routes unless a human explicitly changes the degree level or approves that route as an exception.
- If optional student data or blacklist fields are `not_provided` / `none_stated`, do not treat that as a shortfall. Screen against the confirmed research topic, degree default, geography, school scope, exclusion boundaries, and publication-recency rule.
- Total-table recall is mandatory and first, but it must be index-first. Run `search-mentor-management-index` against `knowledge/mentor-management/_index.json` before opening regional source workbooks. Set `outputs.recall_plan.source_workbook_first=true`, `outputs.recall_plan.source_workbook_policy=required_first_recall_reference`, and record `source_workbook_index_first=true`. The first group in `outputs.recall_coverage.search_audit_rows` must have `surface_type=source_workbook` and record the index path, searched terms, filters, candidate hits, matched management workbook paths, original `source_path`/`source_row`, hard rejections, and no-match reasons when applicable.
- Use the index in a memory-safe way. Do not print `knowledge/mentor-management/_index.json`, `search_text`, `mentor_text`, or full workbook rows into chat/terminal output. Use `search-mentor-management-index --match any --limit 10/20 --json` for exploratory recall, then open only the matched management workbook path, `source_path`/`source_row`, or official URL needed for the current candidate. Use full payload output only for one known record during debugging.
- Every total-table hit must be handled. Put each hit in `candidate_review_rows` unless it violates a confirmed hard constraint; hard-constraint exclusions must appear in `hard_rejected_names` or as rejected candidate rows with evidence-backed reasons.
- Do not copy candidate names, programmes, or routes from `knowledge/historical-results` into the candidate pool. Student result sheets are debugging/evaluation fixtures for improving the plugin, not production recall inputs.
- `mentor-selection-workbook-cn` is the core execution surface. Use it to research official pages, screen mentors, and construct candidate rows in the workbook format.
- A candidate copied from the total table still needs to be found on current official pages before it appears in final selected `candidate_review_rows`.
- Never fill the target count with weak candidates. If strict gates leave too few candidates, return `blocked`.
- For interdisciplinary cases, keep the student's background anchor visible in every recommendation.
- Do not choose a program merely because it contains the cross-field keyword.
- Search breadth means all relevant sources and faculty surfaces within the confirmed user scope; it does not mean expanding the subject area. If the user names a subject or research direction, use only that term and equivalent translations, abbreviations, spelling variants, and official naming variants unless a human confirms expansion.
- Do not stop searching just because the target count has been reached. Complete the required recall surfaces first, then let Review converge the larger candidate pool.
- When the case names specific target schools, a per-school quota is only the final selection target. It is not a search stop condition. Fully search each listed school first, keep all plausible mentor-level candidates in `candidate_review_rows`, and only then select the strongest row(s) per school.
- After human review, unchecked rows are not fallback inventory. Treat unchecked previously selected candidates as human rejected for final delivery; if school, region, or total quotas are short, supplement with new candidates rather than reusing unchecked rows to satisfy the quota. Do not downgrade those rows' AI fit or erase their original selection reason: preserve `review_decision`, `fit_level`, `selection_reason`, `matched_user_terms`, and evidence, then add `human_review_status=human_rejected` and optional `human_rejection_reason`.
- Set `outputs.recall_plan.workflow_mode=fast_workbook` by default. In this mode, target-school cases may proceed after total-table-first recall, selected mentor-level official verification, and workbook-row evidence are complete; do not spend time building a full per-school surface matrix unless it is needed for a shortfall or requested by the user.
- Use `outputs.recall_plan.workflow_mode=full_audit` when the user asks for exhaustive audit, when a candidate shortfall/blocker must be justified, or when review explicitly requests a complete target-school sweep. In full audit, set `school_recall_policy=full_recall_before_quota_selection`, `quota_stop_policy=never_stop_at_quota_complete_required_surfaces`, `required_surface_types`, and `recall_coverage.school_recall_rows[]`.
- In full audit, each `school_recall_rows[].surface_statuses[]` item must include `surface_type`, `status`, `search_audit_row_ids`, and `candidate_ids_created`. If a surface finds no additional mentor, use `status=no_match` and write a concrete `no_match_reason`; do not leave the surface implicit.
- In full audit, `outputs.recall_coverage.school_recall_rows[].candidate_ids_created` must include every `candidate_review_rows[].candidate_id` for that school, including same-school alternatives added during retry/supplemental recall.
- Produce `outputs.recall_plan` before candidate review with `confirmed_user_terms`, `allowed_term_variants`, `required_surfaces`, `required_surfaces_completed`, and `mentor_level_surfaces_completed`. `allowed_term_variants` must contain strict equivalents only, not adjacent disciplines.
- Programme pages, department pages, and generic faculty directories are recall entrances, not final candidate records. Do not reject or select a school only at route/programme level if the programme is still plausibly within scope; first drill down to individual mentor profiles or mentor-anchored staff entries and expose those people in `candidate_review_rows`.
- If a programme is ultimately rejected for degree type, graduation mode, location, or theory/practice mismatch, record the route decision in `recall_coverage`, but still include any strong individual mentor discoveries in `candidate_review_rows` as rejected/deferred with evidence. This keeps human review able to see strong people who were excluded by route-level gates.
- For film, design, education, music, clinical, medical, and other practice-heavy domains, search the programme faculty plus adjacent official faculty-by-area surfaces inside the same school/college when the user's confirmed directions name practice roles. Example: a USC MA+P PhD brief that also names producing/directing/screenwriting must search MA+P PhD advisors and SCA production/writing/producing faculty pages before claiming mentor-level recall is complete.
- Do not stop after total-table hits reach the target count. After total-table recall, continue official website recall across the required surfaces and let Review converge the larger pool.
- Set `outputs.recall_plan.historical_results_policy` to `debug_eval_only` when historical student result files are consulted. Never set historical files as a recall source.
- Carry every user-provided mentor URL or name into the candidate pool with `mentor_homepage_url` and `seeded_by_user: true`. Duplicate user inputs should display once but preserve `provided_count` and `provided_urls`.
- Every row in `outputs.candidate_review_rows` must be a mentor-level record with a real `mentor_name`, `school`, `school_name_zh`, `school_name_en`, and `mentor_homepage_url`. Do not use programme routes such as "UCLA Cinema & Media Studies PhD route" or "Chapman graduate programmes" as candidate rows. Put route/programme audit records under `outputs.recall_coverage.route_review_rows`.
- Prefer the official mentor profile page; if no individual profile exists, use an official staff-directory entry that is directly anchored to that mentor. Generic faculty directory pages are recall sources only and must not be used as `mentor_homepage_url` for selected candidates.
- For every selected candidate, include `matched_user_terms`, `selection_reason`, `selection_evidence_fields`, `homepage_scope`, and `homepage_verified=true`. The selection reason must explain why this mentor was chosen against the confirmed user terms and must cite official evidence.
- If a user-provided mentor is not selected, keep that mentor in the human-review candidate audit with `review_decision`, `non_selection_reason`, and evidence. Do not hide the mentor just because the final list is stronger.
- If `mentor-selection-workbook-cn` has produced draft rows, preserve those rows as structured JSON rather than simplifying them into a mentor-only summary.

## Read-only Subagent Dispatch

For ordinary fixed-school cases, the main controller should independently decide whether to dispatch 2-4 read-only research subagents after requirement confirmation. Do not ask the user whether to enable subagents; use them directly when schools, regions, or evidence fields can be checked in parallel. Split by school group when candidate recall is the bottleneck, and split by evidence field only when requirement extraction is the bottleneck. Research subagents must not write stage JSON, confirmed JSON, human-review artifacts, or Excel files; the main controller merges their findings into `candidate_review_rows`, `recall_coverage`, evidence records, and `workbook_rows`.

For daily batches, default to serial heavy candidate selection even when subagents are available. Do not start multiple student-level research tasks in parallel. If subagents are used inside one student case, keep the scope small, avoid large index dumps, and stop dispatching immediately after memory pressure, missing agent registration, browser instability, or unusually large outputs.

Default subagent model is `gpt-5.5`. The main controller may choose the reasoning effort per dispatch based on evidence difficulty and review risk.

Each school-group subagent must stay inside its assigned schools and return structured findings with:

- official links for mentor profiles, programme/research-degree routes, publications, and requirement pages;
- PhD/JSD/SJD route support, including any uncertainty or route-level blocker;
- matched user terms and the exact direction-fit reason for each viable mentor;
- recent-publication evidence from the last three years, with title/year/source URL when available;
- review recommendation for each mentor: selected, deferred, rejected, or needs_research;
- non-selection reason, evidence gap, shortfall, and confidence when the school does not yield enough qualified mentors.

Subagent primary output must be a `workbook_row_fragment`, not a long research memo. The fragment must include school/program shared fields, `requirements_structured_payload` for Pattern B construction, mentor fields, evidence items, risks, shortfalls, and confidence. Main controller merges these fragments into `candidate_review_rows`, final `workbook_rows`, and stage evidence; subagents must not write stage JSON or Excel files.

Subagent outputs are recall evidence, not final delivery facts. They may use historical-results sheets only as debugging or format comparison material, never as production recall inputs or selected evidence. If subagents disagree or return weak evidence, keep the row as `needs_research` or return a shortfall; do not pad the target count with medium/low fit candidates.

## Recall Coverage Rules

Do not treat the target department staff page as the complete candidate universe. For every confirmed primary or secondary direction, run recall across all of these surfaces before declaring a shortfall or passing the candidate pool:

- target programme and department pages;
- faculty-by-area and staff-directory pages, including full-time, joint appointment, clinical, hospital-affiliated, adjunct, or supervisor-list categories when relevant to the confirmed scope;
- university-wide expert directory or people search;
- cross-faculty pages when the student accepted that direction as a secondary route, such as Education faculty for music education;
- Chinese and English searches using only the confirmed user terms and equivalent variants;
- research postgraduate supervisor lists, including PDFs or appendices;
- Google Scholar / ResearchGate / official publication pages for candidate verification.

Set `mentor_level_surfaces_completed=true` only after the viable and borderline programme routes have been drilled down to mentor-level pages. If you only checked programme pages or generic faculty directories, set it to `false`, return `needs_revision` or `blocked`, and document the missing mentor-level surfaces in `recall_coverage`.

For cases with a fixed target-school list in `fast_workbook` mode, keep the audit light: record source-workbook-first recall, official profile/programme evidence for selected candidates, and any rejected hard constraints. For `full_audit` mode, also maintain `recall_coverage.school_recall_rows`; each target school must have its own completed row before `passed` or `waiting_human`.

For fixed target-school cases in `full_audit`, `required_surfaces_completed=true` means every required surface in `recall_plan.required_surface_types` has a corresponding `surface_statuses` entry and one or more `search_audit_rows`. The audit row must use the specific surface type, not `official_surface`. If a channel has no candidates, record the exact URL/query and no-match reason.

If a strong candidate is found on a branch campus, joint institute, Shenzhen campus, offshore campus, or similarly named but location-distinct school, keep the person in `candidate_review_rows` with a clear scope decision. Do not include that candidate in final `selected_candidate_ids` or `workbook_rows` unless the confirmed requirement explicitly includes that campus or a human approves the expansion.

Before returning `blocked` for candidate shortfall, add a `recall_coverage` note or risk item listing which recall surfaces were checked and which yielded no qualified candidates.

## Output

Return `candidate_selection` JSON with candidates, rejected candidates, reasons, evidence links, risks, `outputs.recall_plan`, and, when available, `outputs.candidate_review_rows` plus `outputs.workbook_rows_draft` using the final 13-column shape from `mentor-selection-workbook-cn`. Keep each mentor as a separate item so human review can happen one mentor at a time. Candidate audit rows must expose `mentor_name`, `mentor_homepage_url`, `school`, `school_name_zh`, `school_name_en`, `review_decision`, `fit_level`, `matched_user_terms`, `selection_reason` for selected rows, and evidence references so the human reviewer can understand and open the profile directly. Selected candidate evidence must come from current official URLs, not local historical-results files.
