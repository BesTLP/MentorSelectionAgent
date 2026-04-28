# Field Content Policy

Use this reference when deciding whether a workbook field should be copied verbatim, normalized from official source text, or written as AI reasoning.

## Content Modes

`verbatim` means official wording is copied into the evidence and workbook field. Line breaks may be adjusted for Excel readability, but the meaning and wording must not be summarized, rewritten, or expanded.

`normalized_from_source` means official values are extracted and formatted into the team's required cell structure.

`reasoned_by_ai` means the content is an AI judgment based on evidence. It must not replace official requirement wording.

## Required Defaults

| Workbook area | Mode | Rule |
|---|---|---|
| IELTS / TOEFL scores | `normalized_from_source` | Extract totals/components and format as the standard score line. |
| Degree Requirements | `verbatim` | Copy official English wording. Do not translate. |
| RP / PR / SOP / PS word count and instructions | `verbatim` | Copy official wording and source link. |
| Application material instructions | `verbatim` | Copy official wording and source link. |
| Deadline descriptions | `verbatim` | Copy official wording when it is explanatory; dates may also be normalized if needed. |
| Tuition | `normalized_from_source` | Extract year, mode, fee basis, original amount, RMB conversion, and official source URL. |
| Scholarship names/deadlines | `normalized_from_source` | Extract official names/deadlines and keep official source URLs. |
| Scholarship eligibility/conditions | `verbatim` | Copy official wording when used. |
| Mentor research interests | `verbatim` when official interests exist; otherwise `reasoned_by_ai` | If summarized, limit to 3-5 evidence-backed keywords. |
| Recommendation reason | `reasoned_by_ai` | Cite the student requirement and mentor evidence. |

## Example

Language scores are structured:

```text
雅思总分：6.5 | 阅读：6.5 | 听力：6.5 | 口语：6.5 | 写作：6.5
```

RP requirements are copied:

```text
It should:
state your research topic
outline your research plan and objectives
...
Your proposal should be two pages long
https://www.curtin.edu.au/study/applying/research/
```
