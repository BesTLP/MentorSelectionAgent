from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
import zipfile
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "mentor_selection_cli.py"
SPEC = importlib.util.spec_from_file_location("mentor_selection_cli", SCRIPT)
cli = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(cli)


class ContractTests(unittest.TestCase):
    def workbook_stage(self, cell_overrides: dict | None = None, evidence: list[dict] | None = None) -> cli.StageOutput:
        cells = {
            column: {"value": f"{column}-value", "evidence_fields": []}
            for column in cli.CANONICAL_COLUMNS
        }
        cells.update(
            {
                "学校名称（中英文）": {"value": "示例大学\nExample University", "evidence_fields": []},
                "2026QS综合排名": {"value": "65", "evidence_fields": []},
                "申请截止日期": {
                    "value": "仅供参考\nApplications may be submitted at any time.\nhttps://example.edu/apply",
                    "evidence_fields": ["deadline_description_example"],
                },
                "专业名称（中英文）": {"value": "Doctor of Philosophy\n哲学博士", "evidence_fields": []},
                "专业链接": {"value": "https://example.edu/program", "evidence_fields": []},
                "申请要求及材料": {
                    "value": (
                        "1.雅思：雅思总分：7.0 | 阅读：无 | 听力：无 | 口语：无 | 写作：无\n"
                        "来源链接：https://example.edu/language\n\n"
                        "2.托福：托福总分：100 | 阅读：无 | 听力：无 | 口语：无 | 写作：无\n"
                        "托福总分 from 21 January 2026：无 | 阅读：无 | 听力：无 | 口语：无 | 写作：无\n"
                        "来源链接：https://example.edu/language\n\n"
                        "3.学位和成绩要求：Admission requires a bachelor's degree.\n"
                        "https://example.edu/admissions\n\n"
                        "4.GRE & GMAT\n"
                        "不需要\n\n"
                        "5.具体申请材料，请见详情页\n"
                        "来源链接：https://example.edu/how-to-apply\n\n"
                    ),
                    "evidence_fields": [
                        "application_material_language",
                        "degree_requirement_example",
                        "application_material_documents",
                    ],
                },
                "RP字数要求": {
                    "value": "Your proposal should be no more than 2,000 words.\n信息来源：https://example.edu/rp",
                    "evidence_fields": ["rp_requirement_example"],
                },
                "导师研究方向（论文）": {
                    "value": (
                        "导师姓名：Example Mentor\n"
                        "性别：未明确\n"
                        "职称：Professor\n\n"
                        "*注：建议学生主要关注该导师：Macroeconomics, Public Finance\n\n"
                        "文章：\n"
                        "Example Mentor. (2025). The future of global economic power. Oxford Review of Economic Policy."
                    ),
                    "evidence_fields": ["mentor_research_example", "mentor_publication_example"],
                },
                "导师官网链接": {"value": "https://example.edu/mentor", "evidence_fields": []},
                "学费": {
                    "value": "2026/27 Full-time Overseas: GBP 12,345 per year.\nhttps://example.edu/fees",
                    "evidence_fields": ["tuition_example"],
                },
                "奖学金项目": {
                    "value": (
                        "仅供参考\n"
                        "Example Doctoral Scholarship\n"
                        "申请截止日期：2026-01-15\n"
                        "https://example.edu/scholarships\n"
                        "奖学金总链接：https://example.edu/funding"
                    ),
                    "evidence_fields": ["scholarship_deadline_example"],
                },
            }
        )
        if cell_overrides:
            for column, value in cell_overrides.items():
                cells[column] = value
        base_evidence = [
            {
                "field": "deadline_description_example",
                "content_mode": "verbatim",
                "cell_value": "Applications may be submitted at any time.",
                "source_url": "https://example.edu/apply",
                "source_excerpt": "Applications may be submitted at any time.",
                "checked_at": "2026-04-25",
                "confidence": "high",
            },
            {
                "field": "application_material_language",
                "content_mode": "verbatim",
                "cell_value": "IELTS requirement: 7.0",
                "source_url": "https://example.edu/language",
                "source_excerpt": "IELTS requirement: 7.0",
                "checked_at": "2026-04-25",
                "confidence": "high",
            },
            {
                "field": "degree_requirement_example",
                "content_mode": "verbatim",
                "cell_value": "Admission requires a bachelor's degree.",
                "source_url": "https://example.edu/admissions",
                "source_excerpt": "Admission requires a bachelor's degree.",
                "checked_at": "2026-04-25",
                "confidence": "high",
            },
            {
                "field": "application_material_documents",
                "content_mode": "verbatim",
                "cell_value": "具体申请材料，请见详情页",
                "source_url": "https://example.edu/how-to-apply",
                "source_excerpt": "具体申请材料，请见详情页",
                "checked_at": "2026-04-25",
                "confidence": "high",
            },
            {
                "field": "rp_requirement_example",
                "content_mode": "verbatim",
                "cell_value": "Your proposal should be no more than 2,000 words.",
                "source_url": "https://example.edu/rp",
                "source_excerpt": "Your proposal should be no more than 2,000 words.",
                "checked_at": "2026-04-25",
                "confidence": "high",
                "source_kind": "rp_guidance",
            },
            {
                "field": "scholarship_deadline_example",
                "content_mode": "normalized_from_source",
                "cell_value": "Example Doctoral Scholarship application deadline: 2026-01-15",
                "source_url": "https://example.edu/scholarships",
                "source_excerpt": "Example Doctoral Scholarship applications close on 15 January 2026.",
                "checked_at": "2026-04-25",
                "confidence": "high",
            },
            {
                "field": "tuition_example",
                "content_mode": "normalized_from_source",
                "cell_value": "2026/27 Full-time Overseas: GBP 12,345 per year.",
                "source_url": "https://example.edu/fees",
                "source_excerpt": "2026/27 Full-time Overseas GBP 12,345 per year.",
                "checked_at": "2026-04-25",
                "confidence": "high",
            },
            {
                "field": "mentor_research_example",
                "content_mode": "normalized_from_source",
                "cell_value": "Macroeconomics, Public Finance",
                "source_url": "https://example.edu/mentor",
                "source_excerpt": "Macroeconomics, Public Finance",
                "checked_at": "2026-04-25",
                "confidence": "high",
            },
            {
                "field": "mentor_publication_example",
                "content_mode": "normalized_from_source",
                "cell_value": "Example Mentor. (2025). The future of global economic power. Oxford Review of Economic Policy.",
                "source_url": "https://scholar.google.com/example",
                "source_excerpt": "The future of global economic power",
                "checked_at": "2026-04-25",
                "confidence": "high",
            },
        ]
        return cli.StageOutput.model_validate(
            {
                "case_id": "case-1",
                "stage": "human_review",
                "status": "waiting_human",
                "inputs": {},
                "outputs": {"workbook_columns": cli.CANONICAL_COLUMNS, "workbook_rows": [{"mentor_name": "Example Mentor", "cells": cells}]},
                "evidence": evidence or base_evidence,
                "risks": [],
                "review_items": [],
                "next_action": {},
            }
        )

    def test_valid_stage_output(self) -> None:
        stage = cli.StageOutput.model_validate(
            {
                "case_id": "case-1",
                "stage": "source_evidence",
                "status": "passed",
                "inputs": {},
                "outputs": {},
                "evidence": [
                    {
                        "field": "rp_requirement",
                        "content_mode": "verbatim",
                        "cell_value": "Your proposal should be two pages long",
                        "source_url": "https://example.edu",
                        "source_excerpt": "Your proposal should be two pages long",
                        "checked_at": "2026-04-25",
                        "confidence": "high",
                    }
                ],
                "risks": [],
                "review_items": [],
                "next_action": {},
            }
        )
        self.assertEqual(stage.evidence[0].content_mode, "verbatim")

    def test_invalid_content_mode_fails(self) -> None:
        with self.assertRaises(Exception):
            cli.EvidenceItem.model_validate(
                {
                    "field": "rp_requirement",
                    "content_mode": "summary",
                    "cell_value": "summarized",
                    "source_url": "https://example.edu",
                    "source_excerpt": "source",
                    "checked_at": "2026-04-25",
                    "confidence": "high",
                }
            )

    def test_field_policy_requires_rp_verbatim(self) -> None:
        with self.assertRaises(Exception):
            cli.EvidenceItem.model_validate(
                {
                    "field": "rp_requirement",
                    "content_mode": "normalized_from_source",
                    "cell_value": "two pages",
                    "source_url": "https://example.edu",
                    "source_excerpt": "Your proposal should be two pages long",
                    "checked_at": "2026-04-25",
                    "confidence": "high",
                }
            )

    def test_field_policy_allows_ielts_normalized(self) -> None:
        item = cli.EvidenceItem.model_validate(
            {
                "field": "ielts_score",
                "content_mode": "normalized_from_source",
                "cell_value": "雅思总分：6.5 | 阅读：6.5 | 听力：6.5 | 口语：6.5 | 写作：6.5",
                "source_url": "https://example.edu",
                "source_excerpt": "IELTS 6.5 overall with 6.5 in each component",
                "checked_at": "2026-04-25",
                "confidence": "high",
            }
        )
        self.assertEqual(item.content_mode, "normalized_from_source")

    def test_header_normalization(self) -> None:
        row = [
            "学校名称（中英文）",
            "2026 QS综合排名",
            "截止日期",
            "专业名称（中英文）",
            "专业链接",
            "申请要求及材料",
            "Statement of Purpose 字数要求",
            "导师研究方向(论文）",
            "推荐理由",
            "导师邮箱",
            "导师官网链接",
            "学费",
            "奖学金项目",
        ]
        self.assertEqual(cli.normalize_header_row(row), cli.CANONICAL_COLUMNS)

    def test_retry_limit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "case_manifest.json"
            cli.write_json(
                path,
                {
                    "case_id": "case-1",
                    "current_state": "selection_review",
                    "retry_count": 2,
                    "artifacts": {},
                    "history": [],
                },
            )
            with self.assertRaises(ValueError):
                cli.advance_manifest(path, "candidate_selection_retry", "again")

    def test_requirement_confirmation_gate(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "case_manifest.json"
            cli.write_json(
                path,
                {
                    "case_id": "case-1",
                    "current_state": "waiting_requirement_confirmation",
                    "retry_count": 0,
                    "artifacts": {},
                    "history": [],
                },
            )
            with self.assertRaises(ValueError):
                cli.advance_manifest(path, "candidate_selection", "try without confirmation")
            cli.confirm_requirements(path, "confirmed in chat")
            manifest = cli.advance_manifest(path, "candidate_selection", "after confirmation")
            self.assertEqual(manifest.current_state, "candidate_selection")

    def test_requirement_analysis_can_advance_when_clear_requirements_do_not_need_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "case_manifest.json"
            cli.write_json(
                path,
                {
                    "case_id": "case-1",
                    "current_state": "requirement_analysis",
                    "retry_count": 0,
                    "artifacts": {},
                    "history": [],
                },
            )
            manifest = cli.advance_manifest(path, "candidate_pool", "clear explicit requirements")
            self.assertEqual(manifest.current_state, "candidate_pool")

    def test_human_review_approval_gate(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "case_manifest.json"
            confirmed = Path(temp_dir) / "confirmed.json"
            confirmed.write_text("{}", encoding="utf-8")
            cli.write_json(
                path,
                {
                    "case_id": "case-1",
                    "current_state": "human_review",
                    "retry_count": 0,
                    "artifacts": {},
                    "history": [],
                },
            )
            with self.assertRaises(ValueError):
                cli.advance_manifest(path, "workbook_generation", "try without approval")
            cli.approve_human_review(path, confirmed, "approved in chat")
            manifest = cli.advance_manifest(path, "workbook_generation", "after approval")
            self.assertEqual(manifest.current_state, "workbook_generation")

    def test_enable_autonomous_mode_records_ai_decision_policy(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "case_manifest.json"
            cli.write_json(
                path,
                {
                    "case_id": "case-1",
                    "current_state": "initialized",
                    "retry_count": 0,
                    "artifacts": {},
                    "history": [],
                },
            )
            manifest = cli.enable_autonomous_mode(path, "AI decides all gates for this case")
            autonomous = manifest.artifacts["autonomous_mode"]
            self.assertTrue(autonomous["enabled"])
            self.assertEqual(autonomous["actor"], "ai_autonomous")
            self.assertEqual(autonomous["command"], "autonomous-mentor-selection")
            self.assertFalse(autonomous["requires_human_confirmation"])
            self.assertIn("AI decides all gates", autonomous["note"])
            self.assertEqual(manifest.history[-1]["state"], "initialized")
            self.assertEqual(manifest.history[-1]["event"], "autonomous_mode_enabled")

    def test_ai_autonomous_gate_decisions_require_explicit_mode(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "case_manifest.json"
            cli.write_json(
                path,
                {
                    "case_id": "case-1",
                    "current_state": "waiting_requirement_confirmation",
                    "retry_count": 0,
                    "artifacts": {},
                    "history": [],
                },
            )
            with self.assertRaisesRegex(ValueError, "autonomous mode"):
                cli.confirm_requirements(path, "AI self-confirmed", actor="ai_autonomous")

            cli.enable_autonomous_mode(path, "explicit non-interactive command")
            confirmed = cli.confirm_requirements(path, "AI self-confirmed", actor="ai_autonomous")
            self.assertEqual(confirmed.artifacts["requirement_confirmation"]["actor"], "ai_autonomous")

            review_path = Path(temp_dir) / "human_review_manifest.json"
            confirmed_json = Path(temp_dir) / "confirmed.json"
            confirmed_json.write_text("{}", encoding="utf-8")
            cli.write_json(
                review_path,
                {
                    "case_id": "case-1",
                    "current_state": "human_review",
                    "retry_count": 0,
                    "artifacts": {"autonomous_mode": confirmed.artifacts["autonomous_mode"]},
                    "history": [],
                },
            )
            approved = cli.approve_human_review(
                review_path,
                confirmed_json,
                "AI approved final workbook_rows",
                actor="ai_autonomous",
            )
            self.assertEqual(approved.artifacts["human_review"]["actor"], "ai_autonomous")

    def test_autonomous_command_file_declares_non_interactive_quality_gates(self) -> None:
        command = Path(__file__).resolve().parents[1] / "commands" / "autonomous-mentor-selection.md"
        text = command.read_text(encoding="utf-8")
        self.assertIn("description:", text)
        self.assertIn("Do not ask the user for confirmation", text)
        self.assertIn("enable-autonomous-mode", text)
        self.assertIn("candidate shortfall", text)
        self.assertIn("validate-workbook-content", text)

    def test_plugin_manifest_declares_browser_use_and_superpowers_dependencies(self) -> None:
        plugin_json = Path(__file__).resolve().parents[1] / ".codex-plugin" / "plugin.json"
        data = json.loads(plugin_json.read_text(encoding="utf-8-sig"))
        required = data["x-codex"]["requiredPlugins"]
        by_name = {item["name"]: item for item in required}
        self.assertEqual(by_name["browser-use"]["provider"], "openai-bundled")
        self.assertEqual(by_name["superpowers"]["provider"], "openai-curated")
        self.assertEqual(by_name["browser-use"]["onMissing"], "auto_install_or_block")
        self.assertEqual(by_name["superpowers"]["onMissing"], "auto_install_or_block")

    def test_plugin_dependency_check_detects_installed_and_missing_plugins(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            codex_home = Path(temp_dir)
            browser = codex_home / "plugins" / "cache" / "openai-bundled" / "browser-use" / "0.1.0-alpha1" / ".codex-plugin"
            browser.mkdir(parents=True)
            cli.write_json(browser / "plugin.json", {"name": "browser-use"})

            result = cli.check_required_plugins(codex_home=codex_home)

            self.assertEqual(result["installed"], ["browser-use"])
            self.assertEqual(result["missing"], ["superpowers"])
            self.assertFalse(result["ok"])

    def test_autonomous_skill_entry_is_discoverable(self) -> None:
        skill_dir = Path(__file__).resolve().parents[1] / "skills" / "autonomous-mentor-selection"
        skill = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        metadata = (skill_dir / "agents" / "openai.yaml").read_text(encoding="utf-8")
        self.assertIn("name: autonomous-mentor-selection", skill)
        self.assertIn("actor=ai_autonomous", skill)
        self.assertIn("validate-workbook-content", skill)
        self.assertIn("display_name: \"Autonomous Mentor Selection\"", metadata)

    def test_requirement_analysis_skill_avoids_reconfirming_explicit_requirements(self) -> None:
        skill = (
            Path(__file__).resolve().parents[1]
            / "skills"
            / "mentor-requirement-analysis"
            / "SKILL.md"
        ).read_text(encoding="utf-8")
        orchestrator = (
            Path(__file__).resolve().parents[1]
            / "skills"
            / "mentor-selection-agent"
            / "SKILL.md"
        ).read_text(encoding="utf-8")

        self.assertIn("default to PhD and do not ask for confirmation", skill)
        self.assertIn("Do not ask the user to reconfirm target count", skill)
        self.assertIn("Set `status` to `passed`", skill)
        self.assertIn("Do not create confirmation questions that merely restate clear brief content", skill)
        self.assertIn("structured requirement table", skill)
        self.assertIn("模块 / 字段 / 信息", skill)
        self.assertIn("Missing information stays blank", skill)
        self.assertIn("Do not generate `requirement-review.html`", skill)
        self.assertIn("The table is the only demand-source", skill)
        self.assertIn("explicit funding requirements", skill)
        self.assertIn("no-interdisciplinarity requirements", skill)
        self.assertIn("publication-recency gates", skill)
        self.assertIn("structured requirement table is complete", orchestrator)
        self.assertIn("Do not wait on a timed confirmation window", orchestrator)

    def test_subagent_fast_workflow_is_documented(self) -> None:
        skills_dir = Path(__file__).resolve().parents[1] / "skills"
        orchestrator = (skills_dir / "mentor-selection-agent" / "SKILL.md").read_text(encoding="utf-8")
        candidate = (skills_dir / "mentor-candidate-selection" / "SKILL.md").read_text(encoding="utf-8")
        source = (skills_dir / "mentor-source-evidence" / "SKILL.md").read_text(encoding="utf-8")
        workbook = (skills_dir / "mentor-workbook-generation" / "SKILL.md").read_text(encoding="utf-8")
        review = (skills_dir / "mentor-selection-review" / "SKILL.md").read_text(encoding="utf-8")
        human_review = (skills_dir / "mentor-human-review-pack" / "SKILL.md").read_text(encoding="utf-8")

        self.assertIn("## Subagent Fast Workflow", orchestrator)
        self.assertIn("2-4 read-only research subagents", orchestrator)
        self.assertIn("Main controller keeps final decisions", orchestrator)
        self.assertIn("do not ask the user to decide whether subagents should be turned on", orchestrator)
        self.assertIn("subagents use `gpt-5.5`", orchestrator)
        self.assertIn("Default subagent model is `gpt-5.5`", candidate)
        self.assertIn("subagents must not write stage JSON", candidate)
        self.assertIn("official links", candidate)
        self.assertIn("PhD/JSD/SJD route support", candidate)
        self.assertIn("recent-publication evidence from the last three years", candidate)
        self.assertIn("shortfall", candidate)
        self.assertIn("workbook_row_fragment", candidate)
        self.assertIn("workbook_row_fragment", source)
        self.assertIn("Main controller merges", workbook)
        self.assertIn("build-final-workbook", workbook)
        self.assertIn("validate-finalization-ready", workbook)
        self.assertIn("build-final-workbook-from-human-review", workbook)
        self.assertIn("default-approved-after-timeout", workbook)
        self.assertIn("workbook_rows before human-review", orchestrator)
        self.assertIn("2-minute human-review window", orchestrator)
        self.assertIn("final review subagent", review)
        self.assertIn("does not mutate candidate rows", review)
        self.assertIn("Generate human-review HTML by default", human_review)
        self.assertIn("Markdown only when explicitly requested", human_review)
        self.assertIn("120 seconds", human_review)

    def test_daily_batch_workflow_is_documented(self) -> None:
        skills_dir = Path(__file__).resolve().parents[1] / "skills"
        orchestrator = (skills_dir / "mentor-selection-agent" / "SKILL.md").read_text(encoding="utf-8")
        requirement = (skills_dir / "mentor-requirement-analysis" / "SKILL.md").read_text(encoding="utf-8")
        workbook = (skills_dir / "mentor-workbook-generation" / "SKILL.md").read_text(encoding="utf-8")
        autonomous = (skills_dir / "autonomous-mentor-selection" / "SKILL.md").read_text(encoding="utf-8")

        self.assertIn("## Daily Batch Workflow", orchestrator)
        self.assertIn("parse-daily-batch", orchestrator)
        self.assertIn("run-daily-batch", orchestrator)
        self.assertIn("needs_attention", orchestrator)
        self.assertIn("default must not block any student", orchestrator)
        self.assertIn("学生/第 k 轮/择导结果", orchestrator)
        self.assertIn("exclusion_policy", orchestrator)
        self.assertIn("mentor_rounds_to_avoid", orchestrator)
        self.assertIn("one structured requirement table per student", requirement)
        self.assertIn("default-approved-after-timeout 120", workbook)
        self.assertIn("does not create `.preview.xlsx`", workbook)
        self.assertIn("needs_attention", autonomous)

    def test_human_review_pack_ignores_legacy_selected_candidates(self) -> None:
        stage = cli.StageOutput.model_validate(
            {
                "case_id": "case-1",
                "stage": "candidate_selection",
                "status": "passed",
                "inputs": {},
                "outputs": {
                    "selected_candidates": [
                        {
                            "school": "University of Otago",
                            "program": "PhD in History",
                            "mentor_name": "Example Mentor",
                            "recommendation": "Strong match",
                        }
                    ]
                },
                "evidence": [],
                "risks": [],
                "review_items": [],
                "next_action": {},
            }
        )
        markdown = cli.render_human_review(stage)
        self.assertIn("Candidate Review Rows", markdown)
        self.assertIn("无 Candidate Review Rows", markdown)
        self.assertNotIn("Example Mentor", markdown)

    def test_human_review_pack_does_not_render_workbook_rows(self) -> None:
        stage = cli.StageOutput.model_validate(
            {
                "case_id": "case-1",
                "stage": "human_review",
                "status": "waiting_human",
                "inputs": {},
                "outputs": {
                    "student_anchor": {"primary_background_anchor": "History MA"},
                    "workbook_columns": ["RP字数要求", "导师官网链接", "学费"],
                    "workbook_rows": [
                        {
                            "row_id": "wr01",
                            "candidate_id": "c01",
                            "mentor_name": "Example Mentor",
                            "decision": "pending_human_review",
                            "cells": {
                                "导师官网链接": {
                                    "value": "https://example.edu/mentor",
                                    "evidence_fields": ["mentor_homepage_c01"],
                                },
                                "RP字数要求": {
                                    "value": "Your statement must be one page.",
                                    "evidence_fields": ["rp_requirement_school"],
                                },
                                "学费": {
                                    "value": "2026 | Full-time | NZD 8000",
                                    "evidence_fields": ["tuition_school"],
                                },
                            },
                        }
                    ],
                },
                "evidence": [
                    {
                        "field": "mentor_homepage_c01",
                        "content_mode": "normalized_from_source",
                        "cell_value": "https://example.edu/mentor",
                        "source_url": "https://example.edu/mentor",
                        "source_excerpt": "Example Mentor",
                        "checked_at": "2026-04-25",
                        "confidence": "high",
                    },
                    {
                        "field": "rp_requirement_school",
                        "content_mode": "verbatim",
                        "cell_value": "Your statement must be one page.",
                        "source_url": "https://example.edu/apply",
                        "source_excerpt": "Your statement must be one page.",
                        "checked_at": "2026-04-25",
                        "confidence": "high",
                    },
                    {
                        "field": "tuition_school",
                        "content_mode": "normalized_from_source",
                        "cell_value": "2026 | Full-time | NZD 8000",
                        "source_url": "https://example.edu/fees",
                        "source_excerpt": "Tuition fees",
                        "checked_at": "2026-04-25",
                        "confidence": "high",
                    },
                ],
                "risks": [],
                "review_items": [],
                "next_action": {},
            }
        )
        markdown = cli.render_human_review(stage)
        self.assertIn("Candidate Review Rows", markdown)
        self.assertIn("无 Candidate Review Rows", markdown)
        self.assertNotIn("Workbook Draft Rows", markdown)
        self.assertNotIn("导师官网链接", markdown)
        self.assertNotIn("https://example.edu/mentor", markdown)
        self.assertNotIn("rp_requirement_school", markdown)
        self.assertNotIn("pending_human_review", markdown)
        self.assertNotIn("2026 &#124; Full-time &#124; NZD 8000", markdown)

    def test_candidate_pool_requires_seeded_mentor_review_rows(self) -> None:
        stage = cli.StageOutput.model_validate(
            {
                "case_id": "case-1",
                "stage": "candidate_pool",
                "status": "waiting_human",
                "inputs": {},
                "outputs": {
                    "recall_plan": {
                        "confirmed_user_terms": ["autism"],
                        "allowed_term_variants": {"autism": ["autism", "ASD"]},
                        "required_surfaces": ["department faculty directory"],
                        "required_surfaces_completed": True,
                        "mentor_level_surfaces_completed": True,
                        "source_workbook_first": True,
                        "source_workbook_policy": "required_first_recall_reference",
                    },
                    "recall_coverage": {
                        "checked_surfaces": ["source workbook first recall", "user seeded mentor page"],
                        "search_audit_rows": [
                            {
                                "surface_id": "source-workbook-seeded",
                                "surface_type": "source_workbook",
                                "source_workbook_path": "plugins/mentor-selection-agent/knowledge/source-workbooks/总表/example.xlsx",
                                "url_or_query": "plugins/mentor-selection-agent/knowledge/source-workbooks/总表/example.xlsx",
                                "terms_used": ["autism"],
                                "status": "completed",
                                "candidate_names_found": ["Seed Mentor"],
                                "candidate_ids_created": ["seed-mentor"],
                                "hard_rejected_names": [],
                                "checked_at": "2026-04-25",
                                "evidence_fields": ["source_workbook_seed"],
                            }
                        ],
                    },
                    "user_seeded_mentors": [
                        {"mentor_name": "Seed Mentor", "url": "https://example.edu/seed"},
                        {"mentor_name": "Seed Mentor", "url": "https://example.edu/seed"},
                    ],
                    "candidate_review_rows": [
                        {
                            "candidate_id": "seed-mentor",
                            "mentor_name": "Seed Mentor",
                            "mentor_homepage_url": "https://example.edu/seed",
                            "school": "Example University",
                            "seeded_by_user": True,
                            "provided_urls": ["https://example.edu/seed"],
                            "review_decision": "deferred",
                            "fit_level": "medium",
                            "non_selection_reason": "Research direction is adjacent but not strong enough for final workbook_rows.",
                            "evidence_fields": ["seed_review"],
                        }
                    ],
                },
                "evidence": [
                    {
                        "field": "source_workbook_seed",
                        "content_mode": "reasoned_by_ai",
                        "cell_value": "Seed Mentor was recalled from the internal total table.",
                        "source_url": "file://plugins/mentor-selection-agent/knowledge/source-workbooks/总表/example.xlsx",
                        "source_excerpt": "Seed Mentor",
                        "checked_at": "2026-04-25",
                        "confidence": "medium",
                    },
                    {
                        "field": "seed_review",
                        "content_mode": "reasoned_by_ai",
                        "cell_value": "Seed Mentor deferred with reason.",
                        "source_url": "https://example.edu/seed",
                        "source_excerpt": "Seed Mentor research areas",
                        "checked_at": "2026-04-25",
                        "confidence": "high",
                    }
                ],
                "risks": [],
                "review_items": [],
                "next_action": {},
            }
        )
        row = stage.outputs["candidate_review_rows"][0]
        self.assertEqual(row["provided_count"], 2)
        self.assertEqual(row["provided_urls"], ["https://example.edu/seed"])
        self.assertEqual(row["mentor_homepage_url"], "https://example.edu/seed")

    def test_candidate_pool_requires_mentor_homepage_url(self) -> None:
        with self.assertRaisesRegex(ValueError, "mentor_homepage_url"):
            cli.StageOutput.model_validate(
                {
                    "case_id": "case-1",
                    "stage": "candidate_pool",
                    "status": "waiting_human",
                    "inputs": {},
                    "outputs": {
                        "candidate_review_rows": [
                            {
                                "candidate_id": "seed-mentor",
                                "mentor_name": "Seed Mentor",
                                "school": "Example University",
                                "seeded_by_user": False,
                                "review_decision": "selected",
                                "fit_level": "high",
                                "matched_user_terms": ["autism"],
                                "selection_reason": "Selected because the official profile matches autism.",
                                "selection_evidence_fields": ["seed_review"],
                                "homepage_scope": "individual_profile",
                                "homepage_verified": True,
                                "evidence_fields": ["seed_review"],
                            }
                        ]
                    },
                    "evidence": [
                        {
                            "field": "seed_review",
                            "content_mode": "reasoned_by_ai",
                            "cell_value": "Seed Mentor selected.",
                            "source_url": "https://example.edu/seed",
                            "source_excerpt": "Seed Mentor research areas",
                            "checked_at": "2026-04-25",
                            "confidence": "high",
                        }
                    ],
                    "risks": [],
                    "review_items": [],
                    "next_action": {},
                }
            )

    def selected_candidate_pool_data(
        self,
        row_overrides: dict | None = None,
        output_overrides: dict | None = None,
    ) -> dict:
        row = {
            "candidate_id": "seed-mentor",
            "mentor_name": "Seed Mentor",
            "mentor_homepage_url": "https://example.edu/people/seed-mentor",
            "school": "Example University",
            "candidate_source": "mixed",
            "seeded_by_user": False,
            "review_decision": "selected",
            "fit_level": "high",
            "matched_user_terms": ["autism"],
            "selection_reason": "Selected because the official profile explicitly lists autism research matching the confirmed user scope.",
            "selection_evidence_fields": ["seed_profile"],
            "homepage_scope": "individual_profile",
            "homepage_verified": True,
            "evidence_fields": ["seed_profile"],
        }
        if row_overrides:
            row.update(row_overrides)
        outputs = {
            "target_count": 1,
            "selected_count": 1,
            "recall_plan": {
                "confirmed_user_terms": ["autism"],
                "allowed_term_variants": {"autism": ["autism", "ASD", "autism spectrum disorder"]},
                "required_surfaces": ["department faculty directory", "individual mentor profile"],
                "required_surfaces_completed": True,
                "mentor_level_surfaces_completed": True,
                "source_workbook_first": True,
                "source_workbook_policy": "required_first_recall_reference",
            },
            "recall_coverage": {
                "checked_surfaces": ["source workbook first recall", "official mentor profile"],
                "search_audit_rows": [
                    {
                        "surface_id": "source-workbook-example",
                        "surface_type": "source_workbook",
                        "source_workbook_path": "plugins/mentor-selection-agent/knowledge/source-workbooks/总表/example.xlsx",
                        "url_or_query": "plugins/mentor-selection-agent/knowledge/source-workbooks/总表/example.xlsx",
                        "terms_used": ["autism"],
                        "status": "completed",
                        "candidate_names_found": ["Seed Mentor"],
                        "candidate_ids_created": ["seed-mentor"],
                        "hard_rejected_names": [],
                        "checked_at": "2026-04-25",
                        "evidence_fields": ["source_workbook_seed"],
                    },
                    {
                        "surface_id": "official-profile-seed",
                        "surface_type": "official_surface",
                        "url_or_query": "https://example.edu/people/seed-mentor",
                        "terms_used": ["autism"],
                        "status": "completed",
                        "candidate_names_found": ["Seed Mentor"],
                        "candidate_ids_created": ["seed-mentor"],
                        "hard_rejected_names": [],
                        "checked_at": "2026-04-25",
                        "evidence_fields": ["seed_profile"],
                    },
                ],
            },
            "candidate_review_rows": [row],
        }
        if output_overrides:
            outputs.update(output_overrides)
        return {
            "case_id": "case-1",
            "stage": "candidate_pool",
            "status": "passed",
            "inputs": {},
            "outputs": outputs,
            "evidence": [
                {
                    "field": "seed_profile",
                    "content_mode": "verbatim",
                    "cell_value": "Seed Mentor researches autism.",
                    "source_url": "https://example.edu/people/seed-mentor",
                    "source_excerpt": "Seed Mentor researches autism.",
                    "checked_at": "2026-04-25",
                    "confidence": "high",
                },
                {
                    "field": "source_workbook_seed",
                    "content_mode": "reasoned_by_ai",
                    "cell_value": "Seed Mentor was recalled from the internal total table.",
                    "source_url": "file://plugins/mentor-selection-agent/knowledge/source-workbooks/总表/example.xlsx",
                    "source_excerpt": "Seed Mentor",
                    "checked_at": "2026-04-25",
                    "confidence": "medium",
                },
            ],
            "risks": [],
            "review_items": [],
            "next_action": {},
        }

    def add_example_surface_matrix(self, data: dict, *, missing_surface: str | None = None) -> None:
        required_surface_types = ["source_workbook", "faculty_directory", "people_search"]
        if missing_surface:
            required_surface_types = [
                surface_type for surface_type in required_surface_types if surface_type != missing_surface
            ]
        data["outputs"]["recall_plan"].update(
            {
                "target_schools": ["Example University"],
                "school_recall_policy": "full_recall_before_quota_selection",
                "quota_stop_policy": "never_stop_at_quota_complete_required_surfaces",
                "required_surface_types": required_surface_types,
            }
        )
        data["outputs"]["recall_coverage"]["search_audit_rows"] = [
            data["outputs"]["recall_coverage"]["search_audit_rows"][0],
            data["outputs"]["recall_coverage"]["search_audit_rows"][1],
            {
                "surface_id": "faculty-directory-example",
                "surface_type": "faculty_directory",
                "url_or_query": "https://example.edu/faculty?query=autism",
                "terms_used": ["autism"],
                "status": "completed",
                "candidate_names_found": ["Seed Mentor"],
                "candidate_ids_created": ["seed-mentor"],
                "hard_rejected_names": [],
                "checked_at": "2026-04-25",
                "evidence_fields": ["seed_profile"],
            },
            {
                "surface_id": "people-search-example",
                "surface_type": "people_search",
                "url_or_query": "https://example.edu/search?q=autism",
                "terms_used": ["autism"],
                "status": "no_match",
                "candidate_names_found": [],
                "candidate_ids_created": [],
                "hard_rejected_names": [],
                "no_match_reason": "People search returned no additional mentor-level matches beyond the faculty directory.",
                "checked_at": "2026-04-25",
                "evidence_fields": [],
            },
        ]
        surface_statuses = [
            {
                "surface_type": "source_workbook",
                "status": "completed",
                "search_audit_row_ids": ["source-workbook-example"],
                "candidate_ids_created": ["seed-mentor"],
            },
            {
                "surface_type": "faculty_directory",
                "status": "completed",
                "search_audit_row_ids": ["faculty-directory-example"],
                "candidate_ids_created": ["seed-mentor"],
            },
        ]
        if missing_surface != "people_search":
            surface_statuses.append(
                {
                    "surface_type": "people_search",
                    "status": "no_match",
                    "search_audit_row_ids": ["people-search-example"],
                    "candidate_ids_created": [],
                    "no_match_reason": "People search returned no additional mentor-level matches beyond the faculty directory.",
                }
            )
        data["outputs"]["recall_coverage"]["school_recall_rows"] = [
            {
                "school": "Example University",
                "required_surfaces_completed": True,
                "mentor_level_surfaces_completed": True,
                "checked_surfaces": ["source workbook", "faculty directory", "people search"],
                "candidate_ids_created": ["seed-mentor"],
                "surface_statuses": surface_statuses,
                "open_issues": [],
            }
        ]

    def test_candidate_pool_rejects_selected_without_selection_reason(self) -> None:
        with self.assertRaisesRegex(ValueError, "selection_reason"):
            cli.StageOutput.model_validate(
                self.selected_candidate_pool_data({"selection_reason": ""})
            )

    def test_candidate_pool_rejects_selected_without_matched_user_terms(self) -> None:
        with self.assertRaisesRegex(ValueError, "matched_user_terms"):
            cli.StageOutput.model_validate(
                self.selected_candidate_pool_data({"matched_user_terms": []})
            )

    def test_candidate_pool_rejects_selected_terms_outside_allowed_variants(self) -> None:
        with self.assertRaisesRegex(ValueError, "matched_user_terms"):
            cli.StageOutput.model_validate(
                self.selected_candidate_pool_data({"matched_user_terms": ["clinical psychology"]})
            )

    def test_candidate_pool_rejects_phd_target_selected_without_supervision_evidence(self) -> None:
        data = self.selected_candidate_pool_data(
            output_overrides={
                "recall_plan": {
                    "confirmed_user_terms": ["autism"],
                    "allowed_term_variants": {"autism": ["autism", "ASD", "autism spectrum disorder"]},
                    "required_surfaces": ["department faculty directory", "individual mentor profile"],
                    "required_surfaces_completed": True,
                    "mentor_level_surfaces_completed": True,
                    "source_workbook_first": True,
                    "source_workbook_policy": "required_first_recall_reference",
                    "target_degree_type": "PhD",
                    "phd_supervision_required": True,
                }
            }
        )

        with self.assertRaisesRegex(ValueError, "PhD supervision"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_accepts_phd_target_selected_with_supervision_evidence(self) -> None:
        data = self.selected_candidate_pool_data(
            {
                "phd_supervision_verified": True,
                "phd_supervision_evidence_fields": ["seed_phd_supervision"],
            },
            output_overrides={
                "recall_plan": {
                    "confirmed_user_terms": ["autism"],
                    "allowed_term_variants": {"autism": ["autism", "ASD", "autism spectrum disorder"]},
                    "required_surfaces": ["department faculty directory", "individual mentor profile"],
                    "required_surfaces_completed": True,
                    "mentor_level_surfaces_completed": True,
                    "source_workbook_first": True,
                    "source_workbook_policy": "required_first_recall_reference",
                    "target_degree_type": "PhD",
                    "phd_supervision_required": True,
                }
            },
        )
        data["evidence"].append(
            {
                "field": "seed_phd_supervision",
                "content_mode": "verbatim",
                "cell_value": "Seed Mentor is accepting PhD students.",
                "source_url": "https://example.edu/graduate/phd-supervisors",
                "source_excerpt": "Seed Mentor is accepting PhD students.",
                "checked_at": "2026-04-25",
                "confidence": "high",
            }
        )

        stage = cli.StageOutput.model_validate(data)

        self.assertEqual(stage.status, "passed")

    def test_candidate_pool_rejects_selected_faculty_directory_homepage(self) -> None:
        with self.assertRaisesRegex(ValueError, "faculty_directory_page"):
            cli.StageOutput.model_validate(
                self.selected_candidate_pool_data(
                    {
                        "mentor_homepage_url": "https://example.edu/faculty",
                        "homepage_scope": "faculty_directory_page",
                    }
                )
            )

    def test_candidate_pool_rejects_missing_school_name(self) -> None:
        data = self.selected_candidate_pool_data()
        del data["outputs"]["candidate_review_rows"][0]["school"]
        with self.assertRaisesRegex(ValueError, "school"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_route_placeholder_as_candidate_row(self) -> None:
        with self.assertRaisesRegex(ValueError, "mentor-level records"):
            cli.StageOutput.model_validate(
                self.selected_candidate_pool_data(
                    {
                        "mentor_name": "UCLA Cinema & Media Studies PhD route",
                        "review_decision": "deferred",
                        "fit_level": "medium",
                        "non_selection_reason": "Route needs more mentor-level research.",
                        "evidence_fields": ["seed_profile"],
                    }
                )
            )

    def test_candidate_pool_rejects_incomplete_recall_plan_even_when_count_met(self) -> None:
        data = self.selected_candidate_pool_data()
        data["outputs"]["recall_plan"]["required_surfaces_completed"] = False
        with self.assertRaisesRegex(ValueError, "required_surfaces_completed"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_incomplete_mentor_level_recall_when_count_met(self) -> None:
        data = self.selected_candidate_pool_data()
        data["outputs"]["recall_plan"]["mentor_level_surfaces_completed"] = False
        with self.assertRaisesRegex(ValueError, "mentor_level_surfaces_completed"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_requires_mentor_level_recall_field(self) -> None:
        data = self.selected_candidate_pool_data()
        del data["outputs"]["recall_plan"]["mentor_level_surfaces_completed"]
        with self.assertRaisesRegex(ValueError, "mentor_level_surfaces_completed"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_historical_results_as_passed_recall_source(self) -> None:
        data = self.selected_candidate_pool_data()
        data["inputs"]["historical_result_used_as_recall_only"] = (
            "plugins/mentor-selection-agent/knowledge/historical-results/2026.1/example.xlsx"
        )
        with self.assertRaisesRegex(ValueError, "historical-results"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_allows_total_table_as_recall_reference(self) -> None:
        data = self.selected_candidate_pool_data()
        data["inputs"]["source_workbook_reference"] = (
            "plugins/mentor-selection-agent/knowledge/source-workbooks/总表/example.xlsx"
        )
        stage = cli.StageOutput.model_validate(data)
        self.assertEqual(stage.status, "passed")

    def test_candidate_pool_requires_source_workbook_first_flag(self) -> None:
        data = self.selected_candidate_pool_data()
        data["outputs"]["recall_plan"]["source_workbook_first"] = False
        with self.assertRaisesRegex(ValueError, "source_workbook_first"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_requires_source_workbook_audit_row(self) -> None:
        data = self.selected_candidate_pool_data()
        data["outputs"]["recall_coverage"]["search_audit_rows"] = [
            data["outputs"]["recall_coverage"]["search_audit_rows"][1]
        ]
        with self.assertRaisesRegex(ValueError, "source_workbook"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_source_workbook_after_official_surface(self) -> None:
        data = self.selected_candidate_pool_data()
        data["outputs"]["recall_coverage"]["search_audit_rows"] = list(
            reversed(data["outputs"]["recall_coverage"]["search_audit_rows"])
        )
        with self.assertRaisesRegex(ValueError, "before official"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_unprocessed_search_audit_candidate(self) -> None:
        data = self.selected_candidate_pool_data()
        data["outputs"]["recall_coverage"]["search_audit_rows"][0]["candidate_names_found"] = [
            "Unprocessed Mentor"
        ]
        with self.assertRaisesRegex(ValueError, "unprocessed candidates"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_accepts_source_workbook_hard_rejected_candidate(self) -> None:
        data = self.selected_candidate_pool_data()
        data["outputs"]["recall_coverage"]["search_audit_rows"][0]["candidate_names_found"] = [
            "Hard Rejected Mentor"
        ]
        data["outputs"]["recall_coverage"]["search_audit_rows"][0]["hard_rejected_names"] = [
            "Hard Rejected Mentor"
        ]
        stage = cli.StageOutput.model_validate(data)
        self.assertEqual(stage.status, "passed")

    def test_candidate_pool_rejects_source_workbook_no_match_without_reason(self) -> None:
        data = self.selected_candidate_pool_data()
        audit = data["outputs"]["recall_coverage"]["search_audit_rows"][0]
        audit["candidate_names_found"] = []
        audit["candidate_ids_created"] = []
        with self.assertRaisesRegex(ValueError, "no_match_reason"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_needs_research_when_passed(self) -> None:
        data = self.selected_candidate_pool_data(
            {
                "review_decision": "needs_research",
                "fit_level": "unknown",
                "non_selection_reason": "Official mentor page still needs verification.",
                "selection_reason": None,
                "matched_user_terms": [],
                "selection_evidence_fields": [],
            }
        )
        with self.assertRaisesRegex(ValueError, "needs_research"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_selected_evidence_from_source_workbook(self) -> None:
        data = self.selected_candidate_pool_data(
            {"selection_evidence_fields": ["source_workbook_seed"]}
        )
        with self.assertRaisesRegex(ValueError, "official current-source evidence"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_selected_evidence_from_historical_results(self) -> None:
        data = self.selected_candidate_pool_data()
        data["evidence"][0]["source_url"] = (
            "file://plugins/mentor-selection-agent/knowledge/historical-results/2026.1/example.xlsx"
        )
        with self.assertRaisesRegex(ValueError, "official current-source evidence"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_fast_workbook_allows_target_schools_without_surface_matrix(self) -> None:
        data = self.selected_candidate_pool_data()
        data["outputs"]["recall_plan"]["target_schools"] = ["Example University"]

        stage = cli.StageOutput.model_validate(data)
        self.assertEqual(stage.status, "passed")

    def test_candidate_pool_full_audit_requires_school_full_recall_policy_for_target_schools(self) -> None:
        data = self.selected_candidate_pool_data()
        data["outputs"]["recall_plan"].update(
            {"workflow_mode": "full_audit", "target_schools": ["Example University"]}
        )

        with self.assertRaisesRegex(ValueError, "school_recall_policy"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_passed_before_each_target_school_full_recall(self) -> None:
        data = self.selected_candidate_pool_data()
        data["outputs"]["recall_plan"].update(
            {
                "target_schools": ["Example University"],
                "school_recall_policy": "full_recall_before_quota_selection",
                "quota_stop_policy": "never_stop_at_quota_complete_required_surfaces",
                "required_surface_types": ["source_workbook", "faculty_directory", "people_search"],
            }
        )
        data["outputs"]["recall_coverage"]["school_recall_rows"] = [
            {
                "school": "Example University",
                "required_surfaces_completed": False,
                "mentor_level_surfaces_completed": True,
                "checked_surfaces": ["source workbook", "official mentor profile"],
                "candidate_ids_created": ["seed-mentor"],
                "open_issues": ["department faculty directory still needs full sweep"],
            }
        ]

        with self.assertRaisesRegex(ValueError, "full school recall"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_accepts_target_school_after_full_recall(self) -> None:
        data = self.selected_candidate_pool_data()
        self.add_example_surface_matrix(data)

        stage = cli.StageOutput.model_validate(data)
        self.assertEqual(stage.status, "passed")

    def test_candidate_pool_rejects_target_school_without_required_surface_types(self) -> None:
        data = self.selected_candidate_pool_data()
        data["outputs"]["recall_plan"].update(
            {
                "target_schools": ["Example University"],
                "school_recall_policy": "full_recall_before_quota_selection",
                "quota_stop_policy": "never_stop_at_quota_complete_required_surfaces",
            }
        )
        data["outputs"]["recall_coverage"]["school_recall_rows"] = [
            {
                "school": "Example University",
                "required_surfaces_completed": True,
                "mentor_level_surfaces_completed": True,
                "checked_surfaces": ["source workbook", "faculty directory", "people search"],
                "candidate_ids_created": ["seed-mentor"],
                "surface_statuses": [],
                "open_issues": [],
            }
        ]

        with self.assertRaisesRegex(ValueError, "required_surface_types"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_surface_matrix_missing_required_surface(self) -> None:
        data = self.selected_candidate_pool_data()
        self.add_example_surface_matrix(data)
        data["outputs"]["recall_coverage"]["school_recall_rows"][0]["surface_statuses"] = [
            item
            for item in data["outputs"]["recall_coverage"]["school_recall_rows"][0]["surface_statuses"]
            if item["surface_type"] != "people_search"
        ]

        with self.assertRaisesRegex(ValueError, "surface_statuses missing required surfaces"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_surface_no_match_without_reason(self) -> None:
        data = self.selected_candidate_pool_data()
        self.add_example_surface_matrix(data)
        surface = data["outputs"]["recall_coverage"]["school_recall_rows"][0]["surface_statuses"][2]
        surface.pop("no_match_reason")

        with self.assertRaisesRegex(ValueError, "no_match_reason"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_generic_official_surface_as_matrix_evidence(self) -> None:
        data = self.selected_candidate_pool_data()
        self.add_example_surface_matrix(data)
        data["outputs"]["recall_coverage"]["school_recall_rows"][0]["surface_statuses"][1][
            "search_audit_row_ids"
        ] = ["official-profile-seed"]

        with self.assertRaisesRegex(ValueError, "generic official_surface"):
            cli.StageOutput.model_validate(data)

    def test_candidate_pool_rejects_school_recall_row_missing_same_school_candidate(self) -> None:
        data = self.selected_candidate_pool_data()
        self.add_example_surface_matrix(data)
        data["outputs"]["candidate_review_rows"].append(
            {
                "candidate_id": "same-school-strong-match",
                "mentor_name": "Same School Strong Match",
                "mentor_homepage_url": "https://example.edu/people/same-school-strong-match",
                "school": "Example University",
                "candidate_source": "official_surface",
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["autism"],
                "selection_reason": "Selected because this same-school official profile also lists autism research.",
                "selection_evidence_fields": ["same_school_profile"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["same_school_profile"],
            }
        )
        data["evidence"].append(
            {
                "field": "same_school_profile",
                "content_mode": "verbatim",
                "cell_value": "Same School Strong Match researches autism.",
                "source_url": "https://example.edu/people/same-school-strong-match",
                "source_excerpt": "Same School Strong Match researches autism.",
                "checked_at": "2026-04-25",
                "confidence": "high",
            }
        )

        with self.assertRaisesRegex(ValueError, "candidate_ids_created missing candidate ids"):
            cli.StageOutput.model_validate(data)

    def test_zhou_xuan_first_candidate_pool_fails_surface_matrix_regression(self) -> None:
        path = Path("cases/zhou-xuan-2027fall-computational-communication/stages/candidate_pool.json")
        if not path.exists():
            self.skipTest("zhou-xuan candidate_pool regression fixture is not present")

        with self.assertRaisesRegex(ValueError, "required_surface_types|surface_statuses"):
            cli.load_stage(path)

    def test_zhou_xuan_retry_candidate_pool_passes_surface_matrix_regression(self) -> None:
        path = Path("cases/zhou-xuan-2027fall-computational-communication/stages/candidate_pool.retry1.json")
        if not path.exists():
            self.skipTest("zhou-xuan retry candidate_pool regression fixture is not present")

        stage = cli.load_stage(path)
        self.assertEqual(stage.status, "waiting_human")

    def test_candidate_pool_needs_revision_can_record_incomplete_zero_recall(self) -> None:
        data = self.selected_candidate_pool_data()
        data["status"] = "needs_revision"
        data["outputs"]["candidate_review_rows"] = []
        data["outputs"]["recall_plan"]["required_surfaces_completed"] = False
        data["outputs"]["recall_coverage"] = {
            "checked_surfaces": [
                "historical-results direct use detected before official zero-recall was completed"
            ],
            "search_audit_rows": [
                {
                    "surface_id": "source-workbook-zero-recall",
                    "surface_type": "source_workbook",
                    "source_workbook_path": "plugins/mentor-selection-agent/knowledge/source-workbooks/总表/example.xlsx",
                    "url_or_query": "plugins/mentor-selection-agent/knowledge/source-workbooks/总表/example.xlsx",
                    "terms_used": ["autism"],
                    "status": "no_match",
                    "candidate_names_found": [],
                    "candidate_ids_created": [],
                    "hard_rejected_names": [],
                    "no_match_reason": "No matching mentor rows were found before restart.",
                    "checked_at": "2026-04-25",
                    "evidence_fields": [],
                }
            ],
            "correction": "Restart candidate recall from official sources only.",
        }
        data["evidence"] = []
        stage = cli.StageOutput.model_validate(data)
        self.assertEqual(stage.status, "needs_revision")

    def test_human_review_pack_renders_candidate_rows_only(self) -> None:
        stage = cli.StageOutput.model_validate(self.selected_candidate_pool_data())
        markdown = cli.render_human_review(stage)
        self.assertIn("Candidate Review Rows", markdown)
        self.assertIn("## Example University", markdown)
        self.assertIn("| Review | Human Status | Type | Mentor | Homepage | Fit | Matched Terms | Reason | Human Reason | Evidence | Source |", markdown)
        self.assertNotIn("| Type | School | Mentor |", markdown)
        self.assertIn("Matched Terms", markdown)
        self.assertIn("Reason", markdown)
        self.assertIn("\u5165\u9009", markdown)
        self.assertIn("autism", markdown)
        self.assertIn("Selected because the official profile explicitly lists autism", markdown)
        self.assertIn("https://example.edu/people/seed-mentor", markdown)
        self.assertIn("[导师主页](https://example.edu/people/seed-mentor)<br>https://example.edu/people/seed-mentor", markdown)
        self.assertIn("[证据1](https://example.edu/people/seed-mentor)<br>https://example.edu/people/seed-mentor", markdown)
        self.assertNotIn("Search Audit Rows", markdown)
        self.assertNotIn("## Evidence", markdown)
        self.assertNotIn("Workbook Draft Rows", markdown)

    def test_human_review_pack_cli_rejects_incomplete_candidate_pool(self) -> None:
        data = self.selected_candidate_pool_data()
        data["status"] = "needs_revision"
        data["outputs"]["recall_plan"]["required_surfaces_completed"] = False
        data["outputs"]["recall_plan"]["mentor_level_surfaces_completed"] = False
        data["outputs"]["candidate_review_rows"][0]["review_decision"] = "needs_research"
        data["outputs"]["candidate_review_rows"][0]["fit_level"] = "unknown"
        data["outputs"]["candidate_review_rows"][0]["non_selection_reason"] = (
            "Official mentor page still needs verification."
        )
        data["outputs"]["candidate_review_rows"][0]["selection_reason"] = None
        data["outputs"]["candidate_review_rows"][0]["selection_evidence_fields"] = []

        with tempfile.TemporaryDirectory() as tmp:
            stage_path = Path(tmp) / "candidate_pool.json"
            output_path = Path(tmp) / "human_review.md"
            stage_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8-sig")

            exit_code = cli.main(
                [
                    "human-review-pack",
                    "--stage-output",
                    str(stage_path),
                    "--output",
                    str(output_path),
                ]
            )

            self.assertEqual(exit_code, 1)
            self.assertFalse(output_path.exists())

    def test_human_review_pack_cli_allows_html_only_output(self) -> None:
        data = self.selected_candidate_pool_data()

        with tempfile.TemporaryDirectory() as tmp:
            stage_path = Path(tmp) / "candidate_pool.json"
            markdown_path = Path(tmp) / "human_review.md"
            html_path = Path(tmp) / "human_review.html"
            stage_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8-sig")

            exit_code = cli.main(
                [
                    "human-review-pack",
                    "--stage-output",
                    str(stage_path),
                    "--html-output",
                    str(html_path),
                ]
            )

            self.assertEqual(exit_code, 0)
            self.assertTrue(html_path.exists())
            self.assertFalse(markdown_path.exists())
            self.assertIn("Candidate Review Rows", html_path.read_text(encoding="utf-8-sig"))

    def test_blocked_candidate_pool_requires_recall_coverage(self) -> None:
        with self.assertRaisesRegex(ValueError, "recall_coverage"):
            cli.StageOutput.model_validate(
                {
                    "case_id": "case-1",
                    "stage": "candidate_pool",
                    "status": "blocked",
                    "inputs": {},
                    "outputs": {
                        "candidate_review_rows": [
                            {
                                "candidate_id": "seed-mentor",
                                "mentor_name": "Seed Mentor",
                                "mentor_homepage_url": "https://example.edu/seed",
                                "school": "Example University",
                                "seeded_by_user": False,
                                "review_decision": "selected",
                                "fit_level": "high",
                                "matched_user_terms": ["autism"],
                                "selection_reason": "Selected because the official profile matches autism.",
                                "selection_evidence_fields": ["seed_review"],
                                "homepage_scope": "individual_profile",
                                "homepage_verified": True,
                                "evidence_fields": ["seed_review"],
                            }
                        ]
                    },
                    "evidence": [
                        {
                            "field": "seed_review",
                            "content_mode": "reasoned_by_ai",
                            "cell_value": "Seed Mentor selected.",
                            "source_url": "https://example.edu/seed",
                            "source_excerpt": "Seed Mentor research areas",
                            "checked_at": "2026-04-25",
                            "confidence": "high",
                        }
                    ],
                    "risks": [],
                    "review_items": [],
                    "next_action": {},
                }
            )

    def test_candidate_pool_rejects_seeded_non_selected_without_reason(self) -> None:
        with self.assertRaisesRegex(ValueError, "non_selection_reason"):
            cli.StageOutput.model_validate(
                {
                    "case_id": "case-1",
                    "stage": "candidate_pool",
                    "status": "waiting_human",
                    "inputs": {},
                    "outputs": {
                        "candidate_review_rows": [
                            {
                                "candidate_id": "seed-mentor",
                                "mentor_name": "Seed Mentor",
                                "mentor_homepage_url": "https://example.edu/seed",
                                "school": "Example University",
                                "seeded_by_user": True,
                                "provided_count": 1,
                                "provided_urls": ["https://example.edu/seed"],
                                "review_decision": "rejected",
                                "fit_level": "low",
                                "evidence_fields": ["seed_review"],
                            }
                        ]
                    },
                    "evidence": [
                        {
                            "field": "seed_review",
                            "content_mode": "reasoned_by_ai",
                            "cell_value": "Seed Mentor rejected.",
                            "source_url": "https://example.edu/seed",
                            "source_excerpt": "Seed Mentor research areas",
                            "checked_at": "2026-04-25",
                            "confidence": "high",
                        }
                    ],
                    "risks": [],
                    "review_items": [],
                    "next_action": {},
                }
            )

    def test_human_review_pack_groups_by_school_and_sorts_candidate_types(self) -> None:
        stage = self.workbook_stage()
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "deferred-mentor",
                "mentor_name": "Deferred Mentor",
                "mentor_homepage_url": "https://example.edu/deferred",
                "school": "Example University",
                "review_decision": "deferred",
                "fit_level": "medium",
                "matched_user_terms": ["history"],
                "non_selection_reason": "Good backup but not the strongest match.",
                "evidence_fields": ["mentor_research_example"],
            },
            {
                "candidate_id": "selected-mentor",
                "mentor_name": "Selected Mentor",
                "mentor_homepage_url": "https://example.edu/selected",
                "school": "Example University",
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Best direct match.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            },
            {
                "candidate_id": "rejected-mentor",
                "mentor_name": "Rejected Mentor",
                "mentor_homepage_url": "https://example.edu/rejected",
                "school": "Example University",
                "review_decision": "rejected",
                "fit_level": "low",
                "non_selection_reason": "Does not match the confirmed discipline anchor.",
                "evidence_fields": ["mentor_research_example"],
            },
            {
                "candidate_id": "other-school-mentor",
                "mentor_name": "Other School Mentor",
                "mentor_homepage_url": "https://another.edu/mentor",
                "school": "Another University",
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Best match at another school.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            },
        ]
        markdown = cli.render_human_review(stage)
        self.assertIn("Candidate Review Rows", markdown)
        self.assertIn("## Example University", markdown)
        self.assertIn("## Another University", markdown)
        self.assertIn("| Review | Human Status | Type | Mentor | Homepage | Fit | Matched Terms | Reason | Human Reason | Evidence | Source |", markdown)
        self.assertNotIn("| Type | School | Mentor |", markdown)
        self.assertIn("\u6b21\u7ea7\u5019\u9009", markdown)
        self.assertIn("\u76f4\u63a5\u62d2\u7edd", markdown)
        self.assertIn("https://example.edu/deferred", markdown)
        self.assertIn("Does not match the confirmed discipline anchor.", markdown)
        self.assertLess(markdown.index("Selected Mentor"), markdown.index("Deferred Mentor"))
        self.assertLess(markdown.index("Deferred Mentor"), markdown.index("Rejected Mentor"))
        self.assertNotIn("Workbook Draft Rows", markdown)
        self.assertNotIn("## Evidence", markdown)

    def test_human_review_pack_renders_checkbox_and_bilingual_school_heading(self) -> None:
        stage = self.workbook_stage()
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "selected-mentor",
                "mentor_name": "Selected Mentor",
                "mentor_homepage_url": "https://example.edu/selected",
                "school": "Example University",
                "school_name_zh": "示例大学",
                "school_name_en": "Example University",
                "human_review_checked": False,
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Best direct match.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            }
        ]
        markdown = cli.render_human_review(stage)
        self.assertIn("## 示例大学 / Example University", markdown)
        self.assertIn("| Review | Human Status | Type | Mentor | Homepage | Fit | Matched Terms | Reason | Human Reason | Evidence | Source |", markdown)
        self.assertIn("| - [ ] | 待人审 | 入选 | Selected Mentor |", markdown)

    def test_generate_workbook_uses_only_human_checked_candidates(self) -> None:
        stage = self.workbook_stage()
        first_row = stage.outputs["workbook_rows"][0]
        first_row["candidate_id"] = "c01"
        first_row["mentor_name"] = "Checked Mentor"
        first_row["cells"]["导师研究方向（论文）"]["value"] = (
            "导师姓名：Checked Mentor\n"
            "性别：女\n"
            "职称：Professor\n\n"
            "*注：建议学生主要关注该导师：History\n\n"
            "文章：\n"
            "Checked Mentor. (2025). Example article. Example Journal."
        )

        unchecked_row = deepcopy(first_row)
        unchecked_row["candidate_id"] = "c02"
        unchecked_row["mentor_name"] = "Unchecked Mentor"
        unchecked_row["cells"]["导师研究方向（论文）"]["value"] = (
            "导师姓名：Unchecked Mentor\n"
            "性别：男\n"
            "职称：Professor\n\n"
            "*注：建议学生主要关注该导师：History\n\n"
            "文章：\n"
            "Unchecked Mentor. (2025). Example article. Example Journal."
        )
        stage.outputs["workbook_rows"] = [first_row, unchecked_row]
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "c01",
                "mentor_name": "Checked Mentor",
                "mentor_homepage_url": "https://example.edu/checked",
                "school": "Example University",
                "school_name_zh": "示例大学",
                "school_name_en": "Example University",
                "human_review_checked": True,
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Human approved this selected mentor.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            },
            {
                "candidate_id": "c02",
                "mentor_name": "Unchecked Mentor",
                "mentor_homepage_url": "https://example.edu/unchecked",
                "school": "Example University",
                "school_name_zh": "示例大学",
                "school_name_en": "Example University",
                "human_review_checked": False,
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Originally selected, but human did not approve it.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            },
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            from openpyxl import load_workbook

            output = Path(temp_dir) / "out.xlsx"
            cli.generate_workbook(stage, output)
            values = [
                str(cell.value)
                for row in load_workbook(output).active.iter_rows()
                for cell in row
                if cell.value is not None
            ]
        self.assertTrue(any("Checked Mentor" in value for value in values))
        self.assertFalse(any("Unchecked Mentor" in value for value in values))

    def test_generate_workbook_rejects_checked_candidate_without_workbook_row(self) -> None:
        stage = self.workbook_stage()
        stage.outputs["workbook_rows"][0]["candidate_id"] = "c01"
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "missing-row",
                "mentor_name": "Missing Workbook Row Mentor",
                "mentor_homepage_url": "https://example.edu/missing",
                "school": "Example University",
                "school_name_zh": "示例大学",
                "school_name_en": "Example University",
                "human_review_checked": True,
                "review_decision": "deferred",
                "fit_level": "medium",
                "matched_user_terms": ["history"],
                "non_selection_reason": "Human wants this backup mentor included.",
                "evidence_fields": ["mentor_research_example"],
            }
        ]
        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "checked candidate"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_rejects_human_review_quota_shortfall(self) -> None:
        stage = self.workbook_stage()
        stage.outputs["workbook_rows"][0]["candidate_id"] = "c01"
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "c01",
                "mentor_name": "Checked Mentor",
                "mentor_homepage_url": "https://example.edu/checked",
                "school": "Example University",
                "school_name_zh": "示例大学",
                "school_name_en": "Example University",
                "region": "新西兰",
                "region_name_zh": "新西兰",
                "region_name_en": "New Zealand",
                "human_review_checked": True,
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Human approved this selected mentor.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            }
        ]
        stage.outputs["review_quota_requirements"] = [
            {"scope": "school", "school_name_zh": "示例大学", "school_name_en": "Example University", "min_selected": 2},
            {"scope": "region", "region_name_zh": "新西兰", "region_name_en": "New Zealand", "min_selected": 2},
        ]
        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "quota shortfall"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_human_review_submission_routes_quota_shortfall_to_candidate_retry(self) -> None:
        stage = self.workbook_stage()
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "c01",
                "mentor_name": "Checked Mentor",
                "mentor_homepage_url": "https://example.edu/checked",
                "school": "Example University",
                "school_name_zh": "示例大学",
                "school_name_en": "Example University",
                "region": "示例地区",
                "region_name_zh": "示例地区",
                "region_name_en": "Example Region",
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Human approved this selected mentor.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            },
            {
                "candidate_id": "c02",
                "mentor_name": "Unchecked Mentor",
                "mentor_homepage_url": "https://example.edu/unchecked",
                "school": "Another University",
                "school_name_zh": "另一所大学",
                "school_name_en": "Another University",
                "region": "示例地区",
                "region_name_zh": "示例地区",
                "region_name_en": "Example Region",
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Originally selected, but human did not approve it.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            },
        ]
        stage.outputs["review_quota_requirements"] = [
            {"scope": "total", "min_selected": 2},
            {"scope": "school", "school_name_zh": "另一所大学", "school_name_en": "Another University", "min_selected": 1},
        ]

        updated = cli.apply_human_review_submission(
            stage,
            {
                "checked_candidate_ids": ["c01"],
                "research_route_adjustment": "补充另一所大学。",
                "submitted_by": "human",
                "submitted_at": "2026-04-26T02:46:41.306Z",
            },
        )

        self.assertEqual(updated.status, "needs_revision")
        self.assertEqual(updated.next_action["type"], "candidate_selection_retry")
        self.assertIn("c02", updated.outputs["human_rejected_candidate_ids"])
        rows = {row["candidate_id"]: row for row in updated.outputs["candidate_review_rows"]}
        self.assertEqual(rows["c02"]["review_decision"], "selected")
        self.assertEqual(rows["c02"]["fit_level"], "high")
        self.assertEqual(rows["c02"]["selection_reason"], "Originally selected, but human did not approve it.")
        self.assertEqual(rows["c02"]["human_review_status"], "human_rejected")
        self.assertNotIn("human_rejection_reason", rows["c02"])
        self.assertEqual(updated.outputs["human_review_quota_shortfalls"][0]["scope"], "total")
        self.assertTrue(
            any(
                item["scope"] == "school" and item["expected"] == "另一所大学 / Another University"
                for item in updated.outputs["human_review_quota_shortfalls"]
            )
        )

    def test_human_review_html_contains_checkbox_route_textarea_and_submit_button(self) -> None:
        stage = self.workbook_stage()
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "c01",
                "mentor_name": "Checked Mentor",
                "mentor_homepage_url": "https://example.edu/checked",
                "school": "Example University",
                "school_name_zh": "示例大学",
                "school_name_en": "Example University",
                "human_review_checked": True,
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Human approved this selected mentor.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            }
        ]
        html = cli.render_human_review_html(stage)
        self.assertIn('type="checkbox"', html)
        self.assertIn('data-candidate-id="c01"', html)
        self.assertIn('id="researchRouteAdjustment"', html)
        self.assertIn('data-review-note-candidate-id="c01"', html)
        self.assertIn('id="submissionStatus"', html)
        self.assertIn("localhost", html)
        self.assertIn("提交人审结果", html)
        self.assertIn("submitHumanReview", html)
        self.assertIn("humanReviewAutoSubmitSeconds", html)
        self.assertIn("120", html)
        self.assertIn("https://example.edu/checked", html)
        self.assertIn("https://example.edu/mentor", html)
        self.assertIn('<a href="https://example.edu/checked" target="_blank" rel="noreferrer">导师主页</a><br>https://example.edu/checked', html)
        self.assertIn('<a href="https://example.edu/mentor" target="_blank" rel="noreferrer">证据1</a><br>https://example.edu/mentor', html)

    def test_candidate_source_label_makes_official_verification_explicit(self) -> None:
        self.assertEqual(cli.candidate_source_label("mixed"), "总表召回+官网核验")
        self.assertEqual(cli.candidate_source_label("source_workbook"), "总表召回待官网核验")

    def test_open_human_review_session_starts_server_with_current_python_and_session_json(self) -> None:
        stage = self.workbook_stage()
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            stage_path = temp_path / "human_review.json"
            output_path = temp_path / "human_review.confirmed.json"
            session_path = temp_path / "human_review.session.json"
            cli.write_json(stage_path, stage.model_dump(mode="json"))
            fake_process = Mock(pid=4321)
            with patch.object(cli, "find_available_port", return_value=54321), patch.object(cli.subprocess, "Popen", return_value=fake_process) as popen:
                session = cli.start_human_review_session(
                    stage_path,
                    output_path,
                    host="127.0.0.1",
                    port=0,
                    session_json=session_path,
                )

            command = popen.call_args.args[0]
            self.assertEqual(command[0], cli.sys.executable)
            self.assertIn("serve-human-review", command)
            self.assertIn("54321", command)
            self.assertEqual(session["url"], "http://127.0.0.1:54321/human-review")
            self.assertEqual(session["pid"], 4321)
            self.assertTrue(session_path.exists())
            saved = cli.read_json(session_path)
            self.assertEqual(saved["output"], str(output_path.resolve()))

    def test_apply_human_review_submission_updates_checked_rows_and_route_note(self) -> None:
        stage = self.workbook_stage()
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "c01",
                "mentor_name": "Checked Mentor",
                "mentor_homepage_url": "https://example.edu/checked",
                "school": "Example University",
                "school_name_zh": "示例大学",
                "school_name_en": "Example University",
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Human approved this selected mentor.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            },
            {
                "candidate_id": "c02",
                "mentor_name": "Unchecked Mentor",
                "mentor_homepage_url": "https://example.edu/unchecked",
                "school": "Example University",
                "school_name_zh": "示例大学",
                "school_name_en": "Example University",
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Initially selected but human rejected it.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            },
        ]
        updated = cli.apply_human_review_submission(
            stage,
            {
                "checked_candidate_ids": ["c01"],
                "research_route_adjustment": "澳门地区数量不足，补充搜索教育学院导师。",
                "candidate_review_notes": {"c02": "方向不错，但学生不考虑该导师。"},
                "submitted_by": "human",
            },
        )
        rows = {row["candidate_id"]: row for row in updated.outputs["candidate_review_rows"]}
        self.assertTrue(rows["c01"]["human_review_checked"])
        self.assertFalse(rows["c02"]["human_review_checked"])
        self.assertEqual(rows["c01"]["human_review_status"], "approved")
        self.assertEqual(rows["c02"]["human_review_status"], "human_rejected")
        self.assertEqual(rows["c02"]["fit_level"], "high")
        self.assertEqual(rows["c02"]["selection_reason"], "Initially selected but human rejected it.")
        self.assertEqual(rows["c02"]["human_rejection_reason"], "方向不错，但学生不考虑该导师。")
        self.assertEqual(
            updated.outputs["human_review_submission"]["research_route_adjustment"],
            "澳门地区数量不足，补充搜索教育学院导师。",
        )
        self.assertEqual(
            updated.outputs["human_review_submission"]["candidate_review_notes"],
            {"c02": "方向不错，但学生不考虑该导师。"},
        )

    def test_build_human_review_from_json_config_dedupes_seeded_urls(self) -> None:
        stage = self.workbook_stage()
        stage_data = stage.model_dump(mode="json")
        stage_data["outputs"]["user_seeded_mentors"] = [
            {"mentor_name": "Seed Mentor", "url": "https://example.edu/seed"},
            {"mentor_name": "Seed Mentor", "url": "https://example.edu/seed"},
        ]
        stage_data["outputs"]["candidate_review_rows"] = [
            {
                "candidate_id": "seed-mentor",
                "mentor_name": "Seed Mentor",
                "mentor_homepage_url": "https://example.edu/seed",
                "school": "Example University",
                "seeded_by_user": True,
                "provided_urls": ["https://example.edu/seed"],
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Selected because the official profile matches the confirmed history direction.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            }
        ]
        with tempfile.TemporaryDirectory() as temp_dir:
            case_dir = Path(temp_dir)
            config = case_dir / "case_data" / "human_review.json"
            output = case_dir / "stages" / "human_review.json"
            cli.write_json(config, stage_data)
            built = cli.build_human_review_from_config(case_dir, config, output_path=output)
            self.assertEqual(built.outputs["candidate_review_rows"][0]["provided_count"], 2)
            self.assertTrue(output.exists())

    def test_scan_headers_uses_read_only_workbook_and_closes_it(self) -> None:
        class FakeSheet:
            def iter_rows(self, **_: object) -> list[tuple[str, ...]]:
                return [tuple(cli.CANONICAL_COLUMNS)]

        class FakeWorkbook:
            sheetnames = ["Sheet1"]

            def __init__(self) -> None:
                self.closed = False

            def __getitem__(self, _: str) -> FakeSheet:
                return FakeSheet()

            def close(self) -> None:
                self.closed = True

        with tempfile.TemporaryDirectory() as temp_dir:
            workbook_path = Path(temp_dir) / "headers.xlsx"
            workbook_path.touch()
            fake_workbook = FakeWorkbook()
            with patch("openpyxl.load_workbook", return_value=fake_workbook) as load_workbook:
                result = cli.scan_headers(Path(temp_dir))

        self.assertTrue(fake_workbook.closed)
        self.assertEqual(result["files_with_headers"], 1)
        self.assertEqual(result["unique_normalized_variants"], 1)
        self.assertTrue(load_workbook.call_args.kwargs["read_only"])
        self.assertTrue(load_workbook.call_args.kwargs["data_only"])

    def test_major_aliases_match_explicit_alias_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            alias_file = Path(temp_dir) / "major-aliases.json"
            cli.write_json(
                alias_file,
                {
                    "schema_version": 1,
                    "aliases": [
                        {
                            "canonical": "Media and Communication",
                            "aliases": ["Media Studies", "Communication"],
                        }
                    ],
                },
            )

            aliases = cli.load_major_aliases(alias_file)
            matched = cli.canonicalize_major("Communication", aliases)
            fallback = cli.canonicalize_major("Anthropology", aliases)

        self.assertEqual(matched["canonical_major"], "Media and Communication")
        self.assertTrue(matched["alias_matched"])
        self.assertEqual(matched["matched_alias"], "Communication")
        self.assertEqual(fallback["canonical_major"], "Anthropology")
        self.assertFalse(fallback["alias_matched"])

    def test_reset_management_output_root_preserves_office_lock_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_root = Path(temp_dir) / "mentor-management"
            nested = output_root / "region" / "school"
            nested.mkdir(parents=True)
            cli.write_json(
                output_root / "_manifest.json",
                {"generated_by": "mentor_selection_cli.build_mentor_management"},
            )
            stale_file = nested / "导师表.xlsx"
            stale_file.write_text("stale", encoding="utf-8")
            office_lock = nested / "~$导师表.xlsx"
            office_lock.write_text("lock", encoding="utf-8")

            cli.reset_management_output_root(output_root, "mentor_selection_cli.build_mentor_management")

            self.assertTrue(output_root.exists())
            self.assertFalse(stale_file.exists())
            self.assertTrue(office_lock.exists())

    def test_reset_management_output_root_fails_before_deleting_open_workbook(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_root = Path(temp_dir) / "mentor-management"
            nested = output_root / "region" / "school"
            nested.mkdir(parents=True)
            cli.write_json(
                output_root / "_manifest.json",
                {"generated_by": "mentor_selection_cli.build_mentor_management"},
            )
            locked_file = nested / "导师表.xlsx"
            locked_file.write_text("locked", encoding="utf-8")
            sibling_file = nested / "other.xlsx"
            sibling_file.write_text("sibling", encoding="utf-8")
            original_open = Path.open

            def fake_open(path: Path, *args: object, **kwargs: object):
                if path == locked_file and args and args[0] == "r+b":
                    raise PermissionError("simulated workbook lock")
                return original_open(path, *args, **kwargs)

            with patch.object(Path, "open", fake_open):
                with self.assertRaisesRegex(ValueError, "close open workbook"):
                    cli.reset_management_output_root(
                        output_root,
                        "mentor_selection_cli.build_mentor_management",
                    )

            self.assertTrue(locked_file.exists())
            self.assertTrue(sibling_file.exists())

    def test_build_mentor_management_merges_aliases_and_preserves_continuation_rows(self) -> None:
        from openpyxl import Workbook, load_workbook

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            source_root = temp_path / "source"
            output_root = temp_path / "mentor-management"
            source_root.mkdir()
            workbook_path = source_root / "美国总表.xlsx"
            alias_file = temp_path / "major-aliases.json"
            cli.write_json(
                alias_file,
                {
                    "schema_version": 1,
                    "aliases": [
                        {
                            "canonical": "Media and Communication",
                            "aliases": ["Media Studies", "Communication"],
                        }
                    ],
                },
            )
            wb = Workbook()
            ws = wb.active
            for column_index, column in enumerate(cli.CANONICAL_COLUMNS, 1):
                ws.cell(1, column_index, column)
            rows = [
                ["Example University", None, None, "Media Studies", None, None, None, "导师姓名:Alice", None, None, "https://example.edu/alice"],
                [None, None, None, None, None, None, None, "导师姓名:Bob", None, None, "https://example.edu/bob"],
                ["Example University", None, None, "Communication", None, None, None, "导师姓名:Carol", None, None, "https://example.edu/carol"],
            ]
            for row_index, values in enumerate(rows, 2):
                for column_index, value in enumerate(values, 1):
                    cell = ws.cell(row_index, column_index, value)
                    if column_index == 11 and value:
                        cell.hyperlink = value
            wb.save(workbook_path)
            before_bytes = workbook_path.read_bytes()

            result = cli.build_mentor_management(source_root, output_root, alias_file)

            self.assertEqual(result["totals"]["mentor_rows"], 3)
            self.assertEqual(result["totals"]["output_workbooks"], 1)
            output_path = Path(result["groups"][0]["output_path"])
            self.assertEqual(output_path.name, "导师表.xlsx")
            self.assertEqual(workbook_path.read_bytes(), before_bytes)

            out_wb = load_workbook(output_path)
            out_ws = out_wb.active
            self.assertEqual(out_ws.max_row, 4)
            self.assertEqual(out_ws.cell(2, 8).value, "导师姓名:Alice")
            self.assertIsNone(out_ws.cell(3, 1).value)
            self.assertIsNone(out_ws.cell(3, 4).value)
            self.assertEqual(out_ws.cell(3, 8).value, "导师姓名:Bob")
            self.assertEqual(out_ws.cell(4, 8).value, "导师姓名:Carol")
            self.assertEqual(out_ws.cell(2, 11).hyperlink.target, "https://example.edu/alice")
            self.assertIn("A2:A3", {str(range_item) for range_item in out_ws.merged_cells.ranges})
            self.assertIn("D2:D3", {str(range_item) for range_item in out_ws.merged_cells.ranges})
            out_wb.close()

            manifest = cli.read_json(output_root / "_manifest.json")
            self.assertEqual(manifest["totals"]["classified_rows"], 3)
            self.assertEqual({entry["canonical_major"] for entry in manifest["entries"]}, {"Media and Communication"})
            self.assertEqual({entry["source_row"] for entry in manifest["entries"]}, {2, 3, 4})

    def test_build_mentor_management_uses_template_format_and_projects_legacy_columns(self) -> None:
        from openpyxl import Workbook, load_workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            source_root = temp_path / "source"
            output_root = temp_path / "mentor-management"
            template_path = temp_path / "latest-template.xlsx"
            source_root.mkdir()
            border = Border(
                left=Side(style="thin"),
                right=Side(style="thin"),
                top=Side(style="thin"),
                bottom=Side(style="thin"),
            )
            template_wb = Workbook()
            template_ws = template_wb.active
            template_ws.sheet_view.showGridLines = False
            template_ws.column_dimensions["A"].width = 31
            template_ws.column_dimensions["H"].width = 61
            template_ws.row_dimensions[1].height = 25.5
            for column_index, column in enumerate(cli.CANONICAL_COLUMNS, 1):
                header_cell = template_ws.cell(1, column_index, column)
                header_cell.font = Font(name="Arial", bold=True)
                header_cell.fill = PatternFill("solid", fgColor="D9EAF7")
                header_cell.border = border
                header_cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                data_cell = template_ws.cell(2, column_index, f"sample-{column_index}")
                data_cell.font = Font(name="Arial", size=10)
                data_cell.border = border
                data_cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            template_wb.save(template_path)

            workbook_path = source_root / "US.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.freeze_panes = "A2"
            ws.sheet_view.showGridLines = True
            ws.column_dimensions["A"].width = 12
            headers = [
                *cli.CANONICAL_COLUMNS[:6],
                "WRITING SAMPLE",
                cli.CANONICAL_COLUMNS[6],
                *cli.CANONICAL_COLUMNS[7:],
            ]
            for column_index, column in enumerate(headers, 1):
                cell = ws.cell(1, column_index, column)
                cell.font = Font(name="Times New Roman", bold=False)
                cell.fill = PatternFill("solid", fgColor="FF0000")
            values = [
                "Example University",
                "12",
                "2026-01-15",
                "Communication",
                "https://example.edu/program",
                "application requirements",
                "WRITING SAMPLE: portfolio required",
                "Research proposal: 1000 words",
                "导师姓名:Alice",
                "recommended",
                "alice@example.edu",
                "https://example.edu/alice",
                "USD 100",
                "Scholarship A",
            ]
            for column_index, value in enumerate(values, 1):
                cell = ws.cell(2, column_index, value)
                if column_index == 12:
                    cell.hyperlink = value
            wb.save(workbook_path)

            result = cli.build_mentor_management(source_root, output_root, template_path=template_path)

            output_path = Path(result["groups"][0]["output_path"])
            out_wb = load_workbook(output_path)
            out_ws = out_wb.active
            self.assertEqual(out_ws.max_column, 13)
            self.assertEqual([out_ws.cell(1, index).value for index in range(1, 14)], cli.CANONICAL_COLUMNS)
            self.assertIsNone(out_ws.cell(1, 14).value)
            self.assertIsNone(out_ws.freeze_panes)
            self.assertFalse(out_ws.sheet_view.showGridLines)
            self.assertEqual(out_ws.column_dimensions["A"].width, 31)
            self.assertEqual(out_ws.column_dimensions["H"].width, 61)
            self.assertEqual(out_ws.row_dimensions[1].height, 25.5)
            self.assertTrue(out_ws.cell(1, 1).font.bold)
            self.assertEqual(out_ws.cell(1, 1).fill.fgColor.rgb, "00D9EAF7")
            self.assertTrue(out_ws.cell(2, 8).alignment.wrap_text)
            self.assertIn("WRITING SAMPLE", out_ws.cell(2, 7).value)
            self.assertIn("Research proposal", out_ws.cell(2, 7).value)
            self.assertEqual(out_ws.cell(2, 8).value, "导师姓名:Alice")
            self.assertEqual(out_ws.cell(2, 11).hyperlink.target, "https://example.edu/alice")
            self.assertEqual(out_ws.cell(2, 13).value, "Scholarship A")
            out_wb.close()

    def test_format_source_workbooks_normalizes_total_tables_to_template_without_losing_extra_columns(self) -> None:
        from openpyxl import Workbook, load_workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            source_root = temp_path / "source"
            template_path = temp_path / "latest-template.xlsx"
            source_root.mkdir()
            border = Border(
                left=Side(style="thin"),
                right=Side(style="thin"),
                top=Side(style="thin"),
                bottom=Side(style="thin"),
            )
            template_wb = Workbook()
            template_ws = template_wb.active
            template_ws.sheet_view.showGridLines = False
            template_ws.column_dimensions["A"].width = 30
            template_ws.column_dimensions["H"].width = 60
            template_ws.row_dimensions[1].height = 25.5
            for column_index, column in enumerate(cli.CANONICAL_COLUMNS, 1):
                header_cell = template_ws.cell(1, column_index, column)
                header_cell.font = Font(name="Arial", bold=True)
                header_cell.fill = PatternFill("solid", fgColor="D9EAF7")
                header_cell.border = border
                header_cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                data_cell = template_ws.cell(2, column_index, f"sample-{column_index}")
                data_cell.font = Font(name="Arial", size=10)
                data_cell.border = border
                data_cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            template_wb.save(template_path)

            workbook_path = source_root / "US.xlsx"
            wb = Workbook()
            ws = wb.active
            headers = [
                *cli.CANONICAL_COLUMNS[:6],
                "WRITING SAMPLE",
                cli.CANONICAL_COLUMNS[6],
                *cli.CANONICAL_COLUMNS[7:],
            ]
            for column_index, column in enumerate(headers, 1):
                ws.cell(1, column_index, column)
            values = [
                "Example University",
                "12",
                "2026-01-15",
                "Communication",
                "https://example.edu/program",
                "application requirements",
                "WRITING SAMPLE: portfolio required",
                "Research proposal: 1000 words",
                "导师姓名:Alice",
                "recommended",
                "alice@example.edu",
                "https://example.edu/alice",
                "USD 100",
                "Scholarship A",
            ]
            for column_index, value in enumerate(values, 1):
                ws.cell(2, column_index, value)
            wb.save(workbook_path)

            result = cli.format_source_workbooks(source_root, template_path=template_path, in_place=True)

            self.assertEqual(result["totals"]["formatted_workbooks"], 1)
            formatted_wb = load_workbook(workbook_path)
            formatted_ws = formatted_wb.active
            self.assertEqual(formatted_ws.max_column, 13)
            self.assertEqual([formatted_ws.cell(1, index).value for index in range(1, 14)], cli.CANONICAL_COLUMNS)
            self.assertIsNone(formatted_ws.cell(1, 14).value)
            self.assertFalse(formatted_ws.sheet_view.showGridLines)
            self.assertEqual(formatted_ws.column_dimensions["A"].width, 30)
            self.assertEqual(formatted_ws.column_dimensions["H"].width, 60)
            self.assertEqual(formatted_ws.cell(1, 1).fill.fgColor.rgb, "00D9EAF7")
            self.assertIn("WRITING SAMPLE", formatted_ws.cell(2, 7).value)
            self.assertIn("Research proposal", formatted_ws.cell(2, 7).value)
            self.assertEqual(formatted_ws.cell(2, 8).value, "导师姓名:Alice")
            self.assertEqual(formatted_ws.cell(2, 13).value, "Scholarship A")
            formatted_wb.close()

    def test_build_mentor_management_writes_search_index_and_searches_before_opening_workbooks(self) -> None:
        from openpyxl import Workbook, load_workbook

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            source_root = temp_path / "source"
            output_root = temp_path / "mentor-management"
            source_root.mkdir()
            workbook_path = source_root / "美国总表.xlsx"
            wb = Workbook()
            ws = wb.active
            for column_index, column in enumerate(cli.CANONICAL_COLUMNS, 1):
                ws.cell(1, column_index, column)
            ws.cell(2, 1, "Example University")
            ws.cell(2, 4, "Communication")
            ws.cell(2, 8, "导师姓名:Alice\n*注：AI and political communication")
            ws.cell(3, 1, "Other University")
            ws.cell(3, 4, "Music")
            ws.cell(3, 8, "导师姓名:Bob\n*注：piano performance")
            wb.save(workbook_path)

            result = cli.build_mentor_management(source_root, output_root)
            hits = cli.search_mentor_management_index(output_root / "_index.json", "political communication")

            self.assertEqual(result["totals"]["index_entries"], 2)
            self.assertTrue((output_root / "_index.json").exists())
            self.assertTrue((output_root / "_index.xlsx").exists())
            self.assertEqual(len(hits["hits"]), 1)
            self.assertEqual(hits["hits"][0]["mentor_name"], "Alice")
            self.assertEqual(hits["hits"][0]["source_row"], 2)
            self.assertEqual(hits["hits"][0]["school"], "Example University")
            self.assertIn("Communication", hits["hits"][0]["canonical_major"])
            self.assertTrue(Path(hits["hits"][0]["output_path"]).exists())
            self.assertNotIn("search_text", hits["hits"][0])
            self.assertNotIn("mentor_text", hits["hits"][0])
            broad_hits = cli.search_mentor_management_index(
                output_root / "_index.json",
                "political piano",
                match_mode="any",
            )
            self.assertEqual(len(broad_hits["hits"]), 2)
            index_wb = load_workbook(output_root / "_index.xlsx", read_only=True, data_only=True)
            index_ws = index_wb.active
            headers = [index_ws.cell(1, column).value for column in range(1, 17)]
            self.assertEqual(
                headers,
                [
                    "索引ID",
                    "地区",
                    "学校",
                    "规范专业",
                    "原专业",
                    "导师姓名",
                    "导师官网",
                    "源总表",
                    "源Sheet",
                    "源行",
                    "管理表",
                    "管理行",
                    "同义词命中",
                    "命中同义词",
                    "Warnings",
                    "检索文本",
                ],
            )
            self.assertEqual(index_ws.cell(2, 6).value, "Alice")
            self.assertEqual(index_ws.cell(2, 10).value, 2)
            self.assertIn("political communication", index_ws.cell(2, 16).value)
            index_wb.close()

    def test_build_student_management_groups_by_region_major_student_and_avoids_overwrite(self) -> None:
        from openpyxl import Workbook, load_workbook

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            historical_root = temp_path / "historical"
            output_root = temp_path / "student-management"
            historical_root.mkdir()
            alias_file = temp_path / "major-aliases.json"
            cli.write_json(
                alias_file,
                {
                    "schema_version": 1,
                    "aliases": [{"canonical": "Communication", "aliases": ["Media"]}],
                },
            )
            source_files = [
                historical_root / "美港-Media-张三-advisor-1.1.xlsx",
                historical_root / "美港-Media-张三-other-1.2.xlsx",
            ]
            for index, source_file in enumerate(source_files, 1):
                wb = Workbook()
                ws = wb.active
                ws["A1"] = "student"
                ws["A2"] = f"张三-{index}"
                wb.save(source_file)
            before_bytes = {source_file: source_file.read_bytes() for source_file in source_files}

            result = cli.build_student_management(historical_root, output_root, alias_file)

            self.assertEqual(result["totals"]["student_files"], 2)
            output_paths = [Path(entry["output_path"]) for entry in result["entries"]]
            self.assertEqual(len(set(output_paths)), 2)
            self.assertTrue(all(path.parent.name == "Communication" for path in output_paths))
            self.assertTrue(any(path.name == "张三.xlsx" for path in output_paths))
            self.assertTrue(any(path.name.startswith("张三-") and path.name.endswith(".xlsx") for path in output_paths))
            for source_file, contents in before_bytes.items():
                self.assertEqual(source_file.read_bytes(), contents)

            copied = load_workbook(output_paths[0], read_only=True, data_only=True)
            self.assertEqual(copied.active["A1"].value, "student")
            copied.close()
            manifest = cli.read_json(output_root / "_manifest.json")
            self.assertEqual(manifest["totals"]["student_files"], 2)
            self.assertEqual({entry["student"] for entry in manifest["entries"]}, {"张三"})

    def test_management_commands_are_registered(self) -> None:
        parser = cli.build_parser()
        mentor_args = parser.parse_args(["build-mentor-management", "--json"])
        student_args = parser.parse_args(["build-student-management", "--json"])
        combined_args = parser.parse_args(["build-knowledge-management", "--json"])
        format_args = parser.parse_args(["format-source-workbooks", "--in-place", "--json"])
        parse_batch_args = parser.parse_args(["parse-daily-batch", "--input", "requirements.docx", "--date", "2026-04-26"])
        run_batch_args = parser.parse_args(["run-daily-batch", "--input", "requirements.docx", "--date", "2026-04-26"])

        self.assertIs(mentor_args.func, cli.cmd_build_mentor_management)
        self.assertIs(student_args.func, cli.cmd_build_student_management)
        self.assertIs(combined_args.func, cli.cmd_build_knowledge_management)
        self.assertIs(format_args.func, cli.cmd_format_source_workbooks)
        self.assertIs(parse_batch_args.func, cli.cmd_parse_daily_batch)
        self.assertIs(run_batch_args.func, cli.cmd_run_daily_batch)
        self.assertEqual(run_batch_args.concurrency, 1)
        search_args = parser.parse_args(["search-mentor-management-index", "--query", "communication"])
        self.assertIs(search_args.func, cli.cmd_search_mentor_management_index)

    def test_finalize_workbook_copies_preview_and_freezes_confirmed_json(self) -> None:
        stage = self.workbook_stage()
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            stage_path = temp_path / "human_review.json"
            preview = temp_path / "preview.xlsx"
            confirmed = temp_path / "confirmed.json"
            final = temp_path / "final.xlsx"
            cli.write_json(stage_path, stage.model_dump(mode="json"))
            cli.generate_workbook(stage, preview)
            cli.finalize_workbook(stage_path, preview, confirmed, final)
            self.assertTrue(confirmed.exists())
            self.assertTrue(final.exists())
            confirmed_data = cli.read_json(confirmed)
            self.assertEqual(confirmed_data["outputs"]["workbook_rows"][0]["mentor_name"], "Example Mentor")

    def test_build_final_workbook_writes_final_without_preview_file(self) -> None:
        stage = self.workbook_stage()
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            stage_path = temp_path / "workbook.json"
            confirmed = temp_path / "workbook.confirmed.json"
            final = temp_path / "final.xlsx"
            preview = temp_path / "final.preview.xlsx"
            cli.write_json(stage_path, stage.model_dump(mode="json"))

            output = cli.build_final_workbook(stage_path, confirmed, final)

            self.assertEqual(output, final)
            self.assertTrue(final.exists())
            self.assertTrue(confirmed.exists())
            self.assertFalse(preview.exists())
            confirmed_data = cli.read_json(confirmed)
            self.assertEqual(confirmed_data["outputs"]["workbook_rows"][0]["mentor_name"], "Example Mentor")

    def test_validate_finalization_ready_rejects_stage_without_prepared_workbook_rows(self) -> None:
        stage = cli.StageOutput.model_validate(self.selected_candidate_pool_data())

        with self.assertRaisesRegex(ValueError, "workbook_rows"):
            cli.validate_finalization_ready(stage)

    def test_validate_finalization_ready_accepts_prepared_human_review_stage(self) -> None:
        stage = self.workbook_stage()
        stage.outputs["workbook_rows"][0]["candidate_id"] = "c01"
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "c01",
                "mentor_name": "Example Mentor",
                "mentor_homepage_url": "https://example.edu/mentor",
                "school": "Example University",
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Selected because the official profile matches the confirmed history direction.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            }
        ]

        ready = cli.validate_finalization_ready(stage)

        self.assertEqual(ready.outputs["workbook_rows"][0]["candidate_id"], "c01")

    def test_default_human_review_submission_uses_current_checked_defaults(self) -> None:
        stage = self.workbook_stage()
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "c01",
                "mentor_name": "Default Checked Mentor",
                "mentor_homepage_url": "https://example.edu/checked",
                "school": "Example University",
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Default selected row.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            },
            {
                "candidate_id": "c02",
                "mentor_name": "Manually Unchecked Mentor",
                "mentor_homepage_url": "https://example.edu/unchecked",
                "school": "Example University",
                "human_review_checked": False,
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Selected by AI, but default checkbox is off.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            },
        ]

        submission = cli.default_human_review_submission(stage, timeout_seconds=120)

        self.assertEqual(submission["checked_candidate_ids"], ["c01"])
        self.assertEqual(submission["submitted_by"], "timeout_default")
        self.assertEqual(submission["auto_approved_after_seconds"], 120)

    def test_build_final_workbook_from_human_review_submission_writes_final_without_intermediate_stage(self) -> None:
        stage = self.workbook_stage()
        stage.outputs["workbook_rows"][0]["candidate_id"] = "c01"
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "c01",
                "mentor_name": "Checked Mentor",
                "mentor_homepage_url": "https://example.edu/checked",
                "school": "Example University",
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Human approved this selected mentor.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            }
        ]
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            stage_path = temp_path / "human_review.json"
            submission_path = temp_path / "submission.json"
            confirmed = temp_path / "workbook.confirmed.json"
            final = temp_path / "final.xlsx"
            preview = temp_path / "final.preview.xlsx"
            intermediate = temp_path / "workbook.json"
            cli.write_json(stage_path, stage.model_dump(mode="json"))
            cli.write_json(submission_path, {"checked_candidate_ids": ["c01"], "submitted_by": "human"})

            output = cli.build_final_workbook_from_human_review(stage_path, submission_path, confirmed, final)

            self.assertEqual(output, final)
            self.assertTrue(final.exists())
            self.assertTrue(confirmed.exists())
            self.assertFalse(preview.exists())
            self.assertFalse(intermediate.exists())
            confirmed_data = cli.read_json(confirmed)
            self.assertEqual(confirmed_data["outputs"]["workbook_rows"][0]["candidate_id"], "c01")
            self.assertTrue(confirmed_data["outputs"]["candidate_review_rows"][0]["human_review_checked"])

    def test_build_final_workbook_from_human_review_timeout_default_writes_final(self) -> None:
        stage = self.workbook_stage()
        stage.outputs["workbook_rows"][0]["candidate_id"] = "c01"
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "c01",
                "mentor_name": "Default Approved Mentor",
                "mentor_homepage_url": "https://example.edu/checked",
                "school": "Example University",
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Default approved after timeout.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            }
        ]
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            stage_path = temp_path / "human_review.json"
            confirmed = temp_path / "workbook.confirmed.json"
            final = temp_path / "final.xlsx"
            cli.write_json(stage_path, stage.model_dump(mode="json"))

            output = cli.build_final_workbook_from_human_review(
                stage_path,
                None,
                confirmed,
                final,
                default_approved_after_timeout=120,
            )

            self.assertEqual(output, final)
            self.assertTrue(final.exists())
            confirmed_data = cli.read_json(confirmed)
            self.assertEqual(confirmed_data["outputs"]["human_review_submission"]["submitted_by"], "timeout_default")
            self.assertEqual(
                confirmed_data["outputs"]["human_review_submission"]["auto_approved_after_seconds"],
                120,
            )

    def test_build_final_workbook_command_is_registered(self) -> None:
        parser = cli.build_parser()
        args = parser.parse_args(
            [
                "build-final-workbook",
                "--stage-output",
                "stage.json",
                "--confirmed-json",
                "confirmed.json",
                "--output",
                "final.xlsx",
            ]
        )

        self.assertIs(args.func, cli.cmd_build_final_workbook)

    def test_build_final_workbook_from_human_review_command_is_registered(self) -> None:
        parser = cli.build_parser()
        args = parser.parse_args(
            [
                "build-final-workbook-from-human-review",
                "--stage-output",
                "stage.json",
                "--submission-json",
                "submission.json",
                "--confirmed-json",
                "confirmed.json",
                "--output",
                "final.xlsx",
            ]
        )

        self.assertIs(args.func, cli.cmd_build_final_workbook_from_human_review)

    def test_build_final_workbook_from_human_review_timeout_command_is_registered(self) -> None:
        parser = cli.build_parser()
        args = parser.parse_args(
            [
                "build-final-workbook-from-human-review",
                "--stage-output",
                "stage.json",
                "--default-approved-after-timeout",
                "120",
                "--confirmed-json",
                "confirmed.json",
                "--output",
                "final.xlsx",
            ]
        )

        self.assertIs(args.func, cli.cmd_build_final_workbook_from_human_review)
        self.assertEqual(args.default_approved_after_timeout, 120)

    def test_validate_finalization_ready_command_is_registered(self) -> None:
        parser = cli.build_parser()
        args = parser.parse_args(
            [
                "validate-finalization-ready",
                "--stage-output",
                "stage.json",
            ]
        )

        self.assertIs(args.func, cli.cmd_validate_finalization_ready)

    def test_generate_workbook_from_workbook_rows(self) -> None:
        stage = self.workbook_stage()
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "out.xlsx"
            cli.generate_workbook(stage, output)
            from openpyxl import load_workbook

            wb = load_workbook(output)
            ws = wb.active
            headers = [ws.cell(1, col).value for col in range(1, 14)]
            self.assertEqual(headers, cli.CANONICAL_COLUMNS)
            self.assertEqual(ws.max_column, 13)
            self.assertIsNone(ws["K2"].hyperlink)
            self.assertIn("以上信息于", ws.cell(ws.max_row, 1).value)

    def test_generate_workbook_preserves_template_cell_alignment(self) -> None:
        stage = self.workbook_stage()
        with tempfile.TemporaryDirectory() as temp_dir:
            from openpyxl import Workbook, load_workbook
            from openpyxl.styles import Alignment, PatternFill

            template = Path(temp_dir) / "template.xlsx"
            wb = Workbook()
            ws = wb.active
            for col_index, column in enumerate(cli.CANONICAL_COLUMNS, 1):
                ws.cell(1, col_index, column)
                ws.cell(2, col_index, f"sample-{column}")
            ws["C1"].fill = PatternFill(fill_type="solid", fgColor="FFED7D31")
            ws["F2"].alignment = Alignment(horizontal=None, vertical="center", wrap_text=True)
            wb.save(template)

            output = Path(temp_dir) / "out.xlsx"
            cli.generate_workbook(stage, output, template)
            generated = load_workbook(output).active
            self.assertEqual(generated["C1"].fill.fgColor.rgb, "FFED7D31")
            self.assertIsNone(generated["F2"].alignment.horizontal)
            self.assertEqual(generated["F2"].alignment.vertical, "center")
            self.assertTrue(generated["F2"].alignment.wrap_text)

    def test_generate_workbook_rejects_rp_summary_not_source_excerpt(self) -> None:
        stage = self.workbook_stage(
            {
                "RP字数要求": {
                    "value": "This page explains the research statement requirements.\n信息来源：https://example.edu/rp",
                    "evidence_fields": ["rp_requirement_example"],
                }
            }
        )
        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "RP字数要求"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_rejects_school_name_english_first(self) -> None:
        stage = self.workbook_stage(
            {
                "学校名称（中英文）": {
                    "value": "Example University\n示例大学",
                    "evidence_fields": [],
                }
            }
        )
        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "学校名称"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_rejects_deadline_without_reference_prefix(self) -> None:
        stage = self.workbook_stage(
            {
                "申请截止日期": {
                    "value": "Applications may be submitted at any time.\nhttps://example.edu/apply",
                    "evidence_fields": ["deadline_description_example"],
                }
            }
        )
        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "申请截止日期"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_rejects_mentor_note_without_star_label(self) -> None:
        stage = self.workbook_stage(
            {
                "导师研究方向（论文）": {
                    "value": (
                        "导师姓名：Example Mentor\n"
                        "性别：女\n"
                        "职称：Professor\n\n"
                        "注：建议学生主要关注该导师：Macroeconomics, Public Finance\n\n"
                        "文章：\n"
                        "Example Mentor. (2025). The future of global economic power. Oxford Review of Economic Policy."
                    ),
                    "evidence_fields": ["mentor_research_example", "mentor_publication_example"],
                }
            }
        )
        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "导师研究方向"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_rejects_medium_fit_recommendation(self) -> None:
        stage = self.workbook_stage(
            {
                "推荐理由": {
                    "value": "中等匹配。作为第五候选可保留。",
                    "evidence_fields": ["recommendation_example"],
                }
            }
        )
        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "推荐理由"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_rejects_requirement_sections_without_links(self) -> None:
        stage = self.workbook_stage(
            {
                "申请要求及材料": {
                    "value": (
                        "1.语言要求：IELTS requirement: 7.0\n\n"
                        "2.学位和成绩要求：Admission requires a bachelor's degree.\n"
                        "https://example.edu/admissions\n\n"
                        "3.具体申请材料，请见详情页\n"
                        "https://example.edu/how-to-apply"
                    ),
                    "evidence_fields": ["application_material_language", "degree_requirement_example"],
                }
            }
        )
        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "申请要求及材料"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_rejects_requirement_links_not_after_content(self) -> None:
        stage = self.workbook_stage(
            {
                "申请要求及材料": {
                    "value": (
                        "1.雅思：雅思总分：7.0 | 阅读：无 | 听力：无 | 口语：无 | 写作：无\n"
                        "来源链接：https://example.edu/language\n\n"
                        "2.托福：托福总分：100 | 阅读：无 | 听力：无 | 口语：无 | 写作：无\n"
                        "来源链接：https://example.edu/language\n\n"
                        "3.学位和成绩要求：https://example.edu/admissions\n"
                        "Admission requires a bachelor's degree.\n\n"
                        "4.GRE & GMAT\n"
                        "不需要\n\n"
                        "5.具体申请材料，请见详情页\n"
                        "https://example.edu/how-to-apply"
                    ),
                    "evidence_fields": ["application_material_language", "degree_requirement_example"],
                }
            }
        )
        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "source links after content"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_rejects_compact_language_block_with_multiple_test_types(self) -> None:
        stage = self.workbook_stage(
            {
                "申请要求及材料": {
                    "value": (
                        "1.语言要求：IELTS Academic 7.5 overall; TOEFL iBT 109 overall\n"
                        "https://example.edu/language\n\n"
                        "2.学位和成绩要求：Admission requires a master's degree.\n"
                        "https://example.edu/admissions\n\n"
                        "3.具体申请材料，请见详情页\n"
                        "https://example.edu/how-to-apply"
                    ),
                    "evidence_fields": ["application_material_language", "degree_requirement_example"],
                }
            }
        )

        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "detailed IELTS/TOEFL"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_rejects_compact_language_block_with_single_test_type(self) -> None:
        stage = self.workbook_stage(
            {
                "申请要求及材料": {
                    "value": (
                        "1.语言要求：IELTS Academic 7.5 overall\n"
                        "https://example.edu/language\n\n"
                        "2.学位和成绩要求：Admission requires a master's degree.\n"
                        "https://example.edu/admissions\n\n"
                        "3.具体申请材料，请见详情页\n"
                        "https://example.edu/how-to-apply"
                    ),
                    "evidence_fields": ["application_material_language", "degree_requirement_example"],
                }
            }
        )

        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "Pattern B"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_accepts_compact_requirement_when_no_language_scores_published(self) -> None:
        stage = self.workbook_stage(
            {
                "申请要求及材料": {
                    "value": (
                        "1.语言要求：官网未明确列出可拆分语言考试分项要求；以官网为准。\n"
                        "https://example.edu/language\n\n"
                        "2.学位和成绩要求：Admission requires a master's degree.\n"
                        "https://example.edu/admissions\n\n"
                        "3.具体申请材料，请见详情页\n"
                        "https://example.edu/how-to-apply"
                    ),
                    "evidence_fields": ["application_material_language", "degree_requirement_example"],
                }
            }
        )

        cli.validate_workbook_content(stage)

    def test_generate_workbook_accepts_detailed_language_block_with_pte(self) -> None:
        stage = self.workbook_stage(
            {
                "申请要求及材料": {
                    "value": (
                        "1.雅思：雅思总分：7.5 | 阅读：7.0 | 听力：7.0 | 口语：6.5 | 写作：7.0\n"
                        "2.托福：托福总分：109 | 听力：24 | 口语：22 | 阅读：25 | 写作：27\n"
                        "3.PTE：总分：78 | 阅读：70 | 听力：70 | 口语：62 | 写作：70\n"
                        "https://example.edu/language\n\n"
                        "4.学位和成绩要求：Admission requires a master's degree.\n"
                        "https://example.edu/admissions\n\n"
                        "5.具体申请材料，请见详情页\n"
                        "https://example.edu/how-to-apply"
                    ),
                    "evidence_fields": ["application_material_language", "degree_requirement_example"],
                }
            }
        )

        cli.validate_workbook_content(stage)

    def test_generate_workbook_accepts_historical_us_law_requirement_format(self) -> None:
        stage = self.workbook_stage(
            {
                "申请要求及材料": {
                    "value": (
                        "1、雅思（IELTS）\n"
                        "雅思总分：7.0 | 阅读：7.5 | 听力：7.5 | 口语：7.0 | 写作：7.0\n"
                        "来源链接：https://example.edu/language\n\n"
                        "2、托福（TOEFL）\n"
                        "托福总分：100 | 阅读：26 | 听力：26 | 口语：22 | 写作：22\n"
                        "托福总分 from 21 January 2026：无 | 阅读：无 | 听力：无 | 口语：无 | 写作：无\n"
                        "来源链接：https://example.edu/language\n\n"
                        "3、学位和成绩要求（Degree Requirements）\n"
                        "Admission requires a bachelor's degree.\n"
                        "来源链接：https://example.edu/admissions\n\n"
                        "4、GRE & GMAT\n"
                        "不需要\n\n"
                        "5、申请材料链接\n"
                        "https://example.edu/how-to-apply"
                    ),
                    "evidence_fields": ["application_material_language", "degree_requirement_example"],
                }
            }
        )

        cli.validate_workbook_content(stage)

    def test_requirement_pattern_b_builder_output_passes_workbook_validation(self) -> None:
        requirement_value = cli.build_requirement_pattern_b(
            {
                "ielts": {
                    "overall": "6.5",
                    "reading": "6.0",
                    "listening": "6.0",
                    "speaking": "6.0",
                    "writing": "6.0",
                    "source_url": "https://example.edu/language",
                },
                "toefl": {
                    "overall": "85",
                    "source_url": "https://example.edu/language",
                    "from_21_january_2026": {
                        "overall": "4.5",
                        "reading": "4.0",
                        "listening": "4.5",
                        "speaking": "4.0",
                        "writing": "4.5",
                    },
                },
                "degree_requirements": {
                    "text": "Admission requires a bachelor's degree.",
                    "source_url": "https://example.edu/admissions",
                },
                "materials": {"source_url": "https://example.edu/how-to-apply"},
            }
        )
        stage = self.workbook_stage(
            {
                "申请要求及材料": {
                    "value": requirement_value,
                    "evidence_fields": ["application_material_language", "degree_requirement_example"],
                }
            }
        )

        self.assertIn("1、雅思（IELTS）", requirement_value)
        self.assertIn("2、托福（TOEFL）", requirement_value)
        self.assertIn("托福总分 from 21 January 2026：4.5", requirement_value)
        self.assertNotIn("PTE", requirement_value)
        self.assertIn("4、GRE & GMAT\n不需要", requirement_value)
        cli.validate_workbook_content(stage)

    def test_generate_workbook_rejects_rp_programme_page_fallback_when_deep_source_exists(self) -> None:
        stage = self.workbook_stage()
        data = stage.model_dump(mode="json")
        for item in data["evidence"]:
            if item["field"] == "rp_requirement_example":
                item["source_kind"] = "programme_page_fallback"
                item["deep_source_available"] = True
                item["source_search_path"] = [
                    "https://example.edu/program",
                    "https://example.edu/proposal-guide",
                ]
                item["fallback_risk"] = "Deep proposal guide was available but not used."
        stage = cli.StageOutput.model_validate(data)

        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "RP字数要求"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_rejects_scholarship_manual_application_narrative(self) -> None:
        stage = self.workbook_stage(
            {
                "奖学金项目": {
                    "value": (
                        "仅供参考\n"
                        "Example Doctoral Scholarship：Students must submit a separate funding form and meet eligibility rules.\n"
                        "是否需要手动申请：需要。\n"
                        "https://example.edu/scholarships"
                    ),
                    "evidence_fields": ["scholarship_deadline_example"],
                }
            }
        )

        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "奖学金项目"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_rejects_tuition_placeholder_without_amount(self) -> None:
        stage = self.workbook_stage(
            {
                "学费": {
                    "value": (
                        "2027/28 未发布；School of Law 官方费用页目前指向 fee schedules，"
                        "具体金额需以最新 PGR fee schedule 或 offer 为准。\n"
                        "https://example.edu/fees"
                    ),
                    "evidence_fields": ["tuition_example"],
                }
            }
        )

        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(
            ValueError, "must include an official published tuition amount"
        ):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_accepts_tuition_fallback_cycle_amount(self) -> None:
        stage = self.workbook_stage(
            {
                "学费": {
                    "value": (
                        "2027/28 未发布；2025/26 Full-time Overseas: £23,750 per year.\n"
                        "https://example.edu/fees"
                    ),
                    "evidence_fields": ["tuition_example"],
                }
            }
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            output = cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")
            self.assertTrue(output.exists())

    def test_generate_workbook_accepts_macao_pataca_tuition_amount(self) -> None:
        stage = self.workbook_stage(
            {
                "学费": {
                    "value": (
                        "2026/27 PhD tuition within normative study period: MOP 150,000; "
                        "8 installments of MOP 18,750.\n"
                        "https://example.edu/fees"
                    ),
                    "evidence_fields": ["tuition_example"],
                }
            }
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            output = cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")
            self.assertTrue(output.exists())

    def test_generate_workbook_rejects_empty_publications_without_none_evidence(self) -> None:
        stage = self.workbook_stage(
            {
                "导师研究方向（论文）": {
                    "value": (
                        "导师姓名：Example Mentor\n"
                        "性别：未明确\n"
                        "职称：Professor\n\n"
                        "注：建议学生主要关注该导师：Macroeconomics, Public Finance\n\n"
                        "文章：\n"
                        "无"
                    ),
                    "evidence_fields": ["mentor_research_example"],
                }
            }
        )
        with tempfile.TemporaryDirectory() as temp_dir, self.assertRaisesRegex(ValueError, "导师研究方向"):
            cli.generate_workbook(stage, Path(temp_dir) / "out.xlsx")

    def test_generate_workbook_accepts_historical_mentor_article_variants(self) -> None:
        stage = self.workbook_stage(
            {
                "导师研究方向（论文）": {
                    "value": (
                        "导师姓名: Example Mentor\n"
                        "性别：未明确\n"
                        "职称：Professor\n"
                        "*注：建议学生关注该导师：Macroeconomics, Public Finance\n\n"
                        "近期文章：\n"
                        "Example Mentor. (2025). The future of global economic power. Oxford Review of Economic Policy."
                    ),
                    "evidence_fields": ["mentor_research_example", "mentor_publication_example"],
                }
            }
        )
        cli.validate_workbook_content(stage)

    def test_cli_validate_stage(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "stage.json"
            path.write_text(
                json.dumps(
                    {
                        "case_id": "case-1",
                        "stage": "review",
                        "status": "blocked",
                        "inputs": {},
                        "outputs": {},
                        "evidence": [],
                        "risks": [{"message": "not enough candidates", "severity": "blocking"}],
                        "review_items": [],
                        "next_action": {},
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(cli.main(["validate-stage", str(path)]), 0)

    def daily_batch_sample(self) -> str:
        return """
十个需求

冯熙
【择导需求】
1. 申请入学年份（entry year）：27秋
2. 意向国家：澳门、新西兰
3. 具体意向院校：澳门大学2，澳科大1，奥塔哥1，奥克兰1
5. 专业范围：合作教育、跨境教育
7. 能否接受交叉学科：可以接受交叉 但是不太能太偏ai 偏性别学 管理学交叉都可以接受
10. 参考导师主页链接及是否可以纳入本次择导：
https://fed.um.edu.mo/zh-hant/xin-guo/
https://fed.um.edu.mo/zh-hant/xin-guo/
https://www.otago.ac.nz/education/staff/vivienne-anderson
11. 其他特殊需求：需要有奖学金
【业务详情】“内部业务信息（请勿发给学生）”
沟通与协调专员：Winnie择导类型：1轮 结算 择导个数：5个DDL：4.22
❌是否避开之前导师：/
❌是否避开之前院校：/

陈隆
1. 申请入学年份（entry year）：2027秋季
2. 意向国家：中国香港
3. 具体意向院校：港大、港中文
4. 有无院校排名偏好：世界前50
5. 专业范围：优先民族音乐学 、中国音乐研究-7、其次音乐教育【优先于器乐】-3（如果民族音乐学 、中国音乐研究导师名额不够自动划入音乐教育方向）
11. 其他特殊需求：需要申请宿舍；学生为香港身份
【业务详情】“内部业务信息（请勿发给学生）”
沟通与协调专员：Amanda zhang
择导类型：第一批择导(结算)
择导个数：10个
DDL：4.22

戴婕安
1、申请年份（entry year）：2027
2、意向国家/地区：香港-4个名额 澳门-2个 台湾-4个
3、具体意向院校：港大 港中文 澳门大学 台湾都可以
5、专业范围：autism+decision making+Gaba
6、❌不接受的学校/专业/地理位置：不要社会和组织心理
7、是否有其他特殊需求（导师/奖学金）：必须有奖学金
8、能否接受交叉学科：否
💁【业务详情】
客户经理：Arianna，择导类型：第2轮择导(结算)，择导个数：10，DDL：4.22
❌是否避开之前导师：是
❌是否避开之前院校：否

刘弦歌
1、申请年份（entry year）：2027年
2、意向国家：美国
3、具体意向院校：
1.USC（南加州大学）：选择2-3个导师
2.洛杉矶比较近的学校，2小时通勤的学校。以专业匹配度来看，不限制qs排名。选2个学校。每个学校1-2个导师
4、专业范围：
1.导演
2.编剧
3.制片
4.电影产业与市场：偏实践
6、❌不接受的学校/专业/地理位置：不要偏理论，毕业要求不能是交论文的方式。
7、是否有其他特殊需求：只要实践型phd，不能是理论型。https://cinema.usc.edu/imap/index.cfm
8、能否接受交叉学科：是
❌是否避开之前导师：否
❌是否避开之前院校：否

周炫
1、申请年份（entry year）：27年秋季
2、意向国家：香港、新加坡、澳大利亚、欧陆
3、具体意向院校：香港：港三+港城/新加坡：新二/澳大利亚：墨尔本大学、悉尼大学、新南威尔士大学/荷兰：阿姆斯特丹大学/德国：慕尼黑大学、柏林自由大学
4、意向学校排名：QS50（上述列出来学校可以接受）
5、专业范围：计算传播+平台社群生态和计算传播+政治传播
7、是否有其他特殊需求：意向学校每个学校筛导1位
8、能否接受交叉学科：可以
3.【业务详情】
客户经理：Nelly
择导类型：第1轮择导
择导数量：13
DDL: 2025年4月23日
"""

    def test_parse_daily_batch_extracts_hard_quotas_and_constraints(self) -> None:
        batch = cli.parse_daily_batch_text(self.daily_batch_sample(), "2026-04-26")
        students = {student["student_name"]: student for student in batch["students"]}

        self.assertEqual(batch["declared_student_count"], 10)
        self.assertEqual(batch["parsed_student_count"], 5)
        self.assertIn("declared_count_mismatch", batch["warnings"][0]["code"])

        feng = students["冯熙"]
        self.assertEqual(feng["degree_level"], "PhD")
        self.assertEqual(feng["entry_year"], "2027 Fall")
        self.assertEqual(feng["target_count"], 5)
        self.assertEqual(
            [(quota["name"], quota["count"]) for quota in feng["hard_quotas"]["schools"]],
            [("澳门大学", 2), ("澳门科技大学", 1), ("奥塔哥大学", 1), ("奥克兰大学", 1)],
        )
        self.assertEqual(
            feng["user_seeded_mentors"],
            [
                {"url": "https://fed.um.edu.mo/zh-hant/xin-guo/"},
                {"url": "https://www.otago.ac.nz/education/staff/vivienne-anderson"},
            ],
        )
        self.assertIn("scholarship_required", feng["hard_constraints"])
        self.assertIn("avoid_too_ai", feng["soft_constraints"])

        chen = students["陈隆"]
        self.assertEqual(
            [(quota["name"], quota["count"]) for quota in chen["hard_quotas"]["directions"]],
            [("民族音乐学/中国音乐研究", 7), ("音乐教育", 3)],
        )
        self.assertIn("housing_required", chen["special_notes"])
        self.assertIn("hk_identity", chen["special_notes"])

        dai = students["戴婕安"]
        self.assertEqual(
            [(quota["name"], quota["count"]) for quota in dai["hard_quotas"]["regions"]],
            [("香港", 4), ("澳门", 2), ("台湾", 4)],
        )
        self.assertIn("no_interdisciplinary", dai["hard_constraints"])
        self.assertEqual(dai["risks"][0]["code"], "previous_mentor_blacklist_missing")

        liu = students["刘弦歌"]
        self.assertIn("practice_phd_only", liu["hard_constraints"])
        self.assertIn("no_theory", liu["hard_constraints"])
        self.assertIn("no_thesis_graduation", liu["hard_constraints"])
        self.assertEqual(liu["user_seeded_mentors"][0]["url"], "https://cinema.usc.edu/imap/index.cfm")

        zhou = students["周炫"]
        self.assertTrue(zhou["hard_quotas"]["per_school"])
        self.assertEqual(zhou["target_count"], 13)
        self.assertEqual(zhou["business"]["deadline"], "2025-04-23")

    def test_parse_daily_batch_builds_structured_requirement_table(self) -> None:
        batch = cli.parse_daily_batch_text(self.daily_batch_sample(), "2026-04-26")
        feng = {student["student_name"]: student for student in batch["students"]}["冯熙"]
        table = feng["structured_requirement_table"]

        def value(module: str, field: str) -> str:
            for row in table:
                if row["module"] == module and row["field"] == field:
                    return row["value"]
            self.fail(f"missing structured requirement row: {module} / {field}")

        self.assertEqual(table[0], {"module": "基本信息", "field": "学生姓名", "value": "冯熙"})
        self.assertEqual(value("基本信息", "申请层级"), "PhD（默认）")
        self.assertEqual(value("基本信息", "申请入学年份"), "2027 Fall")
        self.assertEqual(value("申请需求", "意向国家 / 地区"), "澳门、新西兰")
        self.assertEqual(value("申请需求", "具体意向院校"), "澳门大学2，澳科大1，奥塔哥1，奥克兰1")
        self.assertEqual(value("申请需求", "院校筛选逻辑 / 名额分配"), "澳门大学：2；澳门科技大学：1；奥塔哥大学：1；奥克兰大学：1")
        self.assertEqual(value("专业方向", "专业范围"), "合作教育、跨境教育")
        self.assertEqual(value("交叉学科", "是否接受交叉学科"), "可以接受交叉 但是不太能太偏ai 偏性别学 管理学交叉都可以接受")
        self.assertEqual(value("参考导师", "参考导师主页链接"), "https://fed.um.edu.mo/zh-hant/xin-guo/\nhttps://www.otago.ac.nz/education/staff/vivienne-anderson")
        self.assertEqual(value("奖学金需求", "奖学金要求"), "需要有奖学金")
        self.assertEqual(value("内部业务信息", "沟通 / 协调专员"), "Winnie")
        self.assertEqual(value("内部业务信息", "择导个数"), "5")

    def test_parse_daily_batch_keeps_recent_publication_out_of_interdisciplinary_field(self) -> None:
        batch = cli.parse_daily_batch_text(
            """
冯熙
【择导需求】
1. 申请入学年份（entry year）：27秋
5. 专业范围：合作教育、跨境教育
7. 能否接受交叉学科：可以接受交叉 但是不太能太偏ai 偏性别学 管理学交叉都可以接受
8. 是否接受导师5年内有相关方向期刊发表（如导师3年内无相关发表）：否
11. 其他特殊需求：需要有奖学金
""",
            "2026-04-27",
        )
        table = batch["students"][0]["structured_requirement_table"]

        def value(module: str, field: str) -> str:
            for row in table:
                if row["module"] == module and row["field"] == field:
                    return row["value"]
            self.fail(f"missing structured requirement row: {module} / {field}")

        self.assertEqual(value("交叉学科", "是否接受交叉学科"), "可以接受交叉 但是不太能太偏ai 偏性别学 管理学交叉都可以接受")
        self.assertEqual(value("导师要求", "近年发表要求"), "否")

    def test_requirement_analysis_does_not_decide_reference_mentor_inclusion(self) -> None:
        batch = cli.parse_daily_batch_text(
            """
冯熙
【择导需求】
1. 申请入学年份（entry year）：27秋
10. 参考导师主页链接及是否可以纳入本次择导：（有合适的可以列入择导）
https://fed.um.edu.mo/zh-hant/xin-guo/
11. 其他特殊需求：需要有奖学金
""",
            "2026-04-27",
        )
        table = batch["students"][0]["structured_requirement_table"]

        def value(module: str, field: str) -> str:
            for row in table:
                if row["module"] == module and row["field"] == field:
                    return row["value"]
            self.fail(f"missing structured requirement row: {module} / {field}")

        self.assertEqual(value("参考导师", "参考导师主页链接"), "https://fed.um.edu.mo/zh-hant/xin-guo/")
        self.assertEqual(value("参考导师", "是否可纳入"), "")

    def test_parse_daily_batch_flags_complex_interdisciplinary_review(self) -> None:
        batch = cli.parse_daily_batch_text(self.daily_batch_sample(), "2026-04-26")
        students = {student["student_name"]: student for student in batch["students"]}
        feng = students["冯熙"]
        dai = students["戴婕安"]

        self.assertEqual(feng["interdisciplinary_review"]["status"], "review_required")
        self.assertTrue(feng["interdisciplinary_review"]["requires_iterative_confirmation"])
        self.assertIn("confirm_main_discipline_anchor", feng["interdisciplinary_review"]["review_steps"])
        self.assertIn("evaluate_candidate_department_fit", feng["interdisciplinary_review"]["review_steps"])
        self.assertIn("complex_interdisciplinary_review", feng["soft_constraints"])
        self.assertIn(
            "complex_interdisciplinary_review_required",
            [risk["code"] for risk in feng["risks"]],
        )

        self.assertEqual(dai["interdisciplinary_review"]["status"], "not_required")
        self.assertFalse(dai["interdisciplinary_review"]["requires_iterative_confirmation"])

    def test_parse_daily_batch_rounds_and_previous_round_exclusions(self) -> None:
        batch = cli.parse_daily_batch_text(
            """
张三
1. 申请入学年份（entry year）：2027秋
2. 意向国家：中国香港
5. 专业范围：教育学
【业务详情】
客户经理：Nelly
择导类型：第三轮择导
择导个数：3
DDL：4.23
❌是否避开之前导师：是
❌是否避开之前院校：否

李四
1. 申请入学年份（entry year）：2027秋
2. 意向国家：中国香港
5. 专业范围：传播学
【业务详情】
择导类型：第4轮择导
避开的择导轮数：第1轮、第3轮
择导个数：2
❌是否避开之前导师：是

王五
1. 申请入学年份（entry year）：2027秋
2. 意向国家：中国香港
5. 专业范围：教育学
【业务详情】
择导类型：第2轮择导
避开之前所有导师为是
""",
            "2026-04-26",
        )
        students = {student["student_name"]: student for student in batch["students"]}

        zhang = students["张三"]
        self.assertEqual(zhang["selection_round"]["current_round"], 3)
        self.assertEqual(zhang["selection_round"]["round_label"], "第 3 轮")
        self.assertTrue(zhang["exclusion_policy"]["avoid_previous_mentors"])
        self.assertEqual(zhang["exclusion_policy"]["mentor_rounds_to_avoid"], [1, 2])
        self.assertFalse(zhang["exclusion_policy"]["avoid_previous_schools"])

        li = students["李四"]
        self.assertEqual(li["selection_round"]["current_round"], 4)
        self.assertEqual(li["exclusion_policy"]["mentor_rounds_to_avoid"], [1, 3])
        self.assertEqual(li["exclusion_policy"]["mentor_round_labels_to_avoid"], ["第 1 轮", "第 3 轮"])

        wang = students["王五"]
        self.assertTrue(wang["exclusion_policy"]["avoid_previous_mentors"])
        self.assertEqual(wang["exclusion_policy"]["mentor_rounds_to_avoid"], [1])

    def test_parse_daily_batch_round_one_and_parenthetical_no_blacklist(self) -> None:
        batch = cli.parse_daily_batch_text(
            """
冯熙
1. 申请入学年份（entry year）：27秋
【业务详情】
沟通与协调专员：Winnie择导类型：1轮 结算 择导个数：5个DDL：4.22
❌是否避开之前导师：/
❌是否避开之前院校：/

陈隆
1. 申请入学年份（entry year）：2027秋季
【业务详情】
择导类型：第一批择导(结算)
❌是否避开之前导师（请上传过往择导表并注明需避开导师）：否
❌是否避开之前院校（请上传过往择导表并注明需避开院校）：否
""",
            "2026-04-26",
        )
        students = {student["student_name"]: student for student in batch["students"]}
        self.assertEqual(students["冯熙"]["selection_round"]["current_round"], 1)
        self.assertFalse(students["冯熙"]["exclusion_policy"]["avoid_previous_mentors"])
        self.assertEqual(students["陈隆"]["selection_round"]["current_round"], 1)
        self.assertFalse(students["陈隆"]["exclusion_policy"]["avoid_previous_mentors"])
        self.assertFalse(students["陈隆"]["exclusion_policy"]["avoid_previous_schools"])

    def test_parse_daily_batch_target_count_without_colon_and_negative_blacklist(self) -> None:
        batch = cli.parse_daily_batch_text(
            """
周宇
择导需求】第一轮筛选10位
1、申请入学年份(entry year):  27fall
💁【业务详情】
沟通与协调专员：Jennifer，择导类型：第1轮择导，择导个数10个，DDL：❌是否避开之前导师：无

王禹昕
【择导需求】
1、申请年份（entry year）：27fall
客户经理：Alissia，择导类型：二轮择导，择导个数：10，DDL：❌是否避开之前导师：
""",
            "2026-04-26",
        )
        students = {student["student_name"]: student for student in batch["students"]}

        self.assertEqual(students["周宇"]["target_count"], 10)
        self.assertFalse(students["周宇"]["exclusion_policy"]["avoid_previous_mentors"])
        self.assertEqual(students["王禹昕"]["target_count"], 10)
        self.assertFalse(students["王禹昕"]["exclusion_policy"]["avoid_previous_mentors"])

    def test_parse_daily_batch_docx_and_txt_inputs_match(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            text_path = temp / "requirements.txt"
            docx_path = temp / "requirements.docx"
            text_path.write_text(self.daily_batch_sample(), encoding="utf-8")
            xml_text = (
                "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>"
                "<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">"
                "<w:body>"
                + "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in self.daily_batch_sample().splitlines())
                + "</w:body></w:document>"
            )
            with zipfile.ZipFile(docx_path, "w") as archive:
                archive.writestr("[Content_Types].xml", "")
                archive.writestr("word/document.xml", xml_text)

            text_batch = cli.parse_daily_batch_input(text_path, "2026-04-26")
            docx_batch = cli.parse_daily_batch_input(docx_path, "2026-04-26")

        self.assertEqual(text_batch["students"], docx_batch["students"])

    def test_run_daily_batch_finalizes_ready_case_and_marks_missing_stage_needs_attention(self) -> None:
        stage = self.workbook_stage()
        stage.outputs["workbook_rows"][0]["candidate_id"] = "c01"
        stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "c01",
                "mentor_name": "Checked Mentor",
                "mentor_homepage_url": "https://example.edu/checked",
                "school": "Example University",
                "school_name_zh": "绀轰緥澶у",
                "school_name_en": "Example University",
                "human_review_checked": True,
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["history"],
                "selection_reason": "Human approved this selected mentor.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            cases_root = temp / "cases"
            daily_root = temp / "daily_runs" / "2026-04-26"
            ready_stage = temp / "ready_human_review.json"
            cli.write_json(ready_stage, stage.model_dump(mode="json"))
            batch_json = daily_root / "batch_requirements.json"
            cli.write_json(
                batch_json,
                {
                    "batch_id": "2026-04-26",
                    "date": "2026-04-26",
                    "generated_at": "2026-04-26T00:00:00+00:00",
                    "declared_student_count": 2,
                    "parsed_student_count": 2,
                    "warnings": [],
                    "students": [
                        {
                            "student_name": "Ready Student",
                            "case_id": "ready-student",
                            "entry_year": "2027 Fall",
                            "degree_level": "PhD",
                            "selection_round": {"current_round": 3, "round_label": "第 3 轮"},
                            "target_count": 1,
                            "raw_text": "Ready Student requirement",
                            "stage_output": str(ready_stage),
                        },
                        {
                            "student_name": "Needs Attention Student",
                            "case_id": "needs-attention-student",
                            "entry_year": "2027 Fall",
                            "degree_level": "PhD",
                            "target_count": 1,
                            "raw_text": "Needs Attention Student requirement",
                        },
                    ],
                },
            )

            result = cli.run_daily_batch(
                batch_json,
                cases_root,
                concurrency=2,
                auto_final_timeout=120,
                preflight=False,
            )

            by_student = {item["student_name"]: item for item in result["cases"]}
            ready = by_student["Ready Student"]
            needs_attention = by_student["Needs Attention Student"]

            self.assertEqual(ready["status"], "completed")
            self.assertEqual(result["execution_strategy"]["heavy_case_concurrency"], 2)
            self.assertIn("lightweight", result["execution_strategy"]["policy"])
            self.assertEqual(Path(ready["case_dir"]).parts[-3:], ("Ready Student", "第 3 轮", "择导结果"))
            self.assertEqual(Path(ready["final_workbook"]).name, "择导结果.xlsx")
            self.assertTrue(Path(ready["human_review_html"]).exists())
            self.assertTrue(Path(ready["confirmed_json"]).exists())
            self.assertTrue(Path(ready["final_workbook"]).exists())
            self.assertFalse(Path(ready["final_workbook"]).with_suffix(".preview.xlsx").exists())
            self.assertTrue((Path(ready["case_dir"]) / "raw_brief.txt").exists())
            self.assertFalse((Path(ready["case_dir"]) / "raw_brief.md").exists())
            self.assertTrue((Path(ready["case_dir"]) / "structured_requirement_table.json").exists())
            self.assertTrue((Path(ready["case_dir"]) / "structured_requirement_table.md").exists())
            self.assertTrue((Path(needs_attention["case_dir"]) / "raw_brief.txt").exists())
            self.assertFalse((Path(needs_attention["case_dir"]) / "raw_brief.md").exists())
            self.assertTrue((Path(needs_attention["case_dir"]) / "structured_requirement_table.json").exists())
            self.assertTrue((Path(needs_attention["case_dir"]) / "structured_requirement_table.md").exists())
            confirmed = cli.read_json(Path(ready["confirmed_json"]))
            self.assertEqual(confirmed["outputs"]["human_review_submission"]["submitted_by"], "timeout_default")
            self.assertEqual(needs_attention["status"], "needs_attention")
            self.assertEqual(needs_attention["attention"]["code"], "stage_output_missing")
            self.assertTrue((daily_root / "index.html").exists())
            index_html = (daily_root / "index.html").read_text(encoding="utf-8-sig")
            self.assertIn("第 3 轮", index_html)
            self.assertIn("择导结果", index_html)
            self.assertTrue((daily_root / "summary.json").exists())

    def test_run_daily_batch_rejects_reused_previous_round_mentor_without_blocking_batch(self) -> None:
        old_stage = self.workbook_stage()
        old_stage.outputs["workbook_rows"][0]["candidate_id"] = "old"
        old_stage.outputs["workbook_rows"][0]["mentor_name"] = "Old Mentor"
        old_stage.outputs["workbook_rows"][0]["cells"]["导师研究方向（论文）"]["value"] = (
            "导师姓名：Old Mentor\n"
            "性别：未明确\n"
            "职称：Professor\n\n"
            "*注：建议学生主要关注该导师：Education\n\n"
            "文章：\n"
            "Old Mentor. (2025). Example article. Example Journal."
        )

        current_stage = self.workbook_stage()
        current_stage.outputs["workbook_rows"][0]["candidate_id"] = "old"
        current_stage.outputs["workbook_rows"][0]["mentor_name"] = "Old Mentor"
        current_stage.outputs["workbook_rows"][0]["cells"]["导师研究方向（论文）"]["value"] = (
            "导师姓名：Old Mentor\n"
            "性别：未明确\n"
            "职称：Professor\n\n"
            "*注：建议学生主要关注该导师：Education\n\n"
            "文章：\n"
            "Old Mentor. (2025). Example article. Example Journal."
        )
        current_stage.outputs["candidate_review_rows"] = [
            {
                "candidate_id": "old",
                "mentor_name": "Old Mentor",
                "mentor_homepage_url": "https://example.edu/old",
                "school": "Example University",
                "school_name_zh": "示例大学",
                "school_name_en": "Example University",
                "human_review_checked": True,
                "review_decision": "selected",
                "fit_level": "high",
                "matched_user_terms": ["education"],
                "selection_reason": "Fits the student direction, but should be excluded by previous-round policy.",
                "selection_evidence_fields": ["mentor_research_example"],
                "homepage_scope": "individual_profile",
                "homepage_verified": True,
                "evidence_fields": ["mentor_research_example"],
            }
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            cases_root = temp / "cases"
            previous_dir = cases_root / "Round Student" / "第 1 轮" / "择导结果"
            previous_dir.mkdir(parents=True)
            cli.generate_workbook(old_stage, previous_dir / "择导结果.xlsx")

            daily_root = temp / "daily_runs" / "2026-04-26"
            stage_path = temp / "current_human_review.json"
            cli.write_json(stage_path, current_stage.model_dump(mode="json"))
            batch_json = daily_root / "batch_requirements.json"
            cli.write_json(
                batch_json,
                {
                    "batch_id": "2026-04-26",
                    "date": "2026-04-26",
                    "generated_at": "2026-04-26T00:00:00+00:00",
                    "declared_student_count": 1,
                    "parsed_student_count": 1,
                    "warnings": [],
                    "students": [
                        {
                            "student_name": "Round Student",
                            "case_id": "round-student",
                            "entry_year": "2027 Fall",
                            "degree_level": "PhD",
                            "selection_round": {"current_round": 3, "round_label": "第 3 轮"},
                            "exclusion_policy": {
                                "avoid_previous_mentors": True,
                                "mentor_rounds_to_avoid": [1, 2],
                            },
                            "target_count": 1,
                            "raw_text": "Round Student requirement",
                            "stage_output": str(stage_path),
                        }
                    ],
                },
            )

            result = cli.run_daily_batch(
                batch_json,
                cases_root,
                concurrency=1,
                auto_final_timeout=120,
                preflight=False,
            )

            item = result["cases"][0]
            requirement = cli.read_json(Path(item["case_dir"]) / "batch_requirement.json")

        self.assertEqual(item["status"], "needs_attention")
        self.assertEqual(item["attention"]["code"], "excluded_previous_round_mentor_reused")
        self.assertEqual(requirement["exclusion_policy"]["excluded_mentor_names"], ["Old Mentor"])
        self.assertNotIn("final_workbook", item)


if __name__ == "__main__":
    unittest.main()
