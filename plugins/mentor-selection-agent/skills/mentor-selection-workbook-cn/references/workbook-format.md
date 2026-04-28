# Workbook Format

Use this file when building or checking the final Chinese counselor-facing mentor workbook.

## Canonical Sheet Shape

- Keep exactly one visible worksheet.
- Keep exactly 13 main columns.
- Do not add helper sheets.
- Do not add visible source-link columns.

## Canonical Column Order

1. 学校名称（中英文）
2. 2026QS综合排名
3. 申请截止日期
4. 专业名称（中英文）
5. 专业链接
6. 申请要求及材料
7. RP字数要求
8. 导师研究方向（论文）
9. 推荐理由
10. 导师邮箱
11. 导师官网链接
12. 学费
13. 奖学金项目

## Grouped Row Logic

- Repeat the full header row before each school/program group.
- If revising an existing workbook, preserve the current group count and row count by default. Replace only the requested school/program or mentor rows unless the user explicitly asks for a broader rebuild.
- If one school/program group has one mentor, keep shared school/program fields in that mentor row.
- If one school/program group has multiple mentors, merge shared school/program fields vertically across all mentor rows in that group:
  - 学校名称（中英文）
  - 2026QS综合排名
  - 申请截止日期
  - 专业名称（中英文）
  - 专业链接
  - 申请要求及材料
  - RP字数要求
  - 学费
  - 奖学金项目
- Mentor-specific columns should remain unmerged and populated separately on each mentor row:
  - 导师研究方向（论文）
  - 推荐理由
  - 导师邮箱
  - 导师官网链接

## Content Rules

### Rank

- Use `2026QS综合排名` as the header by default.
- Write only a number or `NA` in the rank cell.
- Do not write ranking commentary in the rank cell.
- Use the QS World University Rankings 2026 overall ranking only.
- Sort groups by rank number ascending; put `NA` groups after all ranked schools.
- If the institution has only subject ranking and no relevant QS world-university ranking for this use case, write `NA`.

### School Name

- Write the Chinese full institution name first and the official English full institution name second, on separate lines.
- Put no college/school/department name, programme name, campus, subject ranking, or explanatory notes in this cell.
- Examples: `伦敦大学学院\nUniversity College London`, `利兹大学\nUniversity of Leeds`, `皇家艺术学院\nRoyal College of Art`.

### Requirements

Format `申请要求及材料` as historical-results delivery style numbered blocks with visible line breaks. Each content block must carry its own visible source URL immediately after the copied/normalized content, even when multiple blocks use the same page. Do not put only one shared source link at the bottom of the cell.

Use Pattern B by default. Choose Pattern A only when the official source truly does not publish separable IELTS/TOEFL/PTE requirements, and make that fallback explicit in the cell. For US Law J.S.D./S.J.D. rows, follow the historical-results style in `美国-法律-田潇雨-sue-4.22.xlsx`: `1、雅思（IELTS）`, `2、托福（TOEFL）`, `3、学位和成绩要求（Degree Requirements）`, `4、GRE & GMAT`, `5、申请材料链接`.

Pattern A, compact requirements block, fallback only when no separable test requirements are published:

```text
1.语言要求：官网未明确列出可拆分语言考试分项要求；以官网为准。
https://...

2.学位和成绩要求：
<official English wording copied from the university page>
https://...

<additional official entry-requirement text if a department page provides it>
https://...

3.具体申请材料，请见详情页
https://...
```

Pattern B, detailed IELTS/TOEFL block:

```text
1.雅思：雅思总分：X | 阅读：X | 听力：X | 口语：X | 写作：X
2.托福：托福总分：X | 听力：无 | 口语：无 | 阅读：无 | 写作：X
3.PTE：总分：X | 阅读：X | 听力：X | 口语：X | 写作：X
https://...

4.学位和成绩要求：
<official English wording copied from the university page>
https://...

5.具体申请材料，请见详情页
https://...
```

- If any IELTS score component is not officially listed, write `无` in that score position and keep the official source URL.
- If any TOEFL score component is not officially listed, write `无` in that score position and keep the official source URL.
- If a non-language requirement is not officially listed, write `官网未明确列出/以官网为准`.
Do not translate the Degree Requirements block into Chinese.
- Do not summarize application requirements or materials in AI wording. Copy official text where available; if the closest historical legal workbook uses `5、申请材料链接`, keep that heading and place the application page URL immediately under it; otherwise write `具体申请材料，请见详情页` and place that page URL immediately under the item.
- Do not collapse rows into a compact `1.语言要求` block unless no separable IELTS/TOEFL/PTE requirements are published. A compact fallback cell must explicitly state that the official source does not publish separable language-test requirements.
- Add a GRE/GMAT/testing paragraph only when an official page explicitly requires or discusses it for the programme. Otherwise omit it instead of adding `不需要`.

### Application Deadline

- `申请截止日期` must copy the official deadline/rolling-application wording verbatim.
- Do not write AI summaries such as `博士项目可随时提交申请；奖学金轮次需复核`.
- Delivery display should follow historical-results style: start with `仅供参考`, then copied official wording, then the visible official URL on its own line. Keep `source_url`/`source_excerpt` in JSON evidence; do not add `信息来源：` unless the matched historical sample uses that label.

### RP / Proposal / Statement Requirements

- `RP字数要求` must copy official proposal, research overview, statement of research intent, SOP, PS, or writing-sample wording verbatim.
- Do not summarize the purpose of the document in AI wording.
- If the official page has no word count but does state what the document is or requires, copy that official wording exactly and place the visible official URL directly after it. Keep `source_url`/`source_excerpt` in JSON evidence; do not add `信息来源：` unless the matched historical sample uses that label.
- Prefer deep proposal/supporting-document/how-to-apply/PDF-template sources over a generic programme overview page. RP evidence must include `source_kind` such as `rp_guidance`, `proposal_guidance`, `proposal_template`, `supporting_document(s)`, `how_to_apply`, `application_guidance`, or `application_materials`. Use `programme_page_fallback` only when deeper sources were checked and unavailable, and record `source_search_path` plus `fallback_risk`.

### Mentor Research, Articles, and Works

Every mentor row must populate `导师研究方向（论文）` as a mentor-specific cell. Keep the mentor identity/research text first and append the latest mentor-cell content block at the very end of the same cell.

Use this exact final block:

```text
导师姓名：<official mentor name copied exactly from the official page>
性别：男/女/未明确
职称：<official English title copied exactly from the official page>

*注：建议学生主要关注该导师：<research interests copied from the mentor page first; concise summary only if no explicit list exists>

文章：

<complete citation or title + time>
<complete citation or title + time>
...
```

- For `导师姓名：`, copy the mentor name exactly as shown on the official page. Do not add `Dr.`, `Professor`, `Prof.`, or translated honorifics unless they are part of the official name string itself.
- For `性别：`, write only `男`, `女`, or `未明确`. Use explicit official text first. If no explicit text is available, infer from the official homepage/CV/profile photo and bind a `gender_*_photo_inference` evidence item. Use `未明确` only when no usable official photo or reliable visual signal exists.
- For `职称：`, copy the exact English title shown on the official page. Do not translate, shorten, or normalize it.
- For `注：建议学生主要关注该导师：...`, first copy the original wording from `Research Interests`, `Research Areas`, `Profile`, or `Research` sections on the official mentor page. If no explicit list exists, summarize the mentor's focus using only 3-5 keywords based on verified content and do not expand it.
- For `文章：`, use sources in this priority order when available: Google Scholar, ResearchGate, then official university `Publications` / `Research Outputs` / `Research` pages.
- Prefer entries from the last 3 years; if necessary, use entries no older than 5 years.
- Prefer journal articles, research articles, and peer-reviewed articles. If none exist in range, conference abstracts, book reviews, and editorials are acceptable.
- Keep `文章：` to 2 entries only by default and do not exceed 2 unless the user explicitly asks for more.
- Use the unified citation style `Author, A. A. (Year). Title of article. Journal Name, Volume(Issue), pages. DOI (如有)`.
- If no qualifying recent content exists, write `无` only when there is explicit evidence that Google Scholar, ResearchGate, and official publications/research outputs have been checked and no usable recent item was found.
- Do not add `来源链接：` lines inside the mentor cell unless the user explicitly asks for them.
- When this latest mentor-cell content rule conflicts with older example text in `assets/latest-template.xlsx`, follow this workbook-format rule for mentor-cell wording and use the asset only for layout, borders, alignment, and grouping.

### Tuition

Format tuition in the closest historical-results display style for that region/programme: official year/cycle and fee wording, original currency, RMB conversion, then the official tuition URL. Do not add analysis labels such as `1.学费金额` or `费用来源：` unless the matched historical template uses them.

Preferred simple display:

```text
2026/27
Tuition Fees for the first Year
HKD130,000 (Approx. MOP134,095)=人民币113359.03

https://...
```

- Use the official fee basis wording exactly enough to identify `Per Year`, `Tuition Fees for the first Year`, installment, programme full fee, or thesis fee basis.
- Include the published year or academic year.
- Include the study mode exactly enough to distinguish full-time, part-time, high residency, low residency, online, or distance mode when applicable.
- Convert to RMB with the current exchange rate used on the execution date and format as `¥XXX,XXX`.
- Include only the official tuition/fees page as a visible URL line.
- Do not include exchange-rate source URLs or RMB-conversion source notes unless the user explicitly requests them.
- If the target entry cycle tuition is unavailable, such as `2027/28` not yet published, use the latest official cycle and show its real year. Prefer `2026/27`; if `2026/27` is also unavailable, use `2025/26`. Do not leave the cell as "amount to be confirmed" or "see latest offer"; always include the latest official published amount when one exists.

### Scholarships

Start every school-level `奖学金项目` cell with:

```text
仅供参考
```

Provide the most relevant PhD scholarship/funding DDLs from official university funding pages. Do not force exactly two awards if the school publishes fewer relevant DDLs or if only a general funding round is useful for the applicant.

Format each scholarship in a DDL-only display style. Keep the award/funding name, official deadline or rolling/no-separate-application wording, and visible URL close together. Keep eligibility, award amount, and manual-application explanations in JSON evidence/risk notes rather than the visible Excel cell unless the user explicitly asks for them.

```text
Scholarship Name in English
申请截止日期：YYYY-MM-DD / 无需申请（自动发放） / 没有明确截止日，需要自行咨询招生办
来源链接：https://...
```

After the DDL lines, add:

```text
奖学金总链接：https://...
```

### Links

- Keep links as visible plain text in cells.
- Do not create Excel hyperlinks.
- Do not use `mailto:` links.
- Do not use `HYPERLINK()` formulas.
- Program link and homepage columns should contain visible URLs or official contact-route text.
- If the user asks to remove a visible source label or other visible text pattern from a revised workbook, remove that text everywhere it appears in the final workbook.

## Revision Rules

- When replacing mentors in an existing workbook, keep the surrounding template layout unchanged unless the user asks for a broader redesign.
- If the user requires non-overlap with a prior workbook, choose mentors not already used in that prior file.
- If the user asks to swap a school/mentor while keeping the rest of the file, update the affected group only and preserve the latest template styling across the workbook.
- If the brief mixes named preferred schools with a broader fallback region, prioritize the named schools first but allow other schools in the allowed region when they offer clearly stronger official fit or funding support.
- If the brief says scholarships/funding are required, treat that as a hard inclusion rule and exclude any school/program without an official scholarship or funded-doctoral path visible on university pages.

### Visible Sources

Append visible source URLs inside these cells when a source URL is available:

- 申请截止日期
- RP字数要求
- 学费
- 奖学金项目

For `申请要求及材料`, place the visible URL directly under each numbered content block. A consecutive detailed language block (`1.雅思` / `2.托福` / optional `3.PTE`) may share the same source URL directly after the final language-test line. For `学费`, place the official fees URL directly after the fee block. For `奖学金项目`, place a visible URL after each DDL/source block and keep the final scholarship directory link where available.

Comments may be used as supplemental traceability, but visible source URLs in the main cell text are the primary path.

## Formatting Rules

- Center all used cells horizontally and vertically.
- Enable wrap text for all used cells.
- Keep information blocks line-broken inside their cells.
- Keep borders on all used cells.
- Size rows and columns so `A1:M` is readable when opened or copied to Excel.

## Final Template Comparison

Before returning any final workbook to the user:

- Open or inspect `assets/latest-template.xlsx` and the generated workbook.
- Compare the generated workbook against the latest template for headers, 13-column shape, repeated group headers, vertical shared-cell merges for same-school same-program multi-mentor groups, QS rank ordering, `NA` placement, line breaks, horizontal/vertical centering, wrapping, borders, footer row, and visible plain-text links.
- Also compare against the closest matching historical workbook in `knowledge/historical-results/2026.1` when one exists for the same country/discipline/coordinator, and update this format contract/CLI gates if human feedback exposes a reusable mismatch.
- Compare content conventions for Chinese-first school names, deadline `仅供参考` display, requirements blocks, tuition lines, scholarship blocks, mentor-cell gender/research-interest/article sections, visible source URLs where required, and absence of Excel hyperlink bindings.
- Confirm every mentor row's `导师研究方向（论文）` cell includes `导师姓名：`, `性别：`, `职称：`, `*注：建议学生主要关注该导师：`, and `文章：`, and that `文章：` is followed by qualifying recent entries or `无`.
- Adjust the generated workbook before final delivery if any mismatch is found.
- Do not describe the workbook as final or complete until this comparison and adjustment pass has been run.

## Footer Rule

- Add one final note row after the last mentor group.
- The note row should say the information was collected on a specific date and may change on official pages.
- The final note row may be merged across all 13 columns.

## Verification Checklist

Before delivery, confirm:

- there is one visible worksheet;
- there are 13 columns;
- every school group starts with a repeated header row;
- same-school same-program multi-mentor groups keep mentor-specific rows separate while shared school/program cells are merged vertically;
- rank cells are numbers or `NA`;
- ranked groups are sorted by QS rank and `NA` groups are last;
- school-name cells contain Chinese full institution names first and official English full institution names second on separate lines;
- same-school same-program multi-mentor groups vertically merge shared school/program cells;
- requirement cells use Pattern B detailed `1.雅思`, `2.托福`, optional `3.PTE`, degree/materials/testing sections by default, with visible source URLs directly after each block; compact `1.语言要求`, `2.学位和成绩要求`, `3.具体申请材料，请见详情页` appears only when it explicitly documents that no separable language-test requirements are published;
- Degree Requirements text is official English, not Chinese translation;
- every mentor row's `导师研究方向（论文）` cell includes `导师姓名：<官网姓名原文>`;
- every mentor row's `导师研究方向（论文）` cell includes `性别：男/女/未明确`;
- every mentor row's `导师研究方向（论文）` cell includes `职称：<官网英文职称原文>`;
- every mentor row's `导师研究方向（论文）` cell includes `*注：建议学生主要关注该导师：...`;
- every mentor row's `导师研究方向（论文）` cell includes `文章：`, followed by qualifying recent article/book lines or exactly `无`;
- tuition cells keep the historical-results pattern: official fee wording and converted amount, followed by the relevant visible source URL;
- scholarship cells keep the DDL-only historical pattern: award/funding name, official deadline or rolling/no-separate-application wording, visible source URL after each block, and a final general scholarship link when available;
- visible source URLs are present where required;
- all used cells are horizontally and vertically centered;
- no Excel hyperlink bindings or `HYPERLINK()` formulas remain;
- final workbook has been compared against `assets/latest-template.xlsx` and adjusted to match the latest standard format.
