---
name: mentor-selection-review
description: Use to hard-review mentor selection outputs against student needs, interdisciplinary boundaries, source accuracy, knowledge-base rules, and workbook field requirements.
---

# Mentor Selection Review

Review is a blocking quality gate, not a style pass.

The review must treat `mentor-selection-workbook-cn` as the core selection and workbook-cell authority. Review checks whether that skill's output satisfies the student requirements, interdisciplinary anchor, official evidence, and 13-column workbook rules; it does not replace the workbook skill with an independent selection standard.

There are two separate review scopes:

- candidate-pool readiness for human review;
- final workbook readiness for Excel generation.

If the candidate pool passes but final workbook cell evidence is still incomplete, return `passed` for selection review, advance to human review, and carry the missing workbook evidence as explicit blockers for `workbook_generation`. Do not stop before human review just because final Excel fields still need extraction.

## Hard Gates

For candidate-pool readiness, all four gates must pass:

- student requirement fit;
- final-list fit strength;
- background and department anchor does not drift;
- knowledge rules and candidate-level official source data are accurate;
- every mentor can be reviewed as an individual record without padding the count.
- `outputs.candidate_review_rows` contains only mentor-level records with real mentor names and school names. Programme routes, degree routes, and department-level placeholders must be moved to `outputs.recall_coverage.route_review_rows`.
- every user-provided mentor is visible in `outputs.candidate_review_rows`, de-duplicated with `provided_count` / `provided_urls`, has `mentor_homepage_url`, and has a review decision.
- every candidate row exposes `school_name_zh` and `school_name_en`; English-only school labels are not sufficient for human review.
- `outputs.recall_plan.required_surfaces_completed` is `true`; target count alone is never enough to pass candidate-pool readiness.
- `outputs.recall_plan.mentor_level_surfaces_completed` is `true`; programme pages and generic faculty pages alone are not enough. Borderline or rejected programme routes must be drilled down to individual mentor profiles before Review may accept a shortfall claim.
- In default `workflow_mode=fast_workbook`, target-school Review checks total-table-first recall and selected mentor-level official evidence; it must not require a full per-school surface matrix solely because `target_schools` is present.
- In `workflow_mode=full_audit`, or when a shortfall/blocker depends on exhaustive recall, Review must require `school_recall_policy=full_recall_before_quota_selection`, `quota_stop_policy=never_stop_at_quota_complete_required_surfaces`, and one completed `outputs.recall_coverage.school_recall_rows[]` entry for every target school.
- In full audit, each completed `outputs.recall_coverage.school_recall_rows[]` entry must list every same-school candidate in `candidate_ids_created`, and Review must require `outputs.recall_plan.required_surface_types` plus a complete per-school `surface_statuses` matrix.
- Candidate recall must use the approved total table first, then verify and expand with current official pages. Review must fail if `source_workbook_first` is missing/false, if `source_workbook_policy` is not `required_first_recall_reference`, if the first search audit group is not `surface_type=source_workbook`, or if total-table hits are not handled by candidate rows or hard rejection.
- Historical-results student sheets may be used only for plugin debugging/evaluation, not as the initial recall list or selected evidence.
- selected candidates match only `recall_plan.confirmed_user_terms` or `recall_plan.allowed_term_variants`; unconfirmed adjacent disciplines cannot be used as the main selection reason.
- selected candidates include `selection_reason`, `matched_user_terms`, `selection_evidence_fields`, `homepage_scope`, and `homepage_verified=true`.
- selected candidates do not use `homepage_scope=faculty_directory_page`; generic faculty pages are recall sources, not verified mentor homepages.
- selected candidates must cite current official web evidence in `selection_evidence_fields`; evidence from `knowledge/historical-results` or local files fails review.

For workbook readiness, every final workbook field must still have the required content mode and evidence binding before Excel generation.

When `outputs.workbook_rows` are present, review the actual cell values that will enter Excel. Do not review a separate prose summary while ignoring missing mentor homepage links, PR/RP/application materials, tuition, scholarship, or source URLs. Final workbook readiness must use `candidate_review_rows[].human_review_checked` as the human approval gate: checked candidates enter final generation, unchecked candidates remain in the review audit only and are considered human-rejected for final delivery. If `review_quota_requirements` is present and checked candidates do not satisfy a region, school, or total quota, record the shortfall and return to candidate supplementation for new candidates instead of filling the quota with unchecked rows or generating Excel.

Human rejection must not be conflated with fit rejection. If a selected candidate is unchecked after human review, preserve the original `review_decision=selected`, `fit_level`, `selection_reason`, `matched_user_terms`, and evidence fields, then set `human_review_status=human_rejected`. Only use `fit_level=low` or `review_decision=rejected` when the AI review itself found a requirement/evidence mismatch. If the human did not provide a rejection note, keep the row human-rejected with no stated reason rather than inventing one.

## Independent Review Subagent

Use a final review subagent for high-risk cases or before final delivery when route validity, recent publications, or discipline drift is uncertain. The review subagent is read-only: it reports findings and does not mutate candidate rows, stage JSON, confirmed JSON, HTML, Markdown, or Excel. The main controller decides whether to pass, retry, block, or request supplementation.

The review subagent must check:

- every selected mentor has current official evidence and a direct mentor homepage or mentor-anchored staff entry;
- the case route supports the requested degree level, including PhD/JSD/SJD where relevant;
- selected mentors have recent-publication evidence from the last three years when the case requires it;
- selected reasons match confirmed user terms and do not drift into excluded departments, patent-only topics, or unrelated technical backgrounds;
- no candidate was imported directly from historical-results sheets or added only to satisfy a count.

## Review Outcomes

- `passed`: candidate-pool hard gates pass and the case may move to human review.
- `needs_revision`: fixable within two selection retries.
- `blocked`: candidate pool is insufficient, evidence is missing, or the same hard gate fails after two retries.

## Fit Strength Rule

The final selected list must optimize for quality, not count completion.

- `high` fit candidates may pass if all other gates pass.
- `medium` fit candidates may be kept only in `outputs.candidate_review_rows`, `rejected_or_deferred`, `backup_candidates`, or human-facing risk notes. They must not appear in `passed_candidates` or `outputs.workbook_rows` unless a human explicitly approves a named exception after seeing the risk.
- `low` fit candidates must be rejected.
- If the target count cannot be reached without a `medium` or `low` fit candidate, return `needs_revision` and trigger candidate selection retry. If retry is exhausted, return `blocked`; do not pad the final list.
- Recommendation cells in workbook rows must not contain `中等匹配`, `低匹配`, `medium fit`, or `low fit`. Such language means the row is not final-list ready.

## Checks

- Verify `verbatim` fields are not AI summaries.
- Verify `normalized_from_source` fields preserve official values.
- Verify `reasoned_by_ai` fields cite student needs and evidence.
- Verify every final-list candidate is high fit, or has a named human-approved exception.
- Verify every user-provided mentor appears in `candidate_review_rows` even if not selected.
- Verify every selected `candidate_review_rows` item includes a direct official mentor profile, staff directory entry anchored to that mentor, publication profile, or user-provided mentor page/PDF in `mentor_homepage_url`.
- Verify selected rows explain why the mentor was chosen. Empty selected reasons, generic "good match" text, or reasons that cite only unconfirmed adjacent fields must fail Review.
- Verify that candidate readiness and shortfall claims include recall coverage across department pages, university-wide expert directories, full-time/joint/clinical affiliated staff categories, Chinese/English strict-scope keyword searches, and research postgraduate supervisor lists/PDFs.
- In full audit, verify same-school alternatives discovered during retry/supplemental recall are reflected in both `candidate_review_rows` and the matching `school_recall_rows[].candidate_ids_created`.
- In full audit, verify every target school covers all `required_surface_types` through `school_recall_rows[].surface_statuses`, and that `candidate_review_rows`, `school_recall_rows[].candidate_ids_created`, and `search_audit_rows[].candidate_ids_created` agree.
- Verify total-table recall happened before official web recall, including no-hit cases with searched file paths, terms, filters, and no-match reasons.
- Verify every `search_audit_rows.candidate_names_found` entry appears in `candidate_review_rows` or `hard_rejected_names`.
- Verify `needs_research` candidates do not pass into human review as a completed candidate pool.
- Verify that route-level rejected or deferred schools were not abandoned before mentor-level search. If a programme was rejected but has official faculty profiles that match the user's practice or research terms, those mentors must appear in `candidate_review_rows` with rejected/deferred reasons rather than being hidden behind a route summary.
- Verify branch-campus or location-distinct candidates are audit-visible with a scope decision instead of silently omitted or silently included.
- Verify rejected, deferred, or needs-research user-provided mentors include `non_selection_reason` and evidence references.
- Verify Codex human review output has checkboxes, and that `human_review_checked` is the only gate for final workbook inclusion.
- Verify human-review submission records `human_review_status` and optional `human_rejection_reason` without mutating AI `review_decision`, `fit_level`, `selection_reason`, `matched_user_terms`, or evidence.
- Verify post-review region/school quotas are still satisfied; if not, trigger candidate supplementation.
- Verify no candidate was added only to meet a count.
- Verify no candidate was imported directly from historical-results student sheets. If a historical workbook exposes a missing name during debugging, treat it as a plugin-evaluation failure and add the mentor only after total-table/current-official recall plus current official evidence independently supports the match.
- Verify every mentor can be reviewed as an individual record.
- Verify route or programme placeholders are not displayed in Candidate Review Rows as if they were mentors.
