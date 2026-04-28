---
name: mentor-selection-workbook-cn
description: Use when the user needs a Chinese counselor-facing graduate supervisor screening workbook or 择导 Excel in the latest grouped 13-column template, especially when the deliverable must use 2026 QS rank or NA, bilingual school names in historical-results order with Chinese full name then official English full name on separate lines, merged shared cells for same-school same-program multi-mentor groups, strict IELTS/TOEFL/Degree requirement blocks, structured tuition with official fee source URLs, mentor cells with gender inference, copied/summarized research interests, recent verified articles/books, repeated school headers, and final comparison against the latest template asset before delivery.
---

# Mentor Selection Workbook CN

## Overview

Use this skill when the deliverable is a Chinese counselor-facing 择导 workbook rather than a generic mentor list. Apply it when the user needs officially sourced programs, supervisors, tuition, and scholarship information exported into the latest grouped template with stable Chinese formatting.

## Plugin Role

When this skill is installed inside `mentor-selection-agent`, treat it as the core execution engine for official search, mentor selection, 13-column cell construction, and final workbook generation. Other plugin skills may add requirement confirmation, evidence contracts, review gates, human review packaging, retries, and knowledge updates, but they must not fork or replace this skill's workbook and cell-level rules.

When used through `mentor-selection-agent`, first verify the required companion plugins: `@browser-use` for official-page browsing and source verification, and `@superpowers` for planning, TDD/debugging, and completion verification. If either dependency is unavailable and best-effort installation fails, stop and report the missing plugin instead of continuing with a weaker workflow.

When used through `mentor-selection-agent`, final workbook generation must respect human review checkbox state. Only candidates with `candidate_review_rows[].human_review_checked=true` may enter the final Excel. If a selected candidate is unchecked, keep it in the review audit but exclude it from the workbook. If checked candidates do not satisfy region/school quotas in `review_quota_requirements`, stop and request candidate supplementation.

## Workflow

1. Read the case brief and collect the intake year, target countries, target schools, discipline keywords, funding requirement, exclusions, and whether the case is PhD or taught postgraduate. If the brief does not explicitly state the application level or degree type, default to PhD supervisor screening and record the default instead of blocking.
2. Treat internal service fields such as coordinator name, settlement type, and target mentor count as internal-only unless the user explicitly asks to include them in a working file.
3. Research with official university, faculty, tuition, funding, and QS sources first; do not use education-agent/intermediary websites as evidence.
4. For mentor recall, search the approved total table under `knowledge/source-workbooks/总表` first, then expand with current official sources. The total table may directly seed candidate search, but selected rows still require current official-source verification. Do not import mentor names, programme routes, or selection decisions directly from `knowledge/historical-results`; student result sheets are only plugin debugging/evaluation fixtures.
5. Prefer the tuition cycle matching the student's entry year. If `2027/28` is not published, use the latest official published cycle: prefer `2026/27`; if `2026/27` is also unavailable, fall back to `2025/26` or equivalent live cycle and state the real year clearly.
6. If a deeper research skill is available, use it to build structured case data first; then format the final workbook with this skill's workbook rules and template asset.
7. Build the workbook by following [references/workbook-format.md](./references/workbook-format.md) and visually matching [assets/latest-template.xlsx](./assets/latest-template.xlsx), which is based on `UK_2027Fall_PhD_stage_performance_supervisors_文章作品修订版.xlsx`.
8. Before producing the final answer, compare the generated workbook against [assets/latest-template.xlsx](./assets/latest-template.xlsx), [references/workbook-format.md](./references/workbook-format.md), and, during plugin debugging/evaluation, the closest matching historical student result in `knowledge/historical-results/2026.1`. Adjust the workbook until the final deliverable matches the latest template's structure, row grouping, formatting, merged-cell layout, latest mentor-cell content rules, and historical-results content conventions. This comparison is for format QA only, not for selecting mentors.
9. Verify the final workbook before delivery: grouped headers, 13 columns, bilingual school names, same-school same-program shared-cell merges, 2026 QS rank numbers sorted ascending with `NA` last, standardized requirements, structured tuition with official fee source only, mentor cells that follow the latest gender/research-interest/recent-article format, centered/wrapped cells, visible source URLs where required, and no Excel hyperlink formulas.
10. If the user asks to revise an existing mentor workbook instead of generating from scratch, preserve the current latest-template structure by default, replace only the requested school/mentor rows unless told otherwise, avoid reusing mentors from the prior workbook when the user requests non-overlap, and remove any user-specified visible text (for example `QS来源`) from the updated workbook.
11. If the user provides a preferred-school list plus broader acceptable regions or fallback wording (for example `港大 港中文 澳门大学 台湾都可以`), treat the named schools as priority candidates rather than a hard whitelist. Final school selection should still optimize for official research fit, funding availability, and stated exclusions.
12. If the brief says funding or scholarship is mandatory, treat it as a hard filter: do not keep a school/program in the final workbook unless at least one official scholarship or funded doctoral route for the target applicant profile is confirmed.
13. If human review points out a workbook content-format mismatch, pause regeneration, update this skill's workbook contract and CLI content gates first, then regenerate the human-review JSON/Markdown/Excel from the same `outputs.workbook_rows`. Do not treat one-off manual edits as sufficient.
14. Default mentor recall is `recall_plan.workflow_mode=fast_workbook`: search the approved total table first, verify selected mentors with current official sources, and build workbook rows directly. Do not build a complete per-school surface matrix for ordinary cases unless the user asks for full audit, the candidate pool is insufficient, or Review explicitly requests exhaustive recall.
15. Use `workflow_mode=full_audit` only when exhaustive target-school coverage is needed. In that mode, search target programme pages, faculty-by-area pages, university-wide people/expert directories, accepted cross-faculty secondary directions, Chinese and English keywords, research postgraduate supervisor lists/PDFs, Google Scholar, ResearchGate, and official publication pages before declaring candidate shortfall.
16. Preserve recall audit data for the plugin wrapper: `recall_plan.source_workbook_first=true`, `recall_plan.source_workbook_policy=required_first_recall_reference`, `recall_coverage.search_audit_rows` with source-workbook rows first, and `candidate_source` on each candidate row. The final workbook may only use approved `workbook_rows`; the human-review Markdown should show only compact school-grouped `candidate_review_rows`, while full recall audit data stays in JSON.

## Required Inputs

Use [references/brief-checklist.md](./references/brief-checklist.md) as the default intake checklist. At minimum, confirm:

- application cycle and degree type; if degree type is not stated, default to PhD supervisor screening;
- target countries and schools;
- subject keywords and interdisciplinary tolerance;
- scholarship or full-funding requirement;
- exclusions or school/location constraints;
- whether the user wants a template-aligned workbook only, or workbook plus deeper mentor review.

## Output Rules

Follow these defaults unless the user explicitly asks for a different workbook style:

- Keep one visible worksheet only.
- Keep the 13 canonical columns in the same order as the template.
- Repeat a full header row before each school/program group.
- If revising an existing workbook, keep the existing number of school groups and mentor rows unless the user explicitly asks to expand or shrink the list.
- If one school/program group has multiple mentors, merge shared school/program cells vertically across those mentor rows and list each mentor on a separate row.
- Merge these shared columns across same-school same-program multi-mentor rows: school name, QS rank, deadline, programme name, programme link, requirements, RP/SOP/PS wording, tuition, and scholarship.
- Keep mentor-specific columns unmerged and populated by row: research direction, recommendation, email, and homepage link.
- In each `导师研究方向（论文）` cell, write the mentor block in this order: `导师姓名：<官网姓名原文>`, `性别：男/女/未明确`, `职称：<官网英文职称原文>`, one blank line, `*注：建议学生主要关注该导师：...`, one blank line, `文章：`, one blank line, then up to 2 recent article lines in unified citation format. Use `无` only with explicit no-publication evidence.
- In the school-name column, write the Chinese full institution name first and the official English full institution name second, on separate lines. Remove college, department, programme, ranking commentary, and explanatory notes from that cell.
- Write `2026QS综合排名` as a concise number or `NA` only.
- Sort school/program groups by 2026 QS World University Ranking number ascending; place all `NA` groups after ranked schools.
- Format `申请要求及材料` in the historical-results delivery style. Pattern B detailed IELTS/TOEFL blocks are the default for normal delivery: `1.雅思：...`, `2.托福：...`, optional `3.PTE：...`, followed by degree/materials blocks. Pattern A compact `1.语言要求：...` is allowed only when the official source truly does not publish separable IELTS/TOEFL/PTE requirements; the cell must make that fallback explicit (for example `官网未明确列出可拆分语言考试分项要求`). Put the visible source URL directly after the language block or each item; never place one shared source link only at the bottom of the cell.
- For US Law J.S.D./S.J.D. rows, use the closest historical-results format from `美国-法律-田潇雨-sue-4.22.xlsx`: `1、雅思（IELTS）`, `2、托福（TOEFL）`, `3、学位和成绩要求（Degree Requirements）`, `4、GRE & GMAT`, `5、申请材料链接`. Do not collapse these rows into a compact `1.语言要求` block unless no separable IELTS/TOEFL/PTE requirements are published.
- Copy official application requirement and material wording wherever available. Do not replace deadline, application-material, degree, GRE/GMAT, or RP/proposal requirements with AI summaries.
- For IELTS/TOEFL missing score components, write `无`; always keep the `托福总分 from 21 January 2026` line and fill it with `无` values if no official 2026 TOEFL version is published.
- Copy the Degree Requirements block from official English source text; do not translate it into Chinese.
- Write `4、GRE & GMAT` as `不需要` unless the user explicitly asks otherwise.
- For `导师姓名：`, copy the mentor name exactly as shown on the official page. Do not add or retain `Dr.`, `Professor`, `Prof.`, or translated honorifics unless they are part of the official name string itself.
- For `性别：`, write only `男`, `女`, or `未明确`. Use explicit official text first. If no explicit text is available, infer from the official homepage/CV/profile photo and bind a `gender_*_photo_inference` evidence item; use `未明确` only when no usable official photo or reliable visual signal exists.
- For `职称：`, copy the exact English title shown on the official page, such as `Professor`, `Associate Professor`, `Assistant Professor`, `Lecturer`, or `Senior Lecturer`. Do not translate, shorten, or normalize it.
- For `*注：建议学生主要关注该导师：...`, first copy the original wording from `Research Interests`, `Research Areas`, `Profile`, or `Research` sections on the official mentor page. If no explicit list exists, write a concise 3-5 keyword summary based only on verified page content and do not expand beyond what is stated.
- For `文章：`, use sources in this priority order when available: Google Scholar, ResearchGate, then official university `Publications` / `Research Outputs` / `Research` pages.
- Prefer recent article entries from the last 3 years; if needed, relax to at most 5 years.
- Prefer journal articles, research articles, and peer-reviewed articles. If none are available within the allowed time range, conference abstracts, book reviews, and editorials are acceptable. If no qualifying item exists, write `无` only with explicit evidence that Google Scholar, ResearchGate, and official publication/research-output pages were checked.
- Keep `文章：` to 2 entries only by default and do not exceed 2 unless the user explicitly asks for more.
- Write article lines in a unified citation style: `Author, A. A. (Year). Title of article. Journal Name, Volume(Issue), pages. DOI (如有)`.
- If no qualifying recent content exists, write `无` under `文章：` only with explicit no-publication evidence.
- Do not add `来源链接：` lines inside the mentor cell unless the user explicitly asks for them. This latest mentor-cell content rule overrides older mentor-cell wording in legacy template assets while keeping the workbook layout unchanged.
- Format tuition in the closest historical-results display style for that region/programme: official year/cycle and fee wording, original currency, RMB conversion, then the official tuition URL. If the target cycle is unavailable, use the latest official published amount in priority order (`2026/27`, then `2025/26`) and label that cycle in the cell. Do not add analysis labels such as `1.学费金额` or `费用来源：` unless the matched historical template uses them.
- Do not include exchange-rate source URLs or RMB-conversion source notes in the tuition cell unless the user explicitly requests them.
- Write program links and homepage URLs as visible plain text, not clickable Excel hyperlinks.
- For deadline cells, start with `仅供参考`, then copied official deadline/rolling wording, then the visible official URL on its own line. Keep structured source metadata in JSON evidence rather than adding extra display labels unless the historical sample uses them.
- For RP/SOP/PS wording cells, copy the official wording and place the visible official URL directly after it. Prefer deep proposal/supporting-document/how-to-apply sources over the programme overview page. Evidence must include `source_kind`; use `programme_page_fallback` only with a recorded `source_search_path` and fallback risk.
- Format scholarship cells with `仅供参考`, then each relevant PhD scholarship/funding name, DDL or rolling/no-separate-application wording, and URL. Keep eligibility, award conditions, and manual-application explanations in JSON evidence/risk notes rather than visible Excel cells unless the user explicitly asks for them.
- For the standardized requirements block, use visible `来源链接：<URL>` lines inside each relevant block instead of hidden comments.
- Center all cells horizontally and vertically, and enable text wrapping so each information block is line-broken clearly.
- Keep a final note row stating the collection date and that official pages may change.
- Treat [assets/latest-template.xlsx](./assets/latest-template.xlsx) as the required final-format baseline. Before the final user-facing response, compare the output workbook against it and correct any differences in headers, group layout, shared-cell merges, rank ordering, alignment, wrapping, borders, link style, requirements format, tuition format, latest mentor-cell content rules, and footer style.

## Common Mistakes

- Writing explanatory prose into the rank cell instead of a number or `NA`.
- Leaving source URLs only in comments instead of visible cell text.
- Using `HYPERLINK()` formulas, `mailto:` links, or Excel clickable links.
- Repeating or blanking school/program shared fields across same-school same-program multi-mentor rows instead of vertically merging them.
- Leaving college, school, department, programme name, or explanatory text in the school-name cell.
- Omitting either the Chinese full institution name or the official English full institution name in the school-name cell, or putting English before Chinese when the historical-results format expects Chinese first.
- Sorting by intake priority instead of 2026 QS rank when the user requests standardized output.
- Omitting the strict IELTS/TOEFL/Degree/GRE/Application-link requirement block structure.
- Translating the Degree Requirements block instead of preserving official English wording.
- Writing vague tuition text without year, study mode, `Per Year`/`Per Semester`, original currency amount, RMB conversion, and visible official fee source.
- Keeping exchange-rate source URLs or RMB-conversion source notes in the tuition cell when the user only asked for the official tuition source.
- Omitting `导师姓名：` / `性别：` / `职称：` lines from the mentor cell.
- Writing a mentor name with added honorifics instead of copying the official page name exactly.
- Writing anything other than `男` / `女` / `未明确` in the gender line.
- Leaving `性别：未明确` when the official page/CV has a usable profile photo and the user has requested photo-based inference.
- Translating or simplifying the official English title instead of copying it exactly.
- Rewriting research interests freely when the mentor homepage already contains usable original wording.
- Expanding a summary beyond 3-5 keywords when no explicit research-interest list exists.
- Using unsupported article sources instead of Google Scholar, ResearchGate, or official university `Publication` / `Research` pages.
- Keeping article entries older than 5 years when newer qualifying content exists.
- Listing more than 2 articles without a user request.
- Leaving the `文章：` block blank instead of writing `无` when no qualifying recent item exists.
- Copying the legacy `文章 / 作品 + 来源链接` block into future mentor cells after the latest mentor-cell standard changed.
- Guessing unpublished tuition, scholarship, or deadline data instead of labeling it as not yet published.
- Importing mentor names or programme routes directly from historical-results student sheets instead of using the total table/current official sources and verifying selected rows on current official pages.
- Rebuilding the whole workbook when the user only asked to replace one school/mentor or remove one visible text pattern from the existing file.
- Reusing a mentor from the prior workbook when the user explicitly asked for non-overlapping replacements.
- Returning a final workbook without first comparing it to the latest template asset and adjusting mismatches.

## Resources

- [references/workbook-format.md](./references/workbook-format.md): exact workbook structure and formatting rules.
- [references/brief-checklist.md](./references/brief-checklist.md): reusable intake checklist for new mentor-screening cases.
- [assets/latest-template.xlsx](./assets/latest-template.xlsx): current best workbook template example.
