---
name: mentor-requirement-analysis
description: Use for the first mandatory step in a mentor-selection case: analyze the student brief, produce a fixed structured requirement table and JSON for each student, define main discipline anchors, interdisciplinary boundaries, risks, and only truly blocking correction items before candidate selection.
---

# Mentor Requirement Analysis

Return a structured requirement contract before any mentor search starts. The contract is the direct input for mentor selection, not a default blocking gate. It must not ask the user to reconfirm requirements that are already explicit or covered by default rules.

## Required Output

Produce a `requirement_analysis` stage JSON with:

- student raw brief summary and preserved source wording;
- `structured_requirement_table` using the fixed columns `模块 / 字段 / 信息`;
- degree type and intake cycle;
- target regions, schools, exclusions, funding constraints, and target count;
- main discipline anchor from the student's proven training;
- interdisciplinary direction as object, method, application scene, or second discipline;
- evidence for or against changing the main school/department;
- explicit no-drift boundaries;
- risks and only questions that genuinely require human confirmation.

## Default Degree Rule

If the user does not explicitly state the application level or degree type, default to PhD mentor selection. If no explicit master's, taught postgraduate, EdD, DBA, JD/LLM, or other non-PhD level is stated, default to PhD and do not ask for confirmation. Record this as a defaulted PhD requirement, not a blocking missing field. Ask for correction only when the user says the target is not PhD, or when a named programme/route is clearly non-PhD and conflicts with the default.

## Missing Information Defaults

Treat omitted optional fields as not provided, not as blockers. If the user does not provide student background, RP, publications, internships, language scores, reference mentor URLs, or a self-screened blacklist, record them as `not_provided` / `none_stated` / `no_blacklist_provided` and continue. Use the stated discipline and research direction as the working anchor when background is absent, with lower confidence if needed. Do not ask the user to reconfirm target count when the brief or business details already state a final delivery count; use the written count. Only ask about count when it is missing, internally contradictory, or contains a hard quota allocation that changes school/region distribution and cannot be derived from the brief.

## Interdisciplinary Rule

Do not treat AI, law, psychology, communication, politics, art, education, or any other field as a special exception. Always anchor the first pass in the student's actual academic training, department background, research work, core courses, projects, professional experience, and stated constraints.

Only allow a major school/department shift when there are multiple strong evidence points. If evidence is thin but the student asks for it, mark it as a human-confirmation risk and stop at `waiting_human`.

Complex interdisciplinary cases are a valid exception to the fast path. When the brief combines multiple discipline domains, asks for cross-disciplinary work but also gives negative boundaries, fallback rules, or "not too biased toward X" constraints, record `interdisciplinary_review.status=review_required`. Confirm the main discipline anchor and allowed school/department boundary before heavy mentor search, then re-evaluate selected candidates against that boundary after candidate pooling. Simple "accepts interdisciplinary" wording without conflict remains non-blocking.

## Gate

Set `status` to `passed` when the requirement contract is internally consistent and all material constraints are explicit or covered by default rules. In that case, the orchestrator may proceed to `candidate_pool` without an extra confirmation round.

Set `status` to `waiting_human` only for real blockers: contradictory degree or intake instructions, missing final count, ambiguous hard quota allocation, unclear hard school/region whitelist versus fallback policy, a referenced file/list that the user says will be provided but is absent, or a constraint that cannot be applied without user choice.

If `interdisciplinary_review.status=review_required`, the stage may pause for targeted confirmation of the cross-disciplinary anchor and boundaries. Do not expand this into a full requirement reconfirmation; ask only the minimum questions needed to resolve the cross-disciplinary routing.

Do not create confirmation questions that merely restate clear brief content. explicit funding requirements, no-interdisciplinarity requirements, publication-recency gates, school fallback wording, and business target count should be recorded as hard constraints and carried forward, not asked again.

Clarifications are not the same as full confirmation. If a user corrects missing-field handling, default degree logic, school scope, blacklist interpretation, or another material requirement, update the requirement contract and regenerate the structured requirement table. If the corrected contract has no remaining blockers, set `status=passed`; otherwise keep the stage at `waiting_human`.

## Structured Requirement Table

Every student must have a complete structured requirement table before mentor search. The fixed rows are `基本信息`, `学术背景`, `语言情况`, `研究准备`, `经历背景`, `申请需求`, `专业方向`, `排除项`, `交叉学科`, `导师要求`, `参考导师`, `避开要求`, `奖学金需求`, `特殊需求`, `沟通确认`, and `内部业务信息`, with the canonical fields defined by the CLI. Missing information stays blank. If the brief explicitly says `无`, preserve `无`. If application level is absent, write `PhD（默认）`.

Requirement analysis must not decide whether a reference mentor "can be included". Record the reference mentor URL/name exactly as provided, but keep `参考导师 / 是否可纳入` blank. The mentor-selection/candidate-selection stage evaluates whether the referenced mentor can enter the candidate pool based on official evidence and fit.

The table is the only demand-source for later mentor selection. Candidate search, school filtering, scholarship checks, previous-mentor avoidance, and interdisciplinary boundaries must read back from this table rather than scattered raw brief text. Do not generate `requirement-review.html` by default. A chat preview is optional and should use the same `模块 / 字段 / 信息` structure, but do not pause for a timed correction window unless there is a real blocker.

## Daily Batch Mode

When a Word document or pasted text contains many students, generate one structured requirement table per student. `parse-daily-batch` should preserve each parsed table in `batch_requirements.json`; `run-daily-batch` should write each case's `batch_requirement.json`, `structured_requirement_table.json`, and `structured_requirement_table.md`. Batch parsing still applies the same defaults: PhD by default, explicit target counts do not need reconfirmation, and missing optional fields are left blank without stopping the run. If a student needs more research or evidence, mark the case `needs_attention` in the daily overview rather than blocking the batch.

Daily batch requirement analysis is allowed to be the lightweight pipeline stage. It may parse all students, standardize current round labels, prepare `学生/第 k 轮/择导结果` directories, write `batch_requirement.json`, and compute previous-round exclusion policy before heavy mentor selection starts. It must not open large knowledge indexes, browse official websites, or generate workbook rows for multiple students at the same time.

When the current student enters heavy mentor recall, it is acceptable to prepare the next student's requirement contract in the background only if that work is text parsing and bookkeeping. The handoff to candidate selection remains serial by default.
