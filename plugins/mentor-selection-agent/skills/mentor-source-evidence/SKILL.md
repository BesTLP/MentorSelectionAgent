---
name: mentor-source-evidence
description: Use when extracting official university, faculty, program, mentor, tuition, scholarship, deadline, language, RP/SOP, and application-material evidence for mentor selection. Prevents AI summarization of official fields by requiring verbatim or normalized evidence labels.
---

# Mentor Source Evidence

This skill protects factual workbook fields from unsupported AI summaries.

It is an evidence-contract layer for `mentor-selection-workbook-cn`, not a replacement for it. The mature workbook skill should still perform or drive the official search and cell construction. This skill validates that the resulting cells have the right source URLs, excerpts, and content modes.

Official source evidence extraction requires the companion plugins declared by `mentor-selection-agent`: use `@browser-use` for official page/PDF navigation and page-level verification, and use `@superpowers` for systematic debugging and verification whenever evidence extraction fails or source fields conflict. If either plugin is missing and cannot be installed, block source extraction rather than replacing official-source evidence with search snippets or AI summaries.

## Evidence Modes

Every extracted fact must use exactly one `content_mode`:

- `verbatim`: copy official source wording into the output without summarizing or rewriting.
- `normalized_from_source`: extract official values and format them into the workbook's required structure.
- `reasoned_by_ai`: AI judgment based on cited evidence; never use this for official requirement text.

## Field Policy

Use `verbatim` for:

- RP/PR/SOP/PS word count and proposal instructions;
- application material instructions;
- Degree Requirements wording;
- official deadline descriptions;
- scholarship eligibility and award condition descriptions.

Use `normalized_from_source` for:

- IELTS and TOEFL totals and component scores;
- tuition amounts and year/mode labels;
- QS rankings;
- scholarship names, deadlines, and source links.

Use `reasoned_by_ai` only for:

- recommendation reasons;
- match and drift risk;
- review conclusions;
- requirement conflict explanations.

## Required Evidence Fields

For every workbook field, return:

- `field`;
- `content_mode`;
- `cell_value`;
- `source_url`;
- `source_excerpt`;
- `checked_at`;
- `confidence`.

For RP/PR/SOP/PS proposal evidence, also include `source_kind`. Prefer `rp_guidance`, `proposal_guidance`, `proposal_template`, `supporting_document(s)`, `how_to_apply`, `application_guidance`, or `application_materials`. Use `programme_page_fallback` only after checking deeper proposal/supporting-document routes; when using that fallback, record `source_search_path` and `fallback_risk`.

If the official source is missing, do not guess. Mark the item as a risk or block according to the orchestrator gate.

For `outputs.candidate_review_rows`, also preserve the mentor profile evidence as `mentor_homepage_url`. Prefer an official individual profile URL; use an official staff-directory entry when the school has no individual page, and use a user-provided page/PDF only when it is the available mentor evidence.

For selected candidates, `selection_evidence_fields` must point to current official web evidence (`http://` or `https://`). The total table is mandatory first recall evidence, but it is not the final evidence for selected rows. Local `knowledge/source-workbooks/总表` and `knowledge/historical-results` files must never be used as selected evidence; total-table citations belong in `recall_coverage.search_audit_rows` only.

When evidence is found on a branch campus, Shenzhen campus, offshore campus, affiliated institute, or similarly named but location-distinct school, preserve the official evidence and add a scope risk. The evidence is still useful for human review, but it does not prove the candidate belongs to the confirmed target campus.

When the input already contains `workbook_rows` or `workbook_rows_draft`, keep the row and cell structure intact and attach evidence items by field id. Do not collapse final workbook cells into prose summaries.

## Subagent Fragment Contract

When evidence is collected by a read-only research subagent, the primary return object must be `workbook_row_fragment`. Do not return only a long narrative report. Each fragment should include:

- school/program shared fields and official source URLs;
- `requirements_structured_payload` with IELTS, TOEFL, optional PTE, Degree Requirements, GRE/GMAT, and application-material link inputs for Pattern B;
- mentor fields, publication evidence, risks, shortfalls, and confidence;
- evidence items with the same `content_mode` rules as stage evidence.

The main controller converts `requirements_structured_payload` with `build_requirement_pattern_b`, merges `workbook_row_fragment` objects, and writes stage JSON. Subagents must not write stage JSON, confirmed JSON, human-review artifacts, or Excel files.
