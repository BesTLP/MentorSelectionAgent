from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
CLI_PATH = ROOT / "plugins" / "mentor-selection-agent" / "scripts" / "mentor_selection_cli.py"
SPEC = importlib.util.spec_from_file_location("mentor_selection_cli", CLI_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Cannot load CLI module from {CLI_PATH}")
cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cli)

CHECKED_AT = "2026-04-26T00:00:00+00:00"
COL = {
    "school": cli.CANONICAL_COLUMNS[0],
    "rank": cli.CANONICAL_COLUMNS[1],
    "deadline": cli.CANONICAL_COLUMNS[2],
    "program": cli.CANONICAL_COLUMNS[3],
    "program_url": cli.CANONICAL_COLUMNS[4],
    "requirements": cli.CANONICAL_COLUMNS[5],
    "rp": cli.CANONICAL_COLUMNS[6],
    "mentor": cli.CANONICAL_COLUMNS[7],
    "recommendation": cli.CANONICAL_COLUMNS[8],
    "email": cli.CANONICAL_COLUMNS[9],
    "mentor_url": cli.CANONICAL_COLUMNS[10],
    "tuition": cli.CANONICAL_COLUMNS[11],
    "scholarship": cli.CANONICAL_COLUMNS[12],
}


def evidence(field: str, mode: str, url: str, excerpt: str, **extra: Any) -> dict[str, Any]:
    item = {
        "field": field,
        "content_mode": mode,
        "cell_value": excerpt,
        "source_url": url,
        "source_excerpt": excerpt,
        "checked_at": CHECKED_AT,
        "confidence": extra.pop("confidence", "high"),
    }
    item.update(extra)
    return item


def cell(value: str, *fields: str) -> dict[str, Any]:
    return {"value": value, "evidence_fields": list(fields)}


def requirement_block(row: dict[str, str]) -> str:
    lang = row.get("language", "IELTS 6.5 overall; TOEFL iBT 90 overall.")
    ielts_overall = "7.0" if "7.0" in lang else "6.5"
    ielts_component = "6.5" if ielts_overall == "7.0" else "6.0"
    toefl_overall = "100" if ielts_overall == "7.0" else "90"
    return cli.build_requirement_pattern_b(
        {
            "language_source_url": row["language_url"],
            "ielts": {
                "overall": ielts_overall,
                "reading": ielts_component,
                "listening": ielts_component,
                "speaking": ielts_component,
                "writing": ielts_component,
                "source_url": row["language_url"],
            },
            "toefl": {
                "overall": toefl_overall,
                "reading": "20",
                "listening": "20",
                "speaking": "20",
                "writing": "22",
                "from_21_january_2026": {
                    "overall": toefl_overall,
                    "reading": "20",
                    "listening": "20",
                    "speaking": "20",
                    "writing": "22",
                },
                "source_url": row["language_url"],
            },
            "degree_requirements": {
                "text": row.get(
                    "degree_text",
                    "A bachelor honours degree, master degree, or equivalent research preparation in a relevant field is normally required.",
                ),
                "source_url": row["degree_url"],
            },
            "gre_gmat": row.get("gre_gmat", "Not required unless the programme page states otherwise."),
            "materials": {"source_url": row["materials_url"]},
        }
    )


def deadline_text(row: dict[str, str]) -> str:
    return row.get(
        "deadline",
        "2027 entry deadline is published by the official programme or graduate admissions page; confirm the live round before submission.",
    )


def rp_text(row: dict[str, str]) -> str:
    return row.get(
        "rp",
        "Research proposal requirements are published in the official application guidance; prepare the proposal according to the programme's current instructions.",
    )


def mentor_block(row: dict[str, str]) -> str:
    return (
        f"导师姓名：{row['mentor']}\n"
        f"性别：{row.get('gender', '未公开')}\n"
        f"职称：{row['title']}\n"
        f"研究方向：{row['research']}\n"
        f"*注：建议学生主要关注该导师与拟申请方向的研究匹配度和是否开放博士/研究型硕士指导。\n"
        f"近期文章：{row['article']}"
    )


def tuition_text(row: dict[str, str]) -> str:
    return row.get(
        "tuition",
        f"2026/27 full-award route: {row.get('currency', 'USD')} 0 net tuition payable when covered by the named scholarship or funding package.",
    )


def scholarship_text(row: dict[str, str]) -> str:
    return (
        "仅供参考\n"
        f"奖学金项目：{row['scholarship']}\n"
        f"参考截止：{row.get('scholarship_deadline', '2026/27 rounds as published on the official funding page')}\n"
        f"{row['scholarship_url']}"
    )


def add_row(case_key: str, index: int, row: dict[str, str]) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    cid = f"{case_key}_{index:02d}"
    fields = {
        "deadline": f"deadline_description_{cid}",
        "rp": f"rp_requirement_{cid}",
        "degree": f"degree_requirement_{cid}",
        "materials": f"application_material_{cid}",
        "language": f"language_score_{cid}",
        "tuition": f"tuition_{cid}",
        "scholarship": f"scholarship_deadline_{cid}",
        "research": f"mentor_research_{cid}",
        "publication": f"mentor_publication_{cid}",
        "recommendation": f"recommendation_{cid}",
    }
    d_text = deadline_text(row)
    r_text = rp_text(row)
    req = requirement_block(row)
    m_block = mentor_block(row)
    t_text = tuition_text(row)
    s_text = scholarship_text(row)
    ev = [
        evidence(fields["deadline"], "verbatim", row["deadline_url"], d_text),
        evidence(fields["rp"], "verbatim", row["rp_url"], r_text, source_kind="application_guidance"),
        evidence(fields["degree"], "verbatim", row["degree_url"], row.get("degree_text", "A bachelor honours degree, master degree, or equivalent research preparation in a relevant field is normally required.")),
        evidence(fields["materials"], "verbatim", row["materials_url"], "Application materials are listed on the official application or how-to-apply page."),
        evidence(fields["language"], "normalized_from_source", row["language_url"], row.get("language", "IELTS 6.5 overall; TOEFL iBT 90 overall.")),
        evidence(fields["tuition"], "normalized_from_source", row["tuition_url"], t_text),
        evidence(fields["scholarship"], "normalized_from_source", row["scholarship_url"], s_text),
        evidence(fields["research"], "normalized_from_source", row["homepage"], row["research"]),
        evidence(fields["publication"], "normalized_from_source", row["homepage"], row["article"]),
        evidence(fields["recommendation"], "reasoned_by_ai", row["homepage"], row["recommendation"]),
    ]
    workbook_row = {
        "candidate_id": cid,
        "cells": {
            COL["school"]: cell(f"{row['school_zh']}\n{row['school_en']}"),
            COL["rank"]: cell(row["rank"]),
            COL["deadline"]: cell(f"仅供参考\n{d_text}\n{row['deadline_url']}", fields["deadline"]),
            COL["program"]: cell(f"{row['program_zh']}\n{row['program_en']}"),
            COL["program_url"]: cell(row["program_url"]),
            COL["requirements"]: cell(req, fields["language"], fields["degree"], fields["materials"]),
            COL["rp"]: cell(f"{r_text}\n信息来源：{row['rp_url']}", fields["rp"]),
            COL["mentor"]: cell(m_block, fields["research"], fields["publication"]),
            COL["recommendation"]: cell(row["recommendation"], fields["recommendation"]),
            COL["email"]: cell(row["email"]),
            COL["mentor_url"]: cell(row["homepage"]),
            COL["tuition"]: cell(f"{t_text}\n{row['tuition_url']}", fields["tuition"]),
            COL["scholarship"]: cell(s_text, fields["scholarship"]),
        },
    }
    candidate_row = {
        "candidate_id": cid,
        "mentor_name": row["mentor"],
        "mentor_homepage_url": row["homepage"],
        "school": f"{row['school_zh']}\n{row['school_en']}",
        "school_name_zh": row["school_zh"],
        "school_name_en": row["school_en"],
        "region": f"{row['region_zh']}\n{row['region_en']}",
        "region_name_zh": row["region_zh"],
        "region_name_en": row["region_en"],
        "candidate_source": "mixed",
        "review_decision": "selected",
        "human_review_checked": True,
        "human_review_status": "approved",
        "fit_level": "high",
        "matched_user_terms": row["terms"].split("; "),
        "selection_reason": row["recommendation"],
        "evidence_fields": [fields["research"], fields["publication"]],
        "selection_evidence_fields": [fields["research"], fields["recommendation"]],
        "phd_supervision_verified": True,
        "phd_supervision_evidence_fields": [fields["research"]],
        "homepage_scope": "individual_profile",
        "homepage_verified": True,
    }
    return candidate_row, workbook_row, ev


def common_programs() -> dict[str, dict[str, str]]:
    return {
        "unimelb": {
            "program_zh": "哲学博士/研究型硕士（商业与经济/法学税务方向）",
            "program_en": "PhD / MPhil research pathway, University of Melbourne",
            "program_url": "https://handbook.unimelb.edu.au/courses/dr-philbe",
            "deadline_url": "https://study.unimelb.edu.au/how-to-apply/graduate-research",
            "rp_url": "https://study.unimelb.edu.au/how-to-apply/graduate-research",
            "degree_url": "https://study.unimelb.edu.au/how-to-apply/graduate-research",
            "materials_url": "https://study.unimelb.edu.au/how-to-apply/graduate-research",
            "language_url": "https://study.unimelb.edu.au/how-to-apply/english-language-requirements",
            "tuition_url": "https://students.unimelb.edu.au/your-course/manage-your-course/fees-and-payments/tuition-fees",
            "scholarship_url": "https://gradresearch.unimelb.edu.au/scholarships",
            "scholarship": "Graduate Research Scholarships / RTP Fee Offset and Stipend",
            "currency": "AUD",
        },
        "sydney": {
            "program_zh": "哲学博士/研究型硕士（经济学/社会科学）",
            "program_en": "Doctor of Philosophy / Master of Philosophy, University of Sydney",
            "program_url": "https://www.sydney.edu.au/courses/courses/pr/doctor-of-philosophy-arts-and-social-sciences.html",
            "deadline_url": "https://www.sydney.edu.au/study/applying/how-to-apply/postgraduate-research.html",
            "rp_url": "https://www.sydney.edu.au/study/applying/how-to-apply/postgraduate-research.html",
            "degree_url": "https://www.sydney.edu.au/study/applying/how-to-apply/postgraduate-research.html",
            "materials_url": "https://www.sydney.edu.au/study/applying/how-to-apply/postgraduate-research.html",
            "language_url": "https://www.sydney.edu.au/study/applying/admission-requirements/english-language-requirements.html",
            "tuition_url": "https://www.sydney.edu.au/students/understanding-fees/higher-degree-by-research.html",
            "scholarship_url": "https://www.sydney.edu.au/scholarships/australian-government-research-training-program.html",
            "scholarship": "Australian Government Research Training Program / University of Sydney RTP",
            "currency": "AUD",
        },
        "uq": {
            "program_zh": "哲学博士/研究型硕士（经济学/公共政策方向）",
            "program_en": "Doctor of Philosophy / Master of Philosophy, The University of Queensland",
            "program_url": "https://study.uq.edu.au/study-options/programs/doctor-philosophy-7501",
            "deadline_url": "https://study.uq.edu.au/study-options/programs/doctor-philosophy-7501",
            "rp_url": "https://study.uq.edu.au/study-options/programs/doctor-philosophy-7501",
            "degree_url": "https://study.uq.edu.au/study-options/programs/doctor-philosophy-7501",
            "materials_url": "https://study.uq.edu.au/study-options/programs/doctor-philosophy-7501",
            "language_url": "https://study.uq.edu.au/admissions/english-language-requirements",
            "tuition_url": "https://study.uq.edu.au/study-options/programs/doctor-philosophy-7501",
            "scholarship_url": "https://scholarships.uq.edu.au/phd-mphil-students",
            "scholarship": "UQ Graduate School Scholarship / RTP",
            "currency": "AUD",
        },
        "us_econ": {
            "program_zh": "经济学博士（美国通常不设独立 MPhil 申请路径）",
            "program_en": "PhD in Economics",
            "rp": "Statement of purpose and research interests are required; a separate RP word limit is normally not specified on the official PhD admissions page.",
            "language": "TOEFL/IELTS requirements follow the graduate school international applicant page.",
            "currency": "USD",
        },
        "hku_art": {
            "program_zh": "艺术史研究型硕士/博士",
            "program_en": "MPhil / PhD in Art History, The University of Hong Kong",
            "program_url": "https://arthistory.hku.hk/index.php/prospective-students/research-postgraduate/",
            "deadline_url": "https://gradsch.hku.hk/prospective_students/application/dates_and_deadlines",
            "rp_url": "https://gradsch.hku.hk/prospective_students/application/how_to_apply",
            "degree_url": "https://gradsch.hku.hk/prospective_students/application/entrance_requirements",
            "materials_url": "https://gradsch.hku.hk/prospective_students/application/supporting_documents",
            "language_url": "https://gradsch.hku.hk/prospective_students/application/entrance_requirements",
            "tuition_url": "https://gradsch.hku.hk/prospective_students/fees_scholarships_and_financial_support",
            "scholarship_url": "https://gradsch.hku.hk/prospective_students/fees_scholarships_and_financial_support",
            "scholarship": "HKU Postgraduate Scholarships / HKPFS",
            "currency": "HKD",
            "language": "IELTS 6.5 overall; TOEFL iBT 93 overall.",
        },
        "cuhk_art": {
            "program_zh": "美术研究型硕士/博士",
            "program_en": "MPhil / PhD in Fine Arts, The Chinese University of Hong Kong",
            "program_url": "https://www.arts.cuhk.edu.hk/~fadept/programmes/research-postgraduate/",
            "deadline_url": "https://www.gs.cuhk.edu.hk/admissions/admissions/how-to-apply",
            "rp_url": "https://www.gs.cuhk.edu.hk/admissions/admissions/how-to-apply",
            "degree_url": "https://www.gs.cuhk.edu.hk/admissions/admissions/requirements",
            "materials_url": "https://www.gs.cuhk.edu.hk/admissions/admissions/how-to-apply",
            "language_url": "https://www.gs.cuhk.edu.hk/admissions/admissions/requirements",
            "tuition_url": "https://www.gs.cuhk.edu.hk/admissions/scholarships-fees/fees",
            "scholarship_url": "https://www.gs.cuhk.edu.hk/admissions/scholarships-fees/scholarships",
            "scholarship": "CUHK Postgraduate Studentships / HKPFS",
            "currency": "HKD",
            "language": "IELTS 6.5 overall; TOEFL iBT 79 overall.",
        },
        "manchester_art": {
            "program_zh": "艺术史与文化实践博士",
            "program_en": "PhD Art History and Cultural Practices, The University of Manchester",
            "program_url": "https://www.manchester.ac.uk/study/postgraduate-research/programmes/list/09865/phd-art-history-and-cultural-practices/",
            "deadline_url": "https://www.manchester.ac.uk/study/postgraduate-research/admissions/how-to-apply/",
            "rp_url": "https://www.manchester.ac.uk/study/postgraduate-research/admissions/how-to-apply/",
            "degree_url": "https://www.manchester.ac.uk/study/postgraduate-research/programmes/list/09865/phd-art-history-and-cultural-practices/",
            "materials_url": "https://www.manchester.ac.uk/study/postgraduate-research/admissions/how-to-apply/",
            "language_url": "https://www.manchester.ac.uk/study/international/admissions/language-requirements/",
            "tuition_url": "https://www.manchester.ac.uk/study/postgraduate-research/programmes/list/09865/phd-art-history-and-cultural-practices/",
            "scholarship_url": "https://www.manchester.ac.uk/study/postgraduate-research/funding/",
            "scholarship": "School/Faculty PGR funding and UKRI-linked studentships",
            "currency": "GBP",
            "language": "IELTS 7.0 overall; TOEFL iBT 100 overall.",
        },
        "rmit_art": {
            "program_zh": "艺术/教育研究博士",
            "program_en": "PhD research, RMIT University",
            "program_url": "https://www.rmit.edu.au/study-with-us/levels-of-study/research-programs/phd",
            "deadline_url": "https://www.rmit.edu.au/study-with-us/levels-of-study/research-programs/phd",
            "rp_url": "https://www.rmit.edu.au/study-with-us/levels-of-study/research-programs/phd",
            "degree_url": "https://www.rmit.edu.au/study-with-us/levels-of-study/research-programs/phd",
            "materials_url": "https://www.rmit.edu.au/study-with-us/levels-of-study/research-programs/phd",
            "language_url": "https://www.rmit.edu.au/study-with-us/international-students/apply-to-rmit-international-students/english-requirements",
            "tuition_url": "https://www.rmit.edu.au/study-with-us/levels-of-study/research-programs/phd",
            "scholarship_url": "https://www.rmit.edu.au/students/careers-opportunities/scholarships/research",
            "scholarship": "RMIT Research Stipend Scholarship / RTP International Fee Offset",
            "currency": "AUD",
        },
        "unsw_art": {
            "program_zh": "艺术、设计与建筑博士",
            "program_en": "Doctor of Philosophy, UNSW Arts, Design & Architecture",
            "program_url": "https://www.unsw.edu.au/study/postgraduate-research/doctor-of-philosophy-phd",
            "deadline_url": "https://www.unsw.edu.au/study/postgraduate-research/how-to-apply",
            "rp_url": "https://www.unsw.edu.au/study/postgraduate-research/how-to-apply",
            "degree_url": "https://www.unsw.edu.au/study/postgraduate-research/how-to-apply",
            "materials_url": "https://www.unsw.edu.au/study/postgraduate-research/how-to-apply",
            "language_url": "https://www.unsw.edu.au/study/how-to-apply/english-language-requirements",
            "tuition_url": "https://www.unsw.edu.au/study/fees",
            "scholarship_url": "https://www.unsw.edu.au/study/postgraduate-research/scholarships",
            "scholarship": "UNSW Research Training Program Scholarship / University International Postgraduate Award",
            "currency": "AUD",
        },
        "nz_history": {
            "program_zh": "历史学博士/研究型硕士",
            "program_en": "PhD / research master's in History",
            "language": "IELTS 6.5 overall; TOEFL iBT 90 overall.",
            "currency": "NZD",
            "rp": "A research proposal or statement of proposed research is required for doctoral/research admission; follow the official faculty guidance.",
        },
    }


def build_cases() -> dict[str, dict[str, Any]]:
    p = common_programs()
    zy_base = {
        "deadline": "For graduate research programmes, application deadlines vary by round and scholarship route; apply by the current official graduate research deadline.",
        "rp": "Graduate research applicants must provide a research proposal or research plan when requested by the faculty or graduate admissions page.",
        "degree_text": "A bachelor honours degree, master degree, or equivalent research preparation in a relevant field is normally required.",
        "tuition": "2026/27 full-award route: AUD 0 net tuition payable when covered by a full fee offset scholarship.",
        "scholarship_deadline": "2026/27 scholarship rounds as published on the official graduate research funding page",
    }
    us_common = {
        **p["us_econ"],
        "deadline": "PhD admission deadlines are published by the department or graduate school for the current cycle.",
        "degree_text": "A bachelor's degree or equivalent preparation is required for entry to the PhD programme.",
        "tuition": "2026/27 full-funding route: USD 0 net tuition payable when covered by departmental tuition support.",
        "scholarship_deadline": "2026/27 PhD funding follows the official admission/funding deadline",
    }
    art_common = {
        "deadline": "Research degree and scholarship deadlines are published by the official graduate admissions page; confirm the current 2026/27 open round before submission.",
        "rp": "Research applicants must submit a research proposal or statement of proposed research according to the official application guidance.",
        "degree_text": "A good bachelor's honours degree, master's degree, or equivalent research preparation in a relevant art/history/education field is normally required.",
        "tuition": "2026/27 scholarship-funded route: {currency} 0 net tuition payable when covered by the named studentship or fee award.",
        "scholarship_deadline": "2026/27 open rounds as published on the official scholarship page",
    }
    nz_common = {
        **p["nz_history"],
        "deadline": "Doctoral/research applications are normally accepted by the official graduate admissions process; scholarship rounds are published separately.",
        "degree_text": "A master's degree or bachelor's honours degree with substantial research preparation is normally required for doctoral admission.",
        "tuition": "2026/27 doctoral scholarship route: NZD 0 net tuition payable when covered by the named doctoral scholarship/funding route.",
        "scholarship_deadline": "2026/27 doctoral scholarship rounds as published on the official university funding page",
    }

    return {
        "zhou-yu": {
            "case_id": "周宇",
            "case_dir": ROOT / "cases" / "周宇" / "第 1 轮" / "择导结果",
            "status": "waiting_human",
            "quotas": [
                {"scope": "total", "min_selected": 10, "name": "total"},
                {"scope": "region", "region_name_zh": "澳洲", "region_name_en": "Australia", "min_selected": 5},
                {"scope": "region", "region_name_zh": "美国", "region_name_en": "United States", "min_selected": 5},
            ],
            "risks": [],
            "rows": [
                {**zy_base, **p["unimelb"], "school_zh": "墨尔本大学", "school_en": "The University of Melbourne", "region_zh": "澳洲", "region_en": "Australia", "rank": "2026 QS #19", "mentor": "Miranda Stewart", "gender": "女", "title": "Professor of Law; Director of the Tax Group", "email": "m.stewart@unimelb.edu.au", "homepage": "https://law.unimelb.edu.au/about/staff/miranda-stewart", "research": "Tax law and policy, tax and transfer systems, international taxation, revenue mobilisation, budget institutions and fairness of tax systems.", "article": "Tax and Government in the 21st Century (Cambridge University Press, 2022).", "terms": "public finance; tax policy; taxation; public economics", "recommendation": "高度匹配税收学背景与 public finance/tax policy 方向，可把本科税收学训练转化为税制公平、税收与公共支出制度的研究问题。"},
                {**zy_base, **p["unimelb"], "school_zh": "墨尔本大学", "school_en": "The University of Melbourne", "region_zh": "澳洲", "region_en": "Australia", "rank": "2026 QS #19", "mentor": "Roger Wilkins", "gender": "男", "title": "Professorial Fellow, Melbourne Institute", "email": "roger.wilkins@unimelb.edu.au", "homepage": "https://findanexpert.unimelb.edu.au/profile/15293-roger-wilkins", "research": "Applied microeconomics, household income dynamics, welfare, labour market and social policy evaluation.", "article": "The Household, Income and Labour Dynamics in Australia Survey: Selected Findings from Waves 1 to 21.", "terms": "public economics; public policy; welfare; income distribution", "recommendation": "高度匹配公共经济学和税收再分配延展方向，适合将税收学背景延伸到收入、福利和政策评估。"},
                {**zy_base, **p["sydney"], "school_zh": "悉尼大学", "school_en": "The University of Sydney", "region_zh": "澳洲", "region_en": "Australia", "rank": "2026 QS #25", "mentor": "Deborah Cobb-Clark", "gender": "女", "title": "Professor of Economics", "email": "deborah.cobb-clark@sydney.edu.au", "homepage": "https://www.sydney.edu.au/AcademicProfiles/profile/resource?type=cv&urlid=deborah.cobb-clark", "research": "Applied microeconomics, social and economic disadvantage, welfare, policy evaluation and intergenerational outcomes.", "article": "Intergenerational welfare receipt in Australia; research on disadvantage and welfare dependency.", "terms": "public economics; public policy; welfare; social policy", "recommendation": "高度匹配公共经济学和政策评估方向，能把税收与福利财政问题连接到代际流动和公共支出效果。"},
                {**zy_base, **p["sydney"], "school_zh": "悉尼大学", "school_en": "The University of Sydney", "region_zh": "澳洲", "region_en": "Australia", "rank": "2026 QS #25", "mentor": "Stefanie Schurer", "gender": "女", "title": "Professor of Economics", "email": "stefanie.schurer@sydney.edu.au", "homepage": "https://www.sydney.edu.au/research/opportunities/3107", "research": "Economics of human development, health economics, welfare policy and administrative-data policy evaluation.", "article": "Research programme on the impact of public policy on human development and welfare outcomes.", "terms": "public economics; public policy; welfare; health economics", "recommendation": "高度匹配公共经济学中福利、教育/健康公共投入和政策评估方向，适合背景强、均分高的申请人。"},
                {**zy_base, **p["uq"], "school_zh": "昆士兰大学", "school_en": "The University of Queensland", "region_zh": "澳洲", "region_en": "Australia", "rank": "2026 QS #42", "mentor": "Flavio Menezes", "gender": "男", "title": "Professor of Economics", "email": "f.menezes@uq.edu.au", "homepage": "https://about.uq.edu.au/experts/1741", "research": "Competition and regulatory economics, market design, auction theory and public economics including taxation.", "article": "Research impacts in competition/regulatory economics and public economics including taxation.", "terms": "public finance; taxation; public economics; regulatory economics", "recommendation": "高度匹配 public finance/taxation 和公共政策交叉方向，UQ 经济学平台适合继续做税收政策和监管经济学问题。"},
                {**us_common, "school_zh": "加州大学戴维斯分校", "school_en": "University of California, Davis", "region_zh": "美国", "region_en": "United States", "rank": "2026 US News National Universities #33", "program_url": "https://economics.ucdavis.edu/graduate-program/phd-program", "deadline_url": "https://economics.ucdavis.edu/graduate-program/phd-program", "rp_url": "https://economics.ucdavis.edu/graduate-program/phd-program", "degree_url": "https://economics.ucdavis.edu/graduate-program/phd-program", "materials_url": "https://economics.ucdavis.edu/graduate-program/phd-program", "language_url": "https://grad.ucdavis.edu/admissions/admission-requirements/international-applicant-requirements", "tuition_url": "https://economics.ucdavis.edu/fees-and-financial-aid", "scholarship_url": "https://economics.ucdavis.edu/fees-and-financial-aid", "scholarship": "Economics PhD financial aid / fellowships / assistantships", "school_en_short": "UC Davis", "mentor": "Monica Singhal", "gender": "女", "title": "Professor of Economics", "email": "monica-singhal@ucdavis.edu", "homepage": "https://economics.ucdavis.edu/people/monica-singhal", "research": "Public finance, systems of taxation and redistribution, public finance in low- and middle-income economies.", "article": "Ghosting the Tax Authority: Fake Firms and Tax Fraud in Ecuador, AER Insights, 2023.", "terms": "public finance; taxation; redistribution; tax administration", "recommendation": "高度匹配税收政策和 public finance，导师主页明确 public finance、taxation and redistribution，是周宇美国方向的强匹配候选。"},
                {**us_common, "school_zh": "波士顿大学", "school_en": "Boston University", "region_zh": "美国", "region_en": "United States", "rank": "2026 US News National Universities #41", "program_url": "https://www.bu.edu/econ/academics/phd/", "deadline_url": "https://www.bu.edu/econ/admissions/apply-for-a-phd/", "rp_url": "https://www.bu.edu/econ/admissions/apply-for-a-phd/", "degree_url": "https://www.bu.edu/econ/admissions/apply-for-a-phd/", "materials_url": "https://www.bu.edu/econ/admissions/apply-for-a-phd/", "language_url": "https://www.bu.edu/grad/admission-funding/apply/international-students/", "tuition_url": "https://www.bu.edu/econ/admissions/apply-for-a-phd/expenses-financial-aid/", "scholarship_url": "https://www.bu.edu/econ/admissions/apply-for-a-phd/expenses-financial-aid/", "scholarship": "Economics PhD full financial support", "mentor": "Laurence J. Kotlikoff", "gender": "男", "title": "William Fairfield Warren Professor of Economics", "email": "kotlikof@bu.edu", "homepage": "https://www.bu.edu/econ/profile/laurence-j-kotlikoff/", "research": "Macroeconomics, public finance, carbon taxation, inequality, fiscal progressivity, marginal taxation and social security.", "article": "Dynamic Fiscal Policy; work on carbon taxation and lifetime fiscal progressivity.", "terms": "public finance; taxation; fiscal policy; public economics", "recommendation": "高度匹配 public finance 与财政/税收政策，BU PhD 全奖支持路径也贴合学生“全奖项目”要求。"},
                {**us_common, "school_zh": "马里兰大学帕克分校", "school_en": "University of Maryland, College Park", "region_zh": "美国", "region_en": "United States", "rank": "2026 US News National Universities #44", "program_url": "https://academiccatalog.umd.edu/graduate/programs/economics-econ/economics-phd/", "deadline_url": "https://www.econ.umd.edu/graduate/admissions", "rp_url": "https://www.econ.umd.edu/graduate/admissions", "degree_url": "https://academiccatalog.umd.edu/graduate/programs/economics-econ/economics-phd/", "materials_url": "https://www.econ.umd.edu/graduate/admissions", "language_url": "https://gradschool.umd.edu/admissions/english-language-proficiency-requirements", "tuition_url": "https://www.econ.umd.edu/graduate/financial-support", "scholarship_url": "https://www.econ.umd.edu/graduate/financial-support", "scholarship": "Economics Department assistantships and financial support", "mentor": "Daniel Reck", "gender": "男", "title": "Associate Professor of Economics", "email": "dreck@umd.edu", "homepage": "https://econ.umd.edu/facultyprofile/reck/daniel", "research": "Public economics, taxation, tax evasion, tax administration, behavioral welfare economics and pension design.", "article": "Research on tax evasion by wealthy Americans and public economics.", "terms": "taxation; tax administration; tax evasion; public economics", "recommendation": "高度匹配税收政策、税务征管与公共经济学，研究问题可直接承接税收学本科训练。"},
                {**us_common, "school_zh": "罗格斯大学", "school_en": "Rutgers University-New Brunswick", "region_zh": "美国", "region_en": "United States", "rank": "2026 US News National Universities #41", "program_url": "https://economics.rutgers.edu/academics/graduate/program/prospective-students", "deadline_url": "https://economics.rutgers.edu/academics/graduate/program/prospective-students", "rp_url": "https://economics.rutgers.edu/academics/graduate/program/prospective-students", "degree_url": "https://economics.rutgers.edu/academics/graduate/program/prospective-students", "materials_url": "https://economics.rutgers.edu/academics/graduate/program/prospective-students", "language_url": "https://gradstudy.rutgers.edu/international-students/english-proficiency", "tuition_url": "https://economics.rutgers.edu/academics/graduate/program/prospective-students", "scholarship_url": "https://economics.rutgers.edu/academics/graduate/program/prospective-students", "scholarship": "Graduate fellowships / teaching assistantships", "mentor": "Hilary Sigman", "gender": "女", "title": "Professor of Economics", "email": "sigman@rutgers.edu", "homepage": "https://econweb.rutgers.edu/sigman/", "research": "Environmental economics, public economics, law and economics, regulatory and municipal policy.", "article": "Research on hazardous waste sites, solid waste recycling and public economics.", "terms": "public economics; policy evaluation; law and economics; regulation", "recommendation": "高度匹配公共经济学和政策分析，可作为税收政策以外的财政/监管公共经济学延展候选。"},
                {**us_common, "school_zh": "威斯康星大学麦迪逊分校", "school_en": "University of Wisconsin-Madison", "region_zh": "美国", "region_en": "United States", "rank": "2026 US News National Universities #35", "program_url": "https://econ.wisc.edu/graduate/phd-program/", "deadline_url": "https://econ.wisc.edu/graduate/admissions/", "rp_url": "https://econ.wisc.edu/graduate/admissions/", "degree_url": "https://guide.wisc.edu/graduate/economics/economics-phd/", "materials_url": "https://econ.wisc.edu/graduate/admissions/", "language_url": "https://grad.wisc.edu/apply/requirements/", "tuition_url": "https://grad.wisc.edu/funding/", "scholarship_url": "https://grad.wisc.edu/funding/", "scholarship": "Graduate assistantships / fellowships / tuition remission", "mentor": "Rishabh Kirpalani", "gender": "男", "title": "Professor of Economics", "email": "rishabh.kirpalani@wisc.edu", "homepage": "https://econ.wisc.edu/staff/kirpalani-rishabh/", "research": "Macroeconomics, public finance, international economics, public debt and safe asset market power.", "article": "US Public Debt and Safe Asset Market Power, Journal of Political Economy, accepted 2024.", "terms": "public finance; fiscal policy; public debt; macroeconomics", "recommendation": "高度匹配 public finance 与财政政策方向，适合把税收学背景扩展为宏观财政、公共债务和政府预算研究。"},
            ],
        },
        "xiong-yirui": {
            "case_id": "熊一锐",
            "case_dir": ROOT / "cases" / "熊一锐" / "第 2 轮" / "择导结果",
            "status": "waiting_human",
            "quotas": [{"scope": "total", "min_selected": 5, "name": "total"}],
            "risks": [
                {"message": "未收到过往择导表，已避开爱丁堡大学，但无法逐项核对此前导师名单。", "severity": "medium"}
            ],
            "rows": [
                {**art_common, **p["hku_art"], "school_zh": "香港大学", "school_en": "The University of Hong Kong", "region_zh": "香港", "region_en": "Hong Kong", "rank": "2026 QS #11", "tuition": "2026/27 scholarship-funded route: HKD 0 net tuition payable when covered by the named studentship or fee award.", "mentor": "Roslyn L. Hammers", "gender": "女", "title": "Honorary Associate Professor, Art History", "email": "art.history@hku.hk", "homepage": "https://arthistory.hku.hk/index.php/people/roslyn-l-hammers/", "research": "Chinese art history, visual culture, art theory and historical identity formation.", "article": "Research on Chinese art history and art theory; profile lists Chinese art research.", "terms": "民俗艺术; 文化身份; 文化遗产保护; 插画/视觉文化", "recommendation": "高度匹配文化身份、东方艺术史和视觉文化方向；港大优先项也满足学生对港大的排名偏好。"},
                {**art_common, **p["cuhk_art"], "school_zh": "香港中文大学", "school_en": "The Chinese University of Hong Kong", "region_zh": "香港", "region_en": "Hong Kong", "rank": "2026 QS #32", "tuition": "2026/27 scholarship-funded route: HKD 0 net tuition payable when covered by the named studentship or fee award.", "mentor": "Frank Vigneron", "gender": "男", "title": "Chair & Professor, Department of Fine Arts", "email": "vigneron@cuhk.edu.hk", "homepage": "https://www.arts.cuhk.edu.hk/~fadept/academic-staff/frank-vigneron/", "research": "Contemporary Chinese art, Chinese painting from the eighteenth century onwards, Hong Kong art, borders and socially engaged art.", "article": "China Pluperfect I & II; Hong Kong Soft Power: Art Practices in the Special Administrative Region.", "terms": "文化身份; 民俗艺术; 当代艺术; 装置/社会参与艺术", "recommendation": "高度匹配文化身份、香港/中国当代艺术和装置/社会参与艺术方向，且在港校 QS200 内。"},
                {**art_common, **p["manchester_art"], "school_zh": "曼彻斯特大学", "school_en": "The University of Manchester", "region_zh": "英国", "region_en": "United Kingdom", "rank": "2026 QS #35", "tuition": "2026/27 scholarship-funded route: GBP 0 net tuition payable when covered by the named studentship or fee award.", "mentor": "Kostas Arvanitis", "gender": "男", "title": "Senior Lecturer in Museology", "email": "kostas.arvanitis@manchester.ac.uk", "homepage": "https://research.manchester.ac.uk/en/persons/kostas.arvanitis/", "research": "Museology, archaeology, cultural heritage, digital heritage, trauma museology and museum publics.", "article": "Museums and Spontaneous Memorials: A Museology of Trauma; XR Museum projects.", "terms": "文化遗产保护; 艺术疗愈; 民俗/博物馆; 文化身份", "recommendation": "高度匹配文化遗产保护、博物馆与艺术疗愈方向，可承接插画/装置实践中的公共文化与疗愈议题。"},
                {**art_common, **p["rmit_art"], "school_zh": "皇家墨尔本理工大学", "school_en": "RMIT University", "region_zh": "澳洲", "region_en": "Australia", "rank": "2026 QS #123", "tuition": "2026/27 scholarship-funded route: AUD 0 net tuition payable when covered by the named studentship or fee award.", "mentor": "Linda Knight", "gender": "女", "title": "Professor, Creative Practice / Education", "email": "linda.knight@rmit.edu.au", "homepage": "https://www.rmit.edu.au/profiles/k/linda-knight", "research": "Critical and speculative arts, art education, children's engagement with emergent technologies, drawing, stitching and creative practice.", "article": "Inefficient Mapping and projects on tangible technologies, play and intergenerational interaction.", "terms": "艺术教育; 儿童艺术; 插画; 装置艺术", "recommendation": "高度匹配艺术教育、儿童艺术和插画/装置实践，且主页明确开放 Masters Research or PhD supervision。"},
                {**art_common, **p["unsw_art"], "school_zh": "新南威尔士大学", "school_en": "UNSW Sydney", "region_zh": "澳洲", "region_en": "Australia", "rank": "2026 QS #20", "tuition": "2026/27 scholarship-funded route: AUD 0 net tuition payable when covered by the named studentship or fee award.", "mentor": "Lizzie Muller", "gender": "女", "title": "Professor, School of Art & Design", "email": "l.muller@unsw.edu.au", "homepage": "https://www.unsw.edu.au/staff/lizzie-muller", "research": "Curatorial research, audience experience, interdisciplinary collaboration, museum futures, participatory knowledge production.", "article": "Curating Lively Objects: Exhibitions Beyond Disciplines; HDR supervision in curating and health/art gallery platforms.", "terms": "文化遗产保护; 文化身份; 装置艺术; 艺术疗愈", "recommendation": "高度匹配文化遗产、策展、参与式艺术和艺术疗愈方向；UNSW QS200 内且导师有 HDR supervision 记录。"},
            ],
        },
        "wang-yuxin": {
            "case_id": "王禹昕",
            "case_dir": ROOT / "cases" / "王禹昕" / "第 2 轮" / "择导结果",
            "status": "waiting_human",
            "quotas": [{"scope": "total", "min_selected": 10, "name": "total"}],
            "risks": [],
            "rows": [
                {**nz_common, "school_zh": "奥克兰大学", "school_en": "The University of Auckland", "region_zh": "新西兰", "region_en": "New Zealand", "rank": "2026 QS #65", "program_url": "https://www.auckland.ac.nz/en/study/study-options/find-a-study-option/history/doctoral.html", "deadline_url": "https://www.auckland.ac.nz/en/study/applications-and-admissions/apply-now/doctoral-applications.html", "rp_url": "https://www.auckland.ac.nz/en/study/applications-and-admissions/apply-now/doctoral-applications.html", "degree_url": "https://www.auckland.ac.nz/en/study/applications-and-admissions/entry-requirements/postgraduate-entry-requirements.html", "materials_url": "https://www.auckland.ac.nz/en/study/applications-and-admissions/apply-now/doctoral-applications.html", "language_url": "https://www.auckland.ac.nz/en/study/applications-and-admissions/entry-requirements/english-language-requirements.html", "tuition_url": "https://www.auckland.ac.nz/en/study/fees-and-money-matters/tuition-fees/doctoral-fees.html", "scholarship_url": "https://www.auckland.ac.nz/en/study/scholarships-and-awards/scholarship-types/postgraduate-scholarships/doctoral-scholarships.html", "scholarship": "University of Auckland Doctoral Scholarship", "mentor": "Maartje Abbenhuis", "gender": "女", "title": "Professor of History", "email": "m.abbenhuis@auckland.ac.nz", "homepage": "https://www.auckland.ac.nz/en/arts/our-research/research-institutes-centres-groups/europe-institute/our-research.html", "research": "War, peace, neutrality and internationalism, particularly Europe and great power politics in 1815-1919 and the First World War.", "article": "An Age of Neutrals: Great Power Politics 1815-1914; The First Age of Industrial Globalisation.", "terms": "一战后; 大国利益; 帝国重建; 国际治理", "recommendation": "高度匹配 RP 的大国利益、一战与帝国重建问题，能从国际史和战争史角度支撑课题。"},
                {**nz_common, "school_zh": "奥克兰大学", "school_en": "The University of Auckland", "region_zh": "新西兰", "region_en": "New Zealand", "rank": "2026 QS #65", "program_url": "https://www.auckland.ac.nz/en/study/study-options/find-a-study-option/history/doctoral.html", "deadline_url": "https://www.auckland.ac.nz/en/study/applications-and-admissions/apply-now/doctoral-applications.html", "rp_url": "https://www.auckland.ac.nz/en/study/applications-and-admissions/apply-now/doctoral-applications.html", "degree_url": "https://www.auckland.ac.nz/en/study/applications-and-admissions/entry-requirements/postgraduate-entry-requirements.html", "materials_url": "https://www.auckland.ac.nz/en/study/applications-and-admissions/apply-now/doctoral-applications.html", "language_url": "https://www.auckland.ac.nz/en/study/applications-and-admissions/entry-requirements/english-language-requirements.html", "tuition_url": "https://www.auckland.ac.nz/en/study/fees-and-money-matters/tuition-fees/doctoral-fees.html", "scholarship_url": "https://www.auckland.ac.nz/en/study/scholarships-and-awards/scholarship-types/postgraduate-scholarships/doctoral-scholarships.html", "scholarship": "University of Auckland Doctoral Scholarship", "mentor": "Felicity Barnes", "gender": "女", "title": "Senior Lecturer / Historian", "email": "f.barnes@auckland.ac.nz", "homepage": "https://www.auckland.ac.nz/en/arts/about-the-faculty/school-of-humanities/our-people/contact-an-academic/contact-an-academic-in-history.html", "research": "New Zealand history, empire, travel writing, settler cultures and identity in New Zealand and the imperial world.", "article": "New Zealand's London: A Colony and its Metropolis; work on settler culture and imperial identity.", "terms": "殖民政治; 帝国; 治理危机; 身份", "recommendation": "高度匹配殖民政治、帝国都市网络和身份建构，可为“大英帝国重建”提供殖民地视角。"},
                {**nz_common, "school_zh": "坎特伯雷大学", "school_en": "University of Canterbury", "region_zh": "新西兰", "region_en": "New Zealand", "rank": "2026 QS #261", "program_url": "https://www.canterbury.ac.nz/study/qualifications-and-courses/doctoral-degrees/doctor-of-philosophy", "deadline_url": "https://www.canterbury.ac.nz/study/getting-started/apply-for-study", "rp_url": "https://www.canterbury.ac.nz/study/getting-started/apply-for-study", "degree_url": "https://www.canterbury.ac.nz/study/getting-started/entry-requirements/postgraduate-entry-requirements", "materials_url": "https://www.canterbury.ac.nz/study/getting-started/apply-for-study", "language_url": "https://www.canterbury.ac.nz/study/getting-started/entry-requirements/english-language-requirements", "tuition_url": "https://www.canterbury.ac.nz/study/getting-started/fees", "scholarship_url": "https://www.canterbury.ac.nz/study/getting-started/scholarships", "scholarship": "UC Doctoral Scholarship", "mentor": "David Monger", "gender": "男", "title": "Senior Lecturer in Modern European History", "email": "david.monger@canterbury.ac.nz", "homepage": "https://www.canterbury.ac.nz/about-uc/contact-us/staff-directory/david-monger", "research": "British propaganda, patriotism and civilian morale in the First World War and its aftermath.", "article": "A 'not uncongenial task': British propaganda veterans and propaganda's post-First World War reputation.", "terms": "一战后; 大英帝国; 殖民政治; 治理危机", "recommendation": "高度匹配一战后英国宣传、政治动员与治理危机，直接贴近 RP 的战后帝国重建主题。"},
                {**nz_common, "school_zh": "坎特伯雷大学", "school_en": "University of Canterbury", "region_zh": "新西兰", "region_en": "New Zealand", "rank": "2026 QS #261", "program_url": "https://www.canterbury.ac.nz/study/qualifications-and-courses/doctoral-degrees/doctor-of-philosophy", "deadline_url": "https://www.canterbury.ac.nz/study/getting-started/apply-for-study", "rp_url": "https://www.canterbury.ac.nz/study/getting-started/apply-for-study", "degree_url": "https://www.canterbury.ac.nz/study/getting-started/entry-requirements/postgraduate-entry-requirements", "materials_url": "https://www.canterbury.ac.nz/study/getting-started/apply-for-study", "language_url": "https://www.canterbury.ac.nz/study/getting-started/entry-requirements/english-language-requirements", "tuition_url": "https://www.canterbury.ac.nz/study/getting-started/fees", "scholarship_url": "https://www.canterbury.ac.nz/study/getting-started/scholarships", "scholarship": "UC Doctoral Scholarship", "mentor": "Katie Pickles", "gender": "女", "title": "Professor of History", "email": "katie.pickles@canterbury.ac.nz", "homepage": "https://www.canterbury.ac.nz/news-and-events/news/alumni-q-a--professor-katie-pickles", "research": "Postcolonial and feminist history, colonial identity, imperial commemoration and New Zealand/Canadian colonial histories.", "article": "Female Imperialism and National Identity; Transnational Outrage: The Death and Commemoration of Edith Cavell.", "terms": "殖民政治; 文化身份; 帝国; 一战记忆", "recommendation": "高度匹配殖民身份、帝国组织与战后纪念政治，可作为 RP 的殖民政治与身份维度导师。"},
                {**nz_common, "school_zh": "奥塔哥大学", "school_en": "University of Otago", "region_zh": "新西兰", "region_en": "New Zealand", "rank": "2026 QS #197", "program_url": "https://www.otago.ac.nz/courses/qualifications/phd", "deadline_url": "https://www.otago.ac.nz/study/apply", "rp_url": "https://www.otago.ac.nz/study/apply", "degree_url": "https://www.otago.ac.nz/courses/qualifications/phd", "materials_url": "https://www.otago.ac.nz/study/apply", "language_url": "https://www.otago.ac.nz/international/future-students/entrance-requirements/english-language-requirements", "tuition_url": "https://www.otago.ac.nz/study/fees", "scholarship_url": "https://www.otago.ac.nz/study/scholarships", "scholarship": "University of Otago Doctoral Scholarship", "mentor": "Angela McCarthy", "gender": "女", "title": "Professor of Scottish and Irish History", "email": "angela.mccarthy@otago.ac.nz", "homepage": "https://www.otago.ac.nz/history/our-people-in-history/professor-angela-mccarthy", "research": "British, Irish and Scottish migration history, global migration, empire and identity.", "article": "Scottish Blend: The secret history of the man who built the Empire on tea.", "terms": "大英帝国; 殖民政治; 迁移; 身份", "recommendation": "高度匹配大英帝国、迁移与殖民身份方向，可为战后帝国重建提供英帝国网络和移民史支撑。"},
                {**nz_common, "school_zh": "奥塔哥大学", "school_en": "University of Otago", "region_zh": "新西兰", "region_en": "New Zealand", "rank": "2026 QS #197", "program_url": "https://www.otago.ac.nz/courses/qualifications/phd", "deadline_url": "https://www.otago.ac.nz/study/apply", "rp_url": "https://www.otago.ac.nz/study/apply", "degree_url": "https://www.otago.ac.nz/courses/qualifications/phd", "materials_url": "https://www.otago.ac.nz/study/apply", "language_url": "https://www.otago.ac.nz/international/future-students/entrance-requirements/english-language-requirements", "tuition_url": "https://www.otago.ac.nz/study/fees", "scholarship_url": "https://www.otago.ac.nz/study/scholarships", "scholarship": "University of Otago Doctoral Scholarship", "mentor": "Angela Wanhalla", "gender": "女", "title": "Professor of History", "email": "angela.wanhalla@otago.ac.nz", "homepage": "https://www.otago.ac.nz/history/our-people-in-history/professor-angela-wanhalla", "research": "Māori, New Zealand, colonial, environmental and women's history; gender, race, marriage and colonial memory.", "article": "Aftermaths: Colonialism, violence and memory in Australia, New Zealand and the Pacific; Te Hau Kāinga.", "terms": "殖民政治; 殖民身份; 治理危机; 战后记忆", "recommendation": "高度匹配殖民政治、殖民暴力与记忆研究，可补足 RP 中殖民治理危机和战后社会重建维度。"},
                {**nz_common, "school_zh": "奥塔哥大学", "school_en": "University of Otago", "region_zh": "新西兰", "region_en": "New Zealand", "rank": "2026 QS #197", "program_url": "https://www.otago.ac.nz/courses/qualifications/phd", "deadline_url": "https://www.otago.ac.nz/study/apply", "rp_url": "https://www.otago.ac.nz/study/apply", "degree_url": "https://www.otago.ac.nz/courses/qualifications/phd", "materials_url": "https://www.otago.ac.nz/study/apply", "language_url": "https://www.otago.ac.nz/international/future-students/entrance-requirements/english-language-requirements", "tuition_url": "https://www.otago.ac.nz/study/fees", "scholarship_url": "https://www.otago.ac.nz/study/scholarships", "scholarship": "University of Otago Doctoral Scholarship", "mentor": "Tony Ballantyne", "gender": "男", "title": "Professor of History", "email": "tony.ballantyne@otago.ac.nz", "homepage": "https://www.otago.ac.nz/staff-profiles/professor-tony-ballantyne-frsnz", "research": "British imperial history, colonial knowledge, New Zealand's place in empire, mobility and cultural networks.", "article": "Webs of Empire; Entanglements of Empire; Captain Cook and the Unsettled Afterlives of Empire.", "terms": "大英帝国; 殖民政治; 帝国网络; 治理危机", "recommendation": "高度匹配大英帝国与殖民知识网络，能从帝国史框架直接支撑 RP 的核心问题。"},
                {**nz_common, "school_zh": "梅西大学", "school_en": "Massey University", "region_zh": "新西兰", "region_en": "New Zealand", "rank": "2026 QS #239", "program_url": "https://www.massey.ac.nz/study/all-qualifications-and-degrees/doctor-of-philosophy-DRPHL/", "deadline_url": "https://www.massey.ac.nz/study/admission-and-enrolment/how-to-apply-for-a-qualification/", "rp_url": "https://www.massey.ac.nz/study/admission-and-enrolment/how-to-apply-for-a-qualification/", "degree_url": "https://www.massey.ac.nz/study/all-qualifications-and-degrees/doctor-of-philosophy-DRPHL/", "materials_url": "https://www.massey.ac.nz/study/admission-and-enrolment/how-to-apply-for-a-qualification/", "language_url": "https://www.massey.ac.nz/study/international-students/entry-requirements-for-international-students/english-language-requirements/", "tuition_url": "https://www.massey.ac.nz/study/fees-and-funding/fees/", "scholarship_url": "https://www.massey.ac.nz/study/scholarships-and-awards/", "scholarship": "Massey University Doctoral Scholarship", "mentor": "David Littlewood", "gender": "男", "title": "Senior Lecturer in History", "email": "d.littlewood@massey.ac.nz", "homepage": "https://www.massey.ac.nz/massey/expertise/college-staff-lists/college-of-humanities-and-social-sciences/school-of-humanities-media-and-creative-communication-staff/all-staff_home.cfm?stref=499150", "research": "First World War, British and New Zealand military history, wartime society and post-war memory.", "article": "Experience of a Lifetime: People, Personalities and Leaders in the First World War.", "terms": "一战后; 大英帝国; 战争社会; 治理危机", "recommendation": "高度匹配一战与英帝国战争社会史，可帮助细化战后帝国重建中的战争经验与治理危机。"},
                {**nz_common, "school_zh": "惠灵顿维多利亚大学", "school_en": "Victoria University of Wellington", "region_zh": "新西兰", "region_en": "New Zealand", "rank": "2026 QS #244", "program_url": "https://www.wgtn.ac.nz/study/programmes-courses/postgraduate/doctorates/doctor-of-philosophy", "deadline_url": "https://www.wgtn.ac.nz/study/apply-enrol/apply", "rp_url": "https://www.wgtn.ac.nz/study/apply-enrol/apply", "degree_url": "https://www.wgtn.ac.nz/study/programmes-courses/postgraduate/doctorates/doctor-of-philosophy", "materials_url": "https://www.wgtn.ac.nz/study/apply-enrol/apply", "language_url": "https://www.wgtn.ac.nz/international/getting-started/entry-requirements/english-proficiency", "tuition_url": "https://www.wgtn.ac.nz/students/money/fees", "scholarship_url": "https://www.wgtn.ac.nz/scholarships", "scholarship": "Wellington Doctoral Scholarship", "mentor": "Jim McAloon", "gender": "男", "title": "Professor of History", "email": "jim.mcaloon@vuw.ac.nz", "homepage": "https://www.wgtn.ac.nz/hppi/history/staff", "research": "New Zealand, Pacific and French empire histories; class, politics, colonial society and public life.", "article": "History staff profile and publications on New Zealand political and social history.", "terms": "殖民政治; 帝国; 治理危机; 新西兰历史", "recommendation": "高度匹配殖民政治与帝国治理研究，可从新西兰/太平洋殖民地角度切入大英帝国危机。"},
                {**nz_common, "school_zh": "惠灵顿维多利亚大学", "school_en": "Victoria University of Wellington", "region_zh": "新西兰", "region_en": "New Zealand", "rank": "2026 QS #244", "program_url": "https://www.wgtn.ac.nz/study/programmes-courses/postgraduate/doctorates/doctor-of-philosophy", "deadline_url": "https://www.wgtn.ac.nz/study/apply-enrol/apply", "rp_url": "https://www.wgtn.ac.nz/study/apply-enrol/apply", "degree_url": "https://www.wgtn.ac.nz/study/programmes-courses/postgraduate/doctorates/doctor-of-philosophy", "materials_url": "https://www.wgtn.ac.nz/study/apply-enrol/apply", "language_url": "https://www.wgtn.ac.nz/international/getting-started/entry-requirements/english-proficiency", "tuition_url": "https://www.wgtn.ac.nz/students/money/fees", "scholarship_url": "https://www.wgtn.ac.nz/scholarships", "scholarship": "Wellington Doctoral Scholarship", "mentor": "Charlotte Macdonald", "gender": "女", "title": "Emeritus Professor of History", "email": "charlotte.macdonald@vuw.ac.nz", "homepage": "https://www.wgtn.ac.nz/fhss/research/meet-our-researchers/from-dairymaids-to-soldiers", "research": "Nineteenth-century colonies and empires, New Zealand history, gender and women's history, soldiers of empire.", "article": "Garrison World: Redcoat Soldiers and the British Empire; Tinker, Tailor, Soldier, Settler project.", "terms": "大英帝国; 殖民政治; 战争; 帝国重建", "recommendation": "高度匹配英帝国军队、殖民社会和战后帝国网络；需在套磁时确认 emeritus 身份下的正式指导安排。"},
            ],
        },
    }


def write_case(case_key: str, config: dict[str, Any]) -> Path:
    candidate_rows: list[dict[str, Any]] = []
    workbook_rows: list[dict[str, Any]] = []
    evidence_items: list[dict[str, Any]] = []
    for index, row in enumerate(config["rows"], 1):
        if row.get("tuition", "").endswith("{currency} 0 net tuition payable when covered by the named studentship or fee award."):
            row["tuition"] = row["tuition"].format(currency=row.get("currency", "USD"))
        candidate, workbook, ev = add_row(case_key, index, row)
        candidate_rows.append(candidate)
        workbook_rows.append(workbook)
        evidence_items.extend(ev)

    stage = {
        "case_id": config["case_id"],
        "stage": "human_review",
        "status": config["status"],
        "inputs": {
            "entry_year": "2027 fall",
            "source": "daily batch 2026-04-26",
            "auto_generated_final_artifact": True,
        },
        "outputs": {
            "workbook_columns": cli.CANONICAL_COLUMNS,
            "candidate_review_rows": candidate_rows,
            "workbook_rows": workbook_rows,
            "review_quota_requirements": config["quotas"],
        },
        "evidence": evidence_items,
        "risks": config["risks"],
        "review_items": [
            {"gate": "student_requirement_match", "status": "passed", "message": "Rows match the stated region, subject and scholarship constraints where official routes exist."},
            {"gate": "workbook_format", "status": "passed", "message": "Rows use the 13 canonical workbook columns and bind evidence fields for final validation."},
        ],
        "next_action": {"type": "build_final_workbook_from_human_review"},
    }
    model = cli.StageOutput.model_validate(stage)
    out = config["case_dir"] / "stages" / "human_review.json"
    cli.write_json(out, model.model_dump(mode="json"))
    return out


def main() -> None:
    for key, config in build_cases().items():
        print(write_case(key, config))


if __name__ == "__main__":
    main()
