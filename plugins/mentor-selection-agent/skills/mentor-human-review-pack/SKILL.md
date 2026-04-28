---
name: mentor-human-review-pack
description: Use after selection review passes to prepare one-mentor-at-a-time human review packages from confirmed JSON and evidence records.
---

# Mentor Human Review Pack

Human review should happen from `outputs.candidate_review_rows` only.

Do not generate a Human Review Pack from an incomplete `candidate_pool`. A candidate pool is incomplete when `status` is `needs_revision`/`blocked`, `outputs.recall_plan.required_surfaces_completed` is not `true`, or `outputs.recall_plan.mentor_level_surfaces_completed` is not `true`. For fixed target-school cases, it is also incomplete until every `outputs.recall_coverage.school_recall_rows[]` entry is complete. A preliminary one-mentor-per-school list is not human-review-ready. In that state, keep only the machine JSON/search audit as an intermediate artifact and continue official-source recall.

Generate human-review HTML by default. Markdown only when explicitly requested for portable text review or debugging. The human-facing review surface must render only `outputs.candidate_review_rows`, grouped by school. Each HTML row must expose checkbox inputs from `human_review_checked`; optional Markdown mirrors use task-list syntax (`- [x]` / `- [ ]`). Keep `outputs.recall_coverage.search_audit_rows`, evidence excerpts, and `outputs.workbook_rows` in JSON for machine validation and later workbook generation; do not print them into the human review surface.

Before opening the default HTML review, the main controller should run `validate-finalization-ready` on the same stage. This gate ensures selected mentors already have validated `outputs.workbook_rows`, so after the reviewer submits checkboxes the workflow can use `build-final-workbook-from-human-review` and avoid rebuilding Pattern B/application cells after approval. The default human-review timeout is 120 seconds: if no reviewer response arrives in that window, use the current checked boxes as approved and continue to final Excel.

Do not create a separate simplified mentor summary as the main review surface, and do not mix search audit, final Excel cells, or evidence dumps into the candidate review table.

Keep AI selection judgment and human review judgment as separate layers. Human review must write `human_review_status` (`pending`, `approved`, or `human_rejected`) and optional `human_rejection_reason`; it must not overwrite `review_decision`, `fit_level`, `selection_reason`, `matched_user_terms`, or evidence fields. An unchecked high-fit selected mentor remains high-fit in the audit trail, but is excluded from final delivery because `human_review_status=human_rejected`.

Every mentor explicitly found in the total table, official search, or user-provided inputs must appear in `candidate_review_rows` even when rejected, deferred, or still needing research. Every candidate audit row must include real `mentor_name`, `school`, `school_name_zh`, `school_name_en`, `candidate_source`, and `mentor_homepage_url` so the reviewer can open the profile directly and see the school in both Chinese and English. Programme routes, degree routes, school-level paths, and generic department placeholders belong in `recall_coverage.route_review_rows`, not in `candidate_review_rows`. If the row is `selected`, it must include `matched_user_terms`, `selection_reason`, `selection_evidence_fields`, `homepage_scope`, and `homepage_verified=true`; the reviewer must be able to see why the mentor was chosen without opening the final Excel. If the row is not `selected`, it must include `non_selection_reason` and evidence references. Duplicate provided links are shown once, with `provided_count` and `provided_urls` preserved.

## Output

Render one table per school. The section heading must use Chinese and English names in the form `中文名 / English Name`; do not repeat a `School` column inside the table. Within each school table, order rows as `入选`, then `次级候选`, then `直接拒绝`, then `待深查`. Candidates with missing school values go under `未标明学校` and appear after named schools.

For each `candidate_review_rows` item, present one compact row with:

- review checkbox: checked rows enter final workbook generation; unchecked rows stay visible in candidate review but are excluded from final Excel;
- human review status: `待人审`, `人审通过`, or `人审拒绝`;
- candidate type: `入选` for `selected`, `次级候选` for `deferred`, `直接拒绝` for `rejected`, `待深查` for `needs_research`;
- mentor name;
- mentor homepage hyperlink plus the raw URL string in the same cell;
- fit level;
- matched user terms;
- selected reason or non-selection reason;
- human rejection reason when present; if a selected row is unchecked and no reason was supplied, display `人审未勾选，未填写具体拒绝理由`;
- compact evidence hyperlinks plus the raw URL strings in the same cell;
- source label, such as `总表召回待官网核验`, `官网`, `总表召回+官网核验`, or `用户指定`.

Do not print `homepage_scope`, `provided_count`, raw evidence field ids, content modes, confidence labels, search audit rows, or workbook cells into the human-facing review artifact unless a user explicitly asks for a debug/audit artifact.

Do not render human-review URLs as hyperlink labels only. Every Markdown/HTML link must be followed by the exact raw URL text in the same cell, for example `[导师主页](https://example.edu/mentor)<br>https://example.edu/mentor`.

The HTML review artifact must contain the same candidate rows, checkbox inputs, per-row human rejection reason textareas, a `researchRouteAdjustment` textarea for adjusted re-search routes, and a `submitHumanReview` button. Submission payloads must contain `checked_candidate_ids`, `research_route_adjustment`, and `candidate_review_notes`, then be applied back to `candidate_review_rows[].human_review_checked`, `candidate_review_rows[].human_review_status`, and optional `candidate_review_rows[].human_rejection_reason`. For true one-click write-back inside Codex, use `open-human-review`: it starts a local review server with the current Python interpreter, chooses an available port, writes a session JSON, and returns a localhost URL. Then open that URL with `@browser-use`. Static `file://` HTML preview is allowed only as a fallback and may download `human-review-submission.json` instead of writing back directly.

The review pack is for candidate decision-making only. The confirmed JSON remains the single fact source for workbook generation. Final formal Excel must use checked `workbook_rows` only; a row can be `review_decision=selected` but `human_review_checked=false`, in which case it is treated as human-rejected for final delivery and excluded from final Excel. Do not use unchecked selected rows to satisfy quotas automatically. If `review_quota_requirements` show a region, school, or total shortfall after human review, record `human_review_quota_shortfalls` and return to candidate supplementation for new candidates instead of generating a padded final workbook.

If a cell needed by the final workbook has no official evidence yet, keep the cell visible and mark it as `待补证据/不可生成Excel` in the JSON and review pack. Do not leave it blank and do not replace it with AI prose.
