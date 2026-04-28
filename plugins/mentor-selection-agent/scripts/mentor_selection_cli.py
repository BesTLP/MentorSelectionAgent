from __future__ import annotations

import argparse
import hashlib
import html
import http.server
import json
import os
import re
import shutil
import socket
import socketserver
import subprocess
import sys
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import copy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, cast
from xml.etree import ElementTree

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


StageName = Literal[
    "requirement_analysis",
    "candidate_pool",
    "source_evidence",
    "candidate_selection",
    "review",
    "human_review",
    "workbook",
    "knowledge_update",
]
StageStatus = Literal["passed", "waiting_human", "needs_revision", "blocked"]
ContentMode = Literal["verbatim", "normalized_from_source", "reasoned_by_ai"]
Confidence = Literal["high", "medium", "low"]
Severity = Literal["low", "medium", "high", "blocking"]
ReviewStatus = Literal["passed", "failed", "needs_human"]
CandidateReviewDecision = Literal["selected", "rejected", "deferred", "needs_research"]
CandidateFitLevel = Literal["high", "medium", "low", "unknown"]
CandidateSource = Literal["source_workbook", "official_surface", "user_seeded", "mixed"]
HumanReviewStatus = Literal["pending", "approved", "human_rejected"]
WorkflowMode = Literal["fast_workbook", "full_audit"]
HomepageScope = Literal[
    "individual_profile",
    "staff_directory_entry",
    "publication_profile",
    "user_provided_page",
    "user_provided_pdf",
    "faculty_directory_page",
    "unknown",
]
DecisionActor = Literal["human", "ai_autonomous"]
CaseState = Literal[
    "initialized",
    "requirement_analysis",
    "waiting_requirement_confirmation",
    "candidate_pool",
    "candidate_selection",
    "source_evidence",
    "selection_review",
    "candidate_selection_retry",
    "blocked",
    "human_review",
    "workbook_generation",
    "completed",
    "knowledge_update_proposed",
]


DEFAULT_REQUIRED_PLUGINS = [
    {
        "name": "browser-use",
        "provider": "openai-bundled",
        "onMissing": "auto_install_or_block",
    },
    {
        "name": "superpowers",
        "provider": "openai-curated",
        "onMissing": "auto_install_or_block",
    },
]

RECALL_SURFACE_TYPES = {
    "source_workbook",
    "programme_page",
    "department_page",
    "faculty_directory",
    "people_search",
    "keyword_search",
    "keyword_search_en",
    "keyword_search_zh",
    "supervisor_list",
    "publication_search",
    "user_seeded",
    "other",
}
MATRIX_SURFACE_STATUSES = {"completed", "no_match", "needs_research", "blocked"}


CANONICAL_COLUMNS = [
    "学校名称（中英文）",
    "2026QS综合排名",
    "申请截止日期",
    "专业名称（中英文）",
    "专业链接",
    "申请要求及材料",
    "RP字数要求",
    "导师研究方向（论文）",
    "推荐理由",
    "导师邮箱",
    "导师官网链接",
    "学费",
    "奖学金项目",
]

SHARED_WORKBOOK_COLUMNS = {
    "学校名称（中英文）",
    "2026QS综合排名",
    "申请截止日期",
    "专业名称（中英文）",
    "专业链接",
    "申请要求及材料",
    "RP字数要求",
    "学费",
    "奖学金项目",
}

VERBATIM_WORKBOOK_COLUMNS = {
    "申请截止日期",
    "RP字数要求",
}


TRANSITIONS: dict[str, set[str]] = {
    "initialized": {"requirement_analysis"},
    "requirement_analysis": {"waiting_requirement_confirmation", "candidate_pool", "blocked"},
    "waiting_requirement_confirmation": {"candidate_pool", "candidate_selection"},
    "candidate_pool": {"candidate_selection", "blocked"},
    "candidate_selection": {"source_evidence", "blocked"},
    "source_evidence": {"selection_review", "blocked"},
    "selection_review": {"candidate_selection_retry", "human_review", "blocked"},
    "candidate_selection_retry": {"candidate_selection", "blocked"},
    "human_review": {"workbook_generation", "candidate_selection_retry", "blocked"},
    "workbook_generation": {"completed", "blocked"},
    "completed": {"knowledge_update_proposed"},
    "blocked": {"requirement_analysis", "candidate_selection", "knowledge_update_proposed"},
    "knowledge_update_proposed": {"completed"},
}

FIELD_MODE_RULES: tuple[tuple[tuple[str, ...], ContentMode], ...] = (
    (
        (
            "rp_requirement",
            "pr_requirement",
            "sop_requirement",
            "ps_requirement",
            "proposal_requirement",
            "application_material",
            "degree_requirement",
            "deadline_description",
            "scholarship_eligibility",
        ),
        "verbatim",
    ),
    (
        (
            "ielts",
            "toefl",
            "language_score",
            "tuition",
            "qs_rank",
            "scholarship_name",
            "scholarship_deadline",
        ),
        "normalized_from_source",
    ),
    (
        (
            "recommendation",
            "match_risk",
            "review_conclusion",
            "requirement_conflict",
            "drift_risk",
        ),
        "reasoned_by_ai",
    ),
)


def expected_content_mode(field: str) -> ContentMode | None:
    normalized = field.strip().lower().replace("-", "_").replace(" ", "_")
    for prefixes, mode in FIELD_MODE_RULES:
        if any(normalized.startswith(prefix) for prefix in prefixes):
            return mode
    return None


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    field: str = Field(min_length=1)
    content_mode: ContentMode
    cell_value: str
    source_url: str
    source_excerpt: str
    checked_at: str
    confidence: Confidence

    @model_validator(mode="after")
    def enforce_field_mode(self) -> "EvidenceItem":
        expected = expected_content_mode(self.field)
        if expected and self.content_mode != expected:
            raise ValueError(
                f"field '{self.field}' must use content_mode '{expected}', got '{self.content_mode}'"
            )
        return self


class RiskItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    message: str = Field(min_length=1)
    severity: Severity


class ReviewItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    gate: str = Field(min_length=1)
    status: ReviewStatus
    message: str = Field(min_length=1)


class CandidateReviewRow(BaseModel):
    model_config = ConfigDict(extra="allow")

    candidate_id: str = Field(min_length=1)
    mentor_name: str = Field(min_length=1)
    mentor_homepage_url: str = Field(min_length=1)
    school: str = Field(min_length=1)
    school_name_zh: str | None = None
    school_name_en: str | None = None
    region: str | None = None
    region_name_zh: str | None = None
    region_name_en: str | None = None
    candidate_source: CandidateSource = "official_surface"
    seeded_by_user: bool = False
    provided_count: int = Field(default=0, ge=0)
    provided_urls: list[str] = Field(default_factory=list)
    review_decision: CandidateReviewDecision
    human_review_checked: bool | None = None
    human_review_status: HumanReviewStatus | None = None
    human_rejection_reason: str | None = None
    fit_level: CandidateFitLevel = "unknown"
    non_selection_reason: str | None = None
    evidence_fields: list[str] = Field(default_factory=list)
    matched_user_terms: list[str] = Field(default_factory=list)
    selection_reason: str | None = None
    selection_evidence_fields: list[str] = Field(default_factory=list)
    phd_supervision_verified: bool | None = None
    phd_supervision_evidence_fields: list[str] = Field(default_factory=list)
    homepage_scope: HomepageScope = "unknown"
    homepage_verified: bool = False

    @model_validator(mode="after")
    def enforce_seeded_review_contract(self) -> "CandidateReviewRow":
        if not self.mentor_homepage_url.startswith(("http://", "https://")):
            raise ValueError("candidate_review_rows must include an http/https mentor_homepage_url")
        if is_route_level_candidate_name(self.mentor_name):
            raise ValueError(
                "candidate_review_rows must be mentor-level records; "
                "move programme/route placeholders to recall_coverage.route_review_rows"
            )
        if self.seeded_by_user:
            if self.provided_count < 1:
                raise ValueError("seeded candidate_review_rows must record provided_count")
            if not self.provided_urls:
                raise ValueError("seeded candidate_review_rows must record provided_urls")
        if self.review_decision == "selected":
            if not (self.selection_reason or "").strip():
                raise ValueError("selected candidate_review_rows must include selection_reason")
            if not self.matched_user_terms:
                raise ValueError("selected candidate_review_rows must include matched_user_terms")
            if not self.selection_evidence_fields:
                raise ValueError("selected candidate_review_rows must include selection_evidence_fields")
            if self.homepage_scope in {"faculty_directory_page", "unknown"}:
                raise ValueError(
                    f"selected candidate_review_rows cannot use homepage_scope={self.homepage_scope}"
                )
            if self.homepage_verified is not True:
                raise ValueError("selected candidate_review_rows must set homepage_verified=true")
        else:
            if not (self.non_selection_reason or "").strip():
                raise ValueError("non-selected candidate_review_rows must include non_selection_reason")
            if not self.evidence_fields:
                raise ValueError("non-selected candidate_review_rows must include evidence_fields")
        return self


class StageOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(min_length=1)
    stage: StageName
    status: StageStatus
    inputs: dict[str, Any]
    outputs: dict[str, Any]
    evidence: list[EvidenceItem]
    risks: list[RiskItem]
    review_items: list[ReviewItem]
    next_action: dict[str, Any]

    @model_validator(mode="after")
    def enforce_candidate_review_contract(self) -> "StageOutput":
        if (
            self.stage == "candidate_pool"
            or "candidate_review_rows" in self.outputs
            or "user_seeded_mentors" in self.outputs
        ):
            outputs = dict(self.outputs)
            outputs["candidate_review_rows"] = normalize_candidate_review_rows(outputs, self.evidence)
            if self.stage == "candidate_pool":
                if self.status in {"blocked", "needs_revision"}:
                    validate_candidate_pool_blocked_recall(outputs)
                validate_candidate_pool_recall_plan(outputs, self.status)
                validate_candidate_pool_source_workbook_audit(outputs, self.evidence)
                validate_candidate_pool_no_historical_direct_source(
                    self.inputs,
                    outputs,
                    self.evidence,
                    self.status,
                )
                validate_candidate_pool_phd_supervision(outputs, self.evidence, self.status)
                validate_candidate_pool_matched_terms(outputs)
                validate_candidate_pool_school_full_recall(outputs, self.status)
                validate_candidate_pool_no_open_research(outputs, self.status)
            self.outputs = outputs
        return self


class CaseManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(min_length=1)
    current_state: CaseState
    retry_count: int = Field(ge=0, le=2)
    artifacts: dict[str, Any]
    history: list[dict[str, Any]]


EvidenceItem.model_rebuild(_types_namespace=globals())
RiskItem.model_rebuild(_types_namespace=globals())
ReviewItem.model_rebuild(_types_namespace=globals())
CandidateReviewRow.model_rebuild(_types_namespace=globals())
StageOutput.model_rebuild(_types_namespace=globals())
CaseManifest.model_rebuild(_types_namespace=globals())


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8-sig")


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def default_plugin_json_path() -> Path:
    return Path(__file__).resolve().parents[1] / ".codex-plugin" / "plugin.json"


def default_codex_home() -> Path:
    configured = os.environ.get("CODEX_HOME")
    if configured:
        return Path(configured)
    return Path.home() / ".codex"


def required_plugin_entries(plugin_json: Path | None = None) -> list[dict[str, Any]]:
    path = plugin_json or default_plugin_json_path()
    if not path.exists():
        return [dict(item) for item in DEFAULT_REQUIRED_PLUGINS]
    data = read_json(path)
    required = data.get("x-codex", {}).get("requiredPlugins")
    if not isinstance(required, list) or not required:
        return [dict(item) for item in DEFAULT_REQUIRED_PLUGINS]
    return [dict(item) for item in required if isinstance(item, dict) and item.get("name")]


def discover_installed_plugins(codex_home: Path | None = None) -> dict[str, list[Path]]:
    home = codex_home or default_codex_home()
    roots = [home / "plugins"]
    found: dict[str, list[Path]] = {}
    for root in roots:
        if not root.exists():
            continue
        for manifest in root.rglob("plugin.json"):
            if manifest.parent.name != ".codex-plugin":
                continue
            try:
                data = read_json(manifest)
            except (OSError, json.JSONDecodeError):
                continue
            name = data.get("name")
            if isinstance(name, str) and name.strip():
                found.setdefault(name.strip(), []).append(manifest)
    return found


def check_required_plugins(
    plugin_json: Path | None = None,
    codex_home: Path | None = None,
) -> dict[str, Any]:
    required = required_plugin_entries(plugin_json)
    installed_plugins = discover_installed_plugins(codex_home)
    required_names = [str(item["name"]) for item in required]
    installed = [name for name in required_names if name in installed_plugins]
    missing = [name for name in required_names if name not in installed_plugins]
    return {
        "ok": not missing,
        "required": required_names,
        "installed": installed,
        "missing": missing,
        "plugin_paths": {
            name: [str(path) for path in installed_plugins.get(name, [])]
            for name in required_names
            if name in installed_plugins
        },
        "codex_home": str(codex_home or default_codex_home()),
    }


def install_required_plugins(missing: list[str]) -> None:
    if not missing:
        return
    codex = shutil.which("codex")
    if not codex:
        raise RuntimeError(
            "Missing required Codex plugins and no codex executable was found: "
            + ", ".join(missing)
        )
    commands = []
    for name in missing:
        commands.extend(
            [
                [codex, "plugins", "install", name],
                [codex, "plugin", "install", name],
            ]
        )
    errors: list[str] = []
    for command in commands:
        try:
            completed = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=120,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            errors.append(f"{' '.join(command)} -> {exc}")
            continue
        if completed.returncode == 0:
            continue
        stderr = (completed.stderr or completed.stdout or "").strip()
        errors.append(f"{' '.join(command)} -> {stderr or completed.returncode}")
    still_missing = check_required_plugins()["missing"]
    if still_missing:
        raise RuntimeError(
            "Could not auto-install required Codex plugins: "
            + ", ".join(still_missing)
            + ". Install Browser Use and Superpowers from Codex plugins, then rerun. Attempts: "
            + " | ".join(errors)
        )


def normalized_candidate_key(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower()).rstrip("/")


def is_route_level_candidate_name(value: Any) -> bool:
    text = normalized_candidate_key(value)
    route_markers = (
        " candidate route",
        " phd route",
        " ph.d. route",
        " route",
        " programme",
        " programmes",
        " program",
        " programs",
        " graduate film routes",
        " graduate routes",
    )
    return any(marker in f" {text} " for marker in route_markers)


def unique_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value).strip()
        key = normalized_candidate_key(text)
        if text and key not in seen:
            seen.add(key)
            result.append(text)
    return result


def has_cjk(value: str) -> bool:
    return any("\u4e00" <= char <= "\u9fff" for char in value)


def split_bilingual_label(value: Any) -> tuple[str | None, str | None]:
    text = str(value or "").strip()
    if not text:
        return None, None
    parts = [
        part.strip(" \t\r\n()/（）")
        for part in re.split(r"[\n/|]+|(?:\s+-\s+)", text)
        if part.strip(" \t\r\n()/（）")
    ]
    zh = next((part for part in parts if has_cjk(part)), None)
    en = next((part for part in parts if not has_cjk(part) and re.search(r"[A-Za-z]", part)), None)
    return zh, en


def bilingual_label(zh: Any, en: Any, fallback: Any = "") -> str:
    zh_text = str(zh or "").strip()
    en_text = str(en or "").strip()
    fallback_text = str(fallback or "").strip()
    if zh_text and en_text and normalized_candidate_key(zh_text) != normalized_candidate_key(en_text):
        return f"{zh_text} / {en_text}"
    return zh_text or en_text or fallback_text


def seed_group_key(seed: dict[str, Any]) -> str:
    url = seed.get("url") or seed.get("source_url") or seed.get("mentor_url")
    if url:
        return normalized_candidate_key(url)
    return normalized_candidate_key(seed.get("mentor_name") or seed.get("name"))


def row_candidate_keys(row: dict[str, Any]) -> set[str]:
    keys: set[str] = set()
    for url in row.get("provided_urls") or []:
        keys.add(normalized_candidate_key(url))
    for key_name in ("source_url", "mentor_url", "mentor_homepage_url", "url", "mentor_name", "name"):
        value = row.get(key_name)
        if value:
            keys.add(normalized_candidate_key(value))
    return {key for key in keys if key}


def grouped_seeded_mentors(outputs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for seed in outputs.get("user_seeded_mentors") or []:
        if not isinstance(seed, dict):
            continue
        key = seed_group_key(seed)
        if not key:
            continue
        group = groups.setdefault(
            key,
            {
                "mentor_name": seed.get("mentor_name") or seed.get("name") or key,
                "urls": [],
                "raw_count": 0,
            },
        )
        group["raw_count"] += 1
        url = seed.get("url") or seed.get("source_url") or seed.get("mentor_url")
        if url:
            group["urls"].append(str(url))
    return groups


def normalize_candidate_review_rows(outputs: dict[str, Any], evidence: list[EvidenceItem]) -> list[dict[str, Any]]:
    rows = outputs.get("candidate_review_rows")
    if not isinstance(rows, list):
        raise ValueError("candidate_review_rows is required for candidate_pool or human_review candidate review")

    seed_groups = grouped_seeded_mentors(outputs)
    matched_seed_keys: set[str] = set()
    evidence_fields = {item.field for item in evidence}
    normalized_rows: list[dict[str, Any]] = []

    for raw_row in rows:
        if not isinstance(raw_row, dict):
            raise ValueError("candidate_review_rows entries must be objects")
        row = dict(raw_row)
        keys = row_candidate_keys(row)
        matched_key = next((key for key in seed_groups if key in keys), None)
        if row.get("seeded_by_user") and matched_key:
            group = seed_groups[matched_key]
            matched_seed_keys.add(matched_key)
            row["provided_count"] = group["raw_count"]
            row["provided_urls"] = unique_preserve_order(group["urls"] or list(row.get("provided_urls") or []))
        elif row.get("seeded_by_user"):
            row["provided_urls"] = unique_preserve_order(list(row.get("provided_urls") or []))
            row["provided_count"] = int(row.get("provided_count") or len(row["provided_urls"]))

        school_zh, school_en = split_bilingual_label(row.get("school"))
        row["school_name_zh"] = str(row.get("school_name_zh") or row.get("school_name_cn") or school_zh or "").strip() or None
        row["school_name_en"] = str(row.get("school_name_en") or row.get("school_name_english") or school_en or row.get("school") or "").strip() or None
        region_zh, region_en = split_bilingual_label(row.get("region"))
        row["region_name_zh"] = str(row.get("region_name_zh") or row.get("region_name_cn") or region_zh or "").strip() or None
        row["region_name_en"] = str(row.get("region_name_en") or row.get("region_name_english") or region_en or row.get("region") or "").strip() or None

        parsed = CandidateReviewRow.model_validate(row)
        referenced_fields = list(parsed.evidence_fields) + list(parsed.selection_evidence_fields)
        missing_evidence = [
            field for field in referenced_fields if field not in evidence_fields
        ]
        if missing_evidence:
            raise ValueError(
                f"candidate_review_rows for {parsed.mentor_name} reference missing evidence_fields: "
                + ", ".join(missing_evidence)
            )
        normalized_rows.append(parsed.model_dump(mode="json", exclude_none=True))

    missing_seed_groups = [
        group["mentor_name"]
        for key, group in seed_groups.items()
        if key not in matched_seed_keys
    ]
    if missing_seed_groups:
        raise ValueError(
            "all user_seeded_mentors must appear in candidate_review_rows: "
            + ", ".join(str(name) for name in missing_seed_groups)
        )

    return normalized_rows


def validate_candidate_pool_blocked_recall(outputs: dict[str, Any]) -> None:
    recall_coverage = outputs.get("recall_coverage")
    if not isinstance(recall_coverage, dict):
        raise ValueError("blocked candidate_pool must include outputs.recall_coverage")
    checked_surfaces = recall_coverage.get("checked_surfaces")
    if not isinstance(checked_surfaces, list) or not checked_surfaces:
        raise ValueError("blocked candidate_pool must include outputs.recall_coverage.checked_surfaces")


def validate_candidate_pool_recall_plan(outputs: dict[str, Any], status: StageStatus) -> None:
    recall_plan = outputs.get("recall_plan")
    if not isinstance(recall_plan, dict):
        raise ValueError("candidate_pool must include outputs.recall_plan")
    recall_plan_workflow_mode(recall_plan)
    required_surfaces = recall_plan.get("required_surfaces")
    if not isinstance(required_surfaces, list) or not required_surfaces:
        raise ValueError("candidate_pool recall_plan.required_surfaces must be a non-empty list")
    if recall_plan.get("source_workbook_first") is not True:
        raise ValueError("candidate_pool recall_plan.source_workbook_first must be true")
    if recall_plan.get("source_workbook_policy") != "required_first_recall_reference":
        raise ValueError(
            "candidate_pool recall_plan.source_workbook_policy must be required_first_recall_reference"
        )
    if "mentor_level_surfaces_completed" not in recall_plan:
        raise ValueError("candidate_pool recall_plan.mentor_level_surfaces_completed is required")
    if not isinstance(recall_plan.get("mentor_level_surfaces_completed"), bool):
        raise ValueError("candidate_pool recall_plan.mentor_level_surfaces_completed must be a boolean")
    if recall_plan.get("required_surfaces_completed") is not True:
        if status in {"passed", "waiting_human"}:
            raise ValueError("candidate_pool recall_plan.required_surfaces_completed must be true")
        recall_coverage = outputs.get("recall_coverage")
        checked_surfaces = recall_coverage.get("checked_surfaces") if isinstance(recall_coverage, dict) else None
        if not isinstance(checked_surfaces, list) or not checked_surfaces:
            raise ValueError(
                "incomplete candidate_pool recall_plan requires outputs.recall_coverage.checked_surfaces"
            )
    if recall_plan.get("mentor_level_surfaces_completed") is not True:
        if status in {"passed", "waiting_human"}:
            raise ValueError("candidate_pool recall_plan.mentor_level_surfaces_completed must be true")
        recall_coverage = outputs.get("recall_coverage")
        checked_surfaces = recall_coverage.get("checked_surfaces") if isinstance(recall_coverage, dict) else None
        if not isinstance(checked_surfaces, list) or not checked_surfaces:
            raise ValueError(
                "incomplete mentor-level recall requires outputs.recall_coverage.checked_surfaces"
            )


def audit_row_names(row: dict[str, Any], key: str) -> list[str]:
    values = row.get(key)
    if not isinstance(values, list):
        raise ValueError(f"search_audit_rows.{key} must be a list")
    return [str(value).strip() for value in values if str(value or "").strip()]


def validate_audit_row_fields(row: dict[str, Any], evidence_fields: set[str], index: int) -> None:
    required = [
        "surface_id",
        "surface_type",
        "url_or_query",
        "terms_used",
        "status",
        "candidate_names_found",
        "candidate_ids_created",
        "hard_rejected_names",
        "checked_at",
        "evidence_fields",
    ]
    missing = [field for field in required if field not in row]
    if missing:
        raise ValueError(f"search_audit_rows[{index}] missing required fields: {', '.join(missing)}")
    if not isinstance(row.get("terms_used"), list) or not row.get("terms_used"):
        raise ValueError(f"search_audit_rows[{index}].terms_used must be a non-empty list")
    surface_type = str(row.get("surface_type") or "").strip()
    if surface_type not in RECALL_SURFACE_TYPES and surface_type != "official_surface":
        raise ValueError(f"search_audit_rows[{index}].surface_type is not supported: {surface_type}")
    if row.get("surface_type") == "source_workbook" and not (
        row.get("source_workbook_path") or row.get("url_or_query")
    ):
        raise ValueError("source_workbook search_audit_rows must record source_workbook_path or url_or_query")
    if not audit_row_names(row, "candidate_names_found") and not str(row.get("no_match_reason") or "").strip():
        raise ValueError("source_workbook/search_audit_rows with no hits must include no_match_reason")
    evidence_refs = audit_row_names(row, "evidence_fields")
    missing_evidence = [field for field in evidence_refs if field not in evidence_fields]
    if missing_evidence:
        raise ValueError(
            f"search_audit_rows[{index}] reference missing evidence_fields: "
            + ", ".join(missing_evidence)
        )


def validate_candidate_pool_source_workbook_audit(outputs: dict[str, Any], evidence: list[EvidenceItem]) -> None:
    recall_coverage = outputs.get("recall_coverage")
    if not isinstance(recall_coverage, dict):
        raise ValueError("candidate_pool must include outputs.recall_coverage")
    rows = recall_coverage.get("search_audit_rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("candidate_pool recall_coverage.search_audit_rows must be a non-empty list")

    evidence_fields = {item.field for item in evidence}
    source_indexes = [
        index for index, row in enumerate(rows)
        if isinstance(row, dict) and row.get("surface_type") == "source_workbook"
    ]
    if not source_indexes:
        raise ValueError("candidate_pool search_audit_rows must include a source_workbook audit row")
    if source_indexes[0] != 0:
        raise ValueError("source_workbook audit rows must appear before official surfaces")
    first_non_source = next(
        (index for index, row in enumerate(rows) if not isinstance(row, dict) or row.get("surface_type") != "source_workbook"),
        None,
    )
    if first_non_source is not None:
        later_source = any(
            isinstance(row, dict) and row.get("surface_type") == "source_workbook"
            for row in rows[first_non_source + 1:]
        )
        if later_source:
            raise ValueError("source_workbook audit rows must be grouped before official surfaces")

    candidate_names = {
        normalized_candidate_key(row.get("mentor_name"))
        for row in outputs.get("candidate_review_rows") or []
        if isinstance(row, dict)
    }
    candidate_ids = {
        str(row.get("candidate_id") or "").strip()
        for row in outputs.get("candidate_review_rows") or []
        if isinstance(row, dict) and str(row.get("candidate_id") or "").strip()
    }
    hard_rejected = set()
    global_hard_rejected = recall_coverage.get("hard_rejected_names") or []
    if isinstance(global_hard_rejected, list):
        hard_rejected.update(normalized_candidate_key(name) for name in global_hard_rejected)

    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError("search_audit_rows entries must be objects")
        validate_audit_row_fields(row, evidence_fields, index)
        row_hard_rejected = {
            normalized_candidate_key(name)
            for name in audit_row_names(row, "hard_rejected_names")
        }
        hard_rejected.update(row_hard_rejected)
        unprocessed = [
            name
            for name in audit_row_names(row, "candidate_names_found")
            if normalized_candidate_key(name) not in candidate_names
            and normalized_candidate_key(name) not in hard_rejected
        ]
        if unprocessed:
            raise ValueError(
                "search_audit_rows found unprocessed candidates: " + ", ".join(unprocessed)
            )
        unknown_created_ids = [
            candidate_id
            for candidate_id in audit_row_names(row, "candidate_ids_created")
            if candidate_id not in candidate_ids
        ]
        if unknown_created_ids:
            raise ValueError(
                "search_audit_rows candidate_ids_created reference unknown candidate ids: "
                + ", ".join(unknown_created_ids)
            )


def is_historical_results_reference(value: Any) -> bool:
    text = str(value or "").replace("\\", "/").lower()
    return "knowledge/historical-results" in text or "/historical-results/" in text


def is_source_workbook_reference(value: Any) -> bool:
    text = str(value or "").replace("\\", "/").lower()
    return "knowledge/source-workbooks" in text or "/source-workbooks/" in text


def has_historical_results_reference(value: Any) -> bool:
    if isinstance(value, dict):
        return any(
            "historical_result_used_as_recall" in str(key).lower()
            or has_historical_results_reference(child)
            for key, child in value.items()
        )
    if isinstance(value, list):
        return any(has_historical_results_reference(child) for child in value)
    return is_historical_results_reference(value)


def validate_candidate_pool_no_historical_direct_source(
    inputs: dict[str, Any],
    outputs: dict[str, Any],
    evidence: list[EvidenceItem],
    status: StageStatus,
) -> None:
    if status in {"passed", "waiting_human"} and has_historical_results_reference(inputs):
        raise ValueError(
            "passed candidate_pool cannot use historical-results as a direct recall source; "
            "historical tables are QA/audit only after official zero-recall"
        )

    evidence_by_field = {item.field: item for item in evidence}
    for row in outputs.get("candidate_review_rows") or []:
        if not isinstance(row, dict) or row.get("review_decision") != "selected":
            continue
        for field in row.get("selection_evidence_fields") or []:
            item = evidence_by_field.get(str(field))
            if not item:
                continue
            source_url = str(item.source_url or "")
            if (
                is_historical_results_reference(source_url)
                or is_source_workbook_reference(source_url)
                or not source_url.startswith(("http://", "https://"))
            ):
                raise ValueError(
                    "selected candidate_review_rows must use official current-source evidence, "
                    "not historical-results or local file evidence"
                )


def recall_plan_value_text(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(recall_plan_value_text(child) for child in value.values())
    if isinstance(value, list):
        return " ".join(recall_plan_value_text(child) for child in value)
    return str(value or "")


def recall_plan_requires_phd_supervision(recall_plan: dict[str, Any]) -> bool:
    if recall_plan.get("phd_supervision_required") is True:
        return True
    target_text = normalized_candidate_key(
        " ".join(
            recall_plan_value_text(recall_plan.get(key))
            for key in ("target_degree_type", "target_degree", "degree_type", "target_degree_types")
        )
    ).replace(".", "")
    return any(
        token in target_text
        for token in (
            "phd",
            "ph d",
            "doctor of philosophy",
            "doctoral",
            "research doctorate",
        )
    )


def evidence_mentions_phd_supervision(item: EvidenceItem) -> bool:
    text = normalized_candidate_key(f"{item.cell_value} {item.source_excerpt}").replace(".", "")
    return any(
        token in text
        for token in (
            "phd",
            "ph d",
            "doctor of philosophy",
            "doctoral",
            "research postgraduate",
            "rpg",
            "supervisor",
            "supervise",
            "supervision",
        )
    )


def validate_candidate_pool_phd_supervision(
    outputs: dict[str, Any],
    evidence: list[EvidenceItem],
    status: StageStatus,
) -> None:
    if status not in {"passed", "waiting_human"}:
        return
    recall_plan = outputs.get("recall_plan")
    if not isinstance(recall_plan, dict) or not recall_plan_requires_phd_supervision(recall_plan):
        return

    evidence_by_field = {item.field: item for item in evidence}
    invalid_rows: list[str] = []
    for row in outputs.get("candidate_review_rows") or []:
        if not isinstance(row, dict) or row.get("review_decision") != "selected":
            continue
        label = str(row.get("mentor_name") or row.get("candidate_id") or "unknown").strip()
        fields = [
            str(field).strip()
            for field in row.get("phd_supervision_evidence_fields") or []
            if str(field or "").strip()
        ]
        if row.get("phd_supervision_verified") is not True or not fields:
            invalid_rows.append(label)
            continue

        bad_fields: list[str] = []
        for field in fields:
            item = evidence_by_field.get(field)
            source_url = str(item.source_url or "") if item else ""
            if (
                item is None
                or not source_url.startswith(("http://", "https://"))
                or is_historical_results_reference(source_url)
                or is_source_workbook_reference(source_url)
                or not evidence_mentions_phd_supervision(item)
            ):
                bad_fields.append(field)
        if bad_fields:
            invalid_rows.append(f"{label} ({', '.join(bad_fields)})")

    if invalid_rows:
        raise ValueError(
            "selected PhD target candidate_review_rows must include PhD supervision official evidence: "
            + ", ".join(invalid_rows)
        )


def add_allowed_term(allowed: set[str], value: Any) -> None:
    if isinstance(value, str):
        token = normalized_candidate_key(value)
        if token:
            allowed.add(token)
    elif isinstance(value, dict):
        for key, child in value.items():
            add_allowed_term(allowed, key)
            add_allowed_term(allowed, child)
    elif isinstance(value, list):
        for child in value:
            add_allowed_term(allowed, child)


def recall_plan_allowed_terms(recall_plan: dict[str, Any]) -> set[str]:
    allowed: set[str] = set()
    add_allowed_term(allowed, recall_plan.get("confirmed_user_terms"))
    add_allowed_term(allowed, recall_plan.get("allowed_term_variants"))
    return allowed


def validate_candidate_pool_matched_terms(outputs: dict[str, Any]) -> None:
    recall_plan = outputs.get("recall_plan")
    if not isinstance(recall_plan, dict):
        return
    allowed_terms = recall_plan_allowed_terms(recall_plan)
    if not allowed_terms:
        raise ValueError("candidate_pool recall_plan.allowed_term_variants must define strict user-scope terms")

    for row in outputs.get("candidate_review_rows") or []:
        if not isinstance(row, dict) or row.get("review_decision") != "selected":
            continue
        for term in row.get("matched_user_terms") or []:
            if normalized_candidate_key(term) not in allowed_terms:
                raise ValueError(
                    "selected candidate_review_rows matched_user_terms must come from recall_plan allowed_term_variants"
                )


def target_school_name(value: Any) -> str | None:
    if isinstance(value, str):
        text = value.strip()
        return text or None
    if isinstance(value, dict):
        for key in ("school", "school_name", "name", "official_name"):
            text = str(value.get(key) or "").strip()
            if text:
                return text
    return None


def recall_plan_target_schools(recall_plan: dict[str, Any]) -> list[str]:
    values = recall_plan.get("target_schools") or []
    if not isinstance(values, list):
        raise ValueError("candidate_pool recall_plan.target_schools must be a list")
    schools = [school for value in values if (school := target_school_name(value))]
    return unique_preserve_order(schools)


def recall_plan_workflow_mode(recall_plan: dict[str, Any]) -> WorkflowMode:
    mode = str(recall_plan.get("workflow_mode") or "fast_workbook").strip() or "fast_workbook"
    if mode not in {"fast_workbook", "full_audit"}:
        raise ValueError("candidate_pool recall_plan.workflow_mode must be fast_workbook or full_audit")
    return cast(WorkflowMode, mode)


def recall_plan_requires_full_school_recall(
    outputs: dict[str, Any],
    recall_plan: dict[str, Any],
    status: StageStatus,
) -> bool:
    if recall_plan_workflow_mode(recall_plan) == "full_audit":
        return True
    if recall_plan.get("require_full_school_recall") is True:
        return True
    if any(key in recall_plan for key in ("school_recall_policy", "quota_stop_policy", "required_surface_types")):
        return True
    if status in {"blocked", "needs_revision"} and (
        outputs.get("human_review_quota_shortfalls")
        or outputs.get("candidate_shortfall") is True
        or recall_plan.get("candidate_shortfall") is True
    ):
        return True
    return False


def recall_plan_required_surface_types(recall_plan: dict[str, Any]) -> list[str]:
    values = recall_plan.get("required_surface_types")
    if values is None:
        raise ValueError("candidate_pool recall_plan.required_surface_types is required for target_schools")
    if not isinstance(values, list) or not values:
        raise ValueError("candidate_pool recall_plan.required_surface_types must be a non-empty list")
    surface_types = unique_preserve_order(str(value).strip() for value in values if str(value or "").strip())
    if not surface_types:
        raise ValueError("candidate_pool recall_plan.required_surface_types must be a non-empty list")
    unsupported = [
        surface_type
        for surface_type in surface_types
        if surface_type not in RECALL_SURFACE_TYPES or surface_type == "official_surface"
    ]
    if unsupported:
        raise ValueError(
            "candidate_pool recall_plan.required_surface_types cannot use generic official_surface "
            "or unsupported surfaces: "
            + ", ".join(unsupported)
        )
    if "source_workbook" not in surface_types:
        raise ValueError("candidate_pool recall_plan.required_surface_types must include source_workbook")
    return surface_types


def candidate_row_school_keys(row: dict[str, Any]) -> set[str]:
    keys: set[str] = set()
    for field in ("school", "school_name_en", "school_name_zh"):
        value = str(row.get(field) or "").strip()
        if value:
            keys.add(normalized_candidate_key(value))
    return {key for key in keys if key}


def recall_row_candidate_ids(row: dict[str, Any], key: str) -> set[str]:
    values = row.get(key)
    if values is None:
        return set()
    if not isinstance(values, list):
        raise ValueError(f"school_recall_rows.{key} must be a list")
    return {str(value).strip() for value in values if str(value or "").strip()}


def audit_rows_by_surface_id(rows: list[Any]) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        surface_id = str(row.get("surface_id") or "").strip()
        if surface_id:
            indexed[surface_id] = row
    return indexed


def school_surface_statuses(row: dict[str, Any]) -> list[dict[str, Any]]:
    statuses = row.get("surface_statuses")
    if not isinstance(statuses, list) or not statuses:
        raise ValueError("school_recall_rows.surface_statuses must be a non-empty list")
    parsed: list[dict[str, Any]] = []
    for item in statuses:
        if not isinstance(item, dict):
            raise ValueError("school_recall_rows.surface_statuses entries must be objects")
        parsed.append(item)
    return parsed


def validate_school_surface_matrix(
    school: str,
    school_row: dict[str, Any],
    required_surface_types: list[str],
    audit_by_id: dict[str, dict[str, Any]],
    known_candidate_ids: set[str],
    status: StageStatus,
) -> set[str]:
    statuses = school_surface_statuses(school_row)
    by_surface: dict[str, dict[str, Any]] = {}
    for item in statuses:
        surface_type = str(item.get("surface_type") or "").strip()
        if surface_type == "official_surface":
            raise ValueError(f"{school}: generic official_surface cannot satisfy recall surface matrix")
        if surface_type not in RECALL_SURFACE_TYPES:
            raise ValueError(f"{school}: unsupported surface_statuses surface_type {surface_type}")
        if surface_type in by_surface:
            raise ValueError(f"{school}: duplicate surface_statuses entry for {surface_type}")
        by_surface[surface_type] = item

    missing = [surface_type for surface_type in required_surface_types if surface_type not in by_surface]
    if missing:
        raise ValueError(
            f"{school}: surface_statuses missing required surfaces " + ", ".join(missing)
        )

    all_surface_candidate_ids: set[str] = set()
    for surface_type in required_surface_types:
        item = by_surface[surface_type]
        surface_status = str(item.get("status") or "").strip()
        if surface_status not in MATRIX_SURFACE_STATUSES:
            raise ValueError(f"{school}: surface_statuses[{surface_type}].status is invalid")
        if status in {"passed", "waiting_human"} and surface_status in {"needs_research", "blocked"}:
            raise ValueError(f"{school}: surface_statuses[{surface_type}] is not completed")
        audit_ids = item.get("search_audit_row_ids")
        if not isinstance(audit_ids, list) or not audit_ids:
            raise ValueError(f"{school}: surface_statuses[{surface_type}].search_audit_row_ids is required")
        audit_ids = [str(value).strip() for value in audit_ids if str(value or "").strip()]
        if not audit_ids:
            raise ValueError(f"{school}: surface_statuses[{surface_type}].search_audit_row_ids is required")

        surface_candidate_ids = recall_row_candidate_ids(item, "candidate_ids_created")
        unknown_surface_ids = sorted(surface_candidate_ids - known_candidate_ids)
        if unknown_surface_ids:
            raise ValueError(
                f"{school}: surface_statuses[{surface_type}].candidate_ids_created unknown candidate ids "
                + ", ".join(unknown_surface_ids)
            )

        audit_candidate_ids: set[str] = set()
        for audit_id in audit_ids:
            audit = audit_by_id.get(audit_id)
            if not audit:
                raise ValueError(f"{school}: surface_statuses[{surface_type}] references missing audit row {audit_id}")
            audit_surface_type = str(audit.get("surface_type") or "").strip()
            if audit_surface_type == "official_surface":
                raise ValueError(f"{school}: generic official_surface cannot satisfy recall surface matrix")
            if audit_surface_type != surface_type:
                raise ValueError(
                    f"{school}: surface_statuses[{surface_type}] references audit row {audit_id} "
                    f"with surface_type={audit_surface_type}"
                )
            audit_candidate_ids.update(audit_row_names(audit, "candidate_ids_created"))

        if not surface_candidate_ids and not str(item.get("no_match_reason") or "").strip():
            raise ValueError(f"{school}: surface_statuses[{surface_type}] requires no_match_reason")
        missing_from_audit = sorted(surface_candidate_ids - audit_candidate_ids)
        if missing_from_audit:
            raise ValueError(
                f"{school}: surface_statuses[{surface_type}].candidate_ids_created missing from search_audit_rows "
                + ", ".join(missing_from_audit)
            )
        all_surface_candidate_ids.update(surface_candidate_ids)
    return all_surface_candidate_ids


def validate_candidate_pool_school_full_recall(outputs: dict[str, Any], status: StageStatus) -> None:
    recall_plan = outputs.get("recall_plan")
    if not isinstance(recall_plan, dict):
        return
    target_schools = recall_plan_target_schools(recall_plan)
    if not target_schools:
        return
    if not recall_plan_requires_full_school_recall(outputs, recall_plan, status):
        return

    if recall_plan.get("school_recall_policy") != "full_recall_before_quota_selection":
        raise ValueError(
            "candidate_pool recall_plan.school_recall_policy must be full_recall_before_quota_selection"
        )
    if recall_plan.get("quota_stop_policy") != "never_stop_at_quota_complete_required_surfaces":
        raise ValueError(
            "candidate_pool recall_plan.quota_stop_policy must be never_stop_at_quota_complete_required_surfaces"
        )

    recall_coverage = outputs.get("recall_coverage")
    if not isinstance(recall_coverage, dict):
        raise ValueError("candidate_pool school recall requires outputs.recall_coverage")
    school_rows = recall_coverage.get("school_recall_rows")
    if not isinstance(school_rows, list) or not school_rows:
        raise ValueError("candidate_pool recall_coverage.school_recall_rows is required for target_schools")
    audit_rows = recall_coverage.get("search_audit_rows") or []
    if not isinstance(audit_rows, list):
        raise ValueError("candidate_pool recall_coverage.search_audit_rows must be a list")
    audit_by_id = audit_rows_by_surface_id(audit_rows)

    rows_by_school: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(school_rows):
        if not isinstance(row, dict):
            raise ValueError("school_recall_rows entries must be objects")
        school = target_school_name(row)
        if not school:
            raise ValueError(f"school_recall_rows[{index}] must include school")
        rows_by_school[normalized_candidate_key(school)] = row

    missing = [
        school for school in target_schools
        if normalized_candidate_key(school) not in rows_by_school
    ]
    if missing:
        raise ValueError("candidate_pool school_recall_rows missing target schools: " + ", ".join(missing))

    if status not in {"passed", "waiting_human"}:
        return
    required_surface_types = recall_plan_required_surface_types(recall_plan)

    candidate_ids_by_school: dict[str, set[str]] = {}
    known_candidate_ids = {
        str(row.get("candidate_id") or "").strip()
        for row in outputs.get("candidate_review_rows") or []
        if isinstance(row, dict) and str(row.get("candidate_id") or "").strip()
    }
    for row in outputs.get("candidate_review_rows") or []:
        if not isinstance(row, dict):
            continue
        candidate_id = str(row.get("candidate_id") or "").strip()
        if not candidate_id:
            continue
        for key in candidate_row_school_keys(row):
            candidate_ids_by_school.setdefault(key, set()).add(candidate_id)

    incomplete: list[str] = []
    for school in target_schools:
        row = rows_by_school[normalized_candidate_key(school)]
        if row.get("required_surfaces_completed") is not True:
            incomplete.append(f"{school}: required_surfaces_completed")
        if row.get("mentor_level_surfaces_completed") is not True:
            incomplete.append(f"{school}: mentor_level_surfaces_completed")
        checked = row.get("checked_surfaces")
        if not isinstance(checked, list) or not checked:
            incomplete.append(f"{school}: checked_surfaces")
        created_ids = recall_row_candidate_ids(row, "candidate_ids_created")
        if not created_ids:
            incomplete.append(f"{school}: candidate_ids_created")
        try:
            matrix_candidate_ids = validate_school_surface_matrix(
                school,
                row,
                required_surface_types,
                audit_by_id,
                known_candidate_ids,
                status,
            )
        except ValueError as exc:
            incomplete.append(str(exc))
            matrix_candidate_ids = set()
        missing_candidate_ids = sorted(
            candidate_ids_by_school.get(normalized_candidate_key(school), set()) - created_ids
        )
        if missing_candidate_ids:
            incomplete.append(
                f"{school}: school_recall_rows.candidate_ids_created missing candidate ids "
                + ", ".join(missing_candidate_ids)
            )
        missing_from_matrix = sorted(created_ids - matrix_candidate_ids)
        if missing_from_matrix:
            incomplete.append(
                f"{school}: school_recall_rows.surface_statuses missing candidate ids "
                + ", ".join(missing_from_matrix)
            )
        for key in ("candidate_ids_created", "selected_candidate_ids"):
            unknown_ids = sorted(recall_row_candidate_ids(row, key) - known_candidate_ids)
            if unknown_ids:
                incomplete.append(f"{school}: school_recall_rows.{key} unknown candidate ids " + ", ".join(unknown_ids))
    if incomplete:
        raise ValueError(
            "candidate_pool cannot pass before every target school has full school recall: "
            + ", ".join(incomplete)
        )


def validate_candidate_pool_no_open_research(outputs: dict[str, Any], status: StageStatus) -> None:
    if status not in {"passed", "waiting_human"}:
        return
    open_rows = [
        row.get("mentor_name") or row.get("candidate_id")
        for row in outputs.get("candidate_review_rows") or []
        if isinstance(row, dict) and row.get("review_decision") == "needs_research"
    ]
    if open_rows:
        raise ValueError(
            "passed candidate_pool cannot include needs_research candidates: "
            + ", ".join(str(name) for name in open_rows)
        )


def load_stage(path: Path) -> StageOutput:
    return StageOutput.model_validate(read_json(path))


def load_manifest(path: Path) -> CaseManifest:
    return CaseManifest.model_validate(read_json(path))


def normalize_token(value: Any) -> str:
    text = "" if value is None else str(value)
    text = text.strip().replace("（", "(").replace("）", ")")
    text = "".join(text.split())
    return text.lower()


def normalize_header_cell(value: Any) -> str | None:
    token = normalize_token(value)
    if not token:
        return None
    if "学校名称" in token:
        return "学校名称（中英文）"
    if ("2026" in token or "2025" in token) and ("qs" in token or "usnews" in token or "排名" in token):
        return "2026QS综合排名"
    if "截止日期" in token:
        return "申请截止日期"
    if "专业名称" in token:
        return "专业名称（中英文）"
    if "专业链接" in token:
        return "专业链接"
    if ("申请要求" in token and "材料" in token) or "gre" in token:
        return "申请要求及材料"
    if (
        "rp" in token
        or "statementofpurpose" in token
        or "sop" in token
        or "ps字数要求" in token
        or "personalstatement" in token
        or "dissertationproposal" in token
        or "writingsample" in token
        or "写作样本" in token
    ):
        return "RP字数要求"
    if "导师研究方向" in token or "导师详情" in token:
        return "导师研究方向（论文）"
    if "推荐理由" in token or "选择理由" in token:
        return "推荐理由"
    if "导师邮箱" in token:
        return "导师邮箱"
    if "导师官网" in token:
        return "导师官网链接"
    if "学费" in token:
        return "学费"
    if "奖学金" in token:
        return "奖学金项目"
    return None


def normalize_header_row(values: list[Any]) -> list[str]:
    # Project legacy rows with extra/moved columns onto the final 13-column shape.
    # Missing canonical columns are still returned in the target shape; downstream
    # readers should treat missing source positions as empty values, not as schema drift.
    return list(CANONICAL_COLUMNS)


def is_header_row(values: list[Any]) -> bool:
    first = normalize_token(values[0] if values else "")
    row = " ".join(str(v or "") for v in values)
    return "学校名称" in first and "导师" in row


def scan_headers(root: Path) -> dict[str, Any]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("openpyxl is required for header scanning") from exc

    variants: Counter[tuple[str, ...]] = Counter()
    files: dict[str, list[int]] = {}
    missing_columns: dict[str, list[dict[str, Any]]] = {}
    for path in sorted(root.rglob("*")):
        if path.name.startswith("~$") or path.suffix.lower() not in {".xlsx", ".xlsm"}:
            continue
        wb = None
        try:
            wb = load_workbook(path, read_only=True, data_only=True)
            ws = wb[wb.sheetnames[0]]
            for row_index, row_values in enumerate(
                ws.iter_rows(min_row=1, max_row=80, max_col=26, values_only=True),
                start=1,
            ):
                values = list(row_values)
                if is_header_row(values):
                    mapped = [normalize_header_cell(value) for value in values]
                    present = set(item for item in mapped if item)
                    missing = [column for column in CANONICAL_COLUMNS if column not in present]
                    normalized = tuple(normalize_header_row(values))
                    variants[normalized] += 1
                    files.setdefault(str(path), []).append(row_index)
                    if missing:
                        missing_columns.setdefault(str(path), []).append(
                            {"row": row_index, "missing_columns": missing}
                        )
        finally:
            if wb is not None:
                wb.close()

    return {
        "root": str(root),
        "files_with_headers": len(files),
        "unique_normalized_variants": len(variants),
        "canonical_columns": CANONICAL_COLUMNS,
        "variants": [
            {"count": count, "columns": list(columns)}
            for columns, count in variants.most_common()
        ],
        "files": files,
        "missing_columns": missing_columns,
    }


def default_knowledge_root() -> Path:
    return Path(__file__).resolve().parents[1] / "knowledge"


def default_historical_results_root() -> Path:
    return default_knowledge_root() / "historical-results" / "2026.1"


def default_source_workbooks_root() -> Path:
    return default_knowledge_root() / "source-workbooks" / "\u603b\u8868"


def default_workbook_template_path() -> Path:
    return (
        Path(__file__).resolve().parents[1]
        / "skills"
        / "mentor-selection-workbook-cn"
        / "assets"
        / "latest-template.xlsx"
    )


def default_major_alias_file() -> Path:
    return default_knowledge_root() / "disciplines" / "major-aliases.json"


def default_mentor_management_root() -> Path:
    return default_knowledge_root() / "mentor-management"


def default_student_management_root() -> Path:
    return default_knowledge_root() / "student-management"


def clean_display_text(value: Any, fallback: str = "_unknown") -> str:
    text = "" if value is None else str(value)
    text = re.sub(r"\s+", " ", text).strip()
    return text or fallback


def normalize_major_key(value: Any) -> str:
    text = clean_display_text(value, "")
    text = re.sub(r"[\s_\-－,，;；:：/\\|()（）\[\]【】]+", "", text)
    return text.casefold()


def safe_path_segment(value: Any, fallback: str = "_unknown") -> str:
    text = clean_display_text(value, fallback)
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    if not text:
        text = fallback
    if len(text) > 100:
        digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
        text = f"{text[:100].rstrip(' .')}-{digest}"
    reserved = {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{index}" for index in range(1, 10)),
        *(f"lpt{index}" for index in range(1, 10)),
    }
    if text.casefold() in reserved:
        text = f"{text}_"
    return text[:120].rstrip(" .") or fallback


def load_major_aliases(alias_file: Path | None = None) -> dict[str, Any]:
    path = alias_file or default_major_alias_file()
    if not path.exists():
        return {"source_path": str(path), "canonical_by_token": {}, "entries": []}
    data = read_json(path)
    raw_entries = data.get("aliases", []) if isinstance(data, dict) else []
    if isinstance(raw_entries, dict):
        raw_entries = [
            {"canonical": canonical, "aliases": aliases}
            for canonical, aliases in raw_entries.items()
        ]
    canonical_by_token: dict[str, dict[str, str]] = {}
    entries: list[dict[str, Any]] = []
    for raw_entry in raw_entries:
        if not isinstance(raw_entry, dict):
            continue
        canonical = clean_display_text(raw_entry.get("canonical"), "")
        if not canonical:
            continue
        aliases = raw_entry.get("aliases", [])
        if isinstance(aliases, str):
            aliases = [aliases]
        terms = [canonical, *(aliases if isinstance(aliases, list) else [])]
        clean_aliases: list[str] = []
        for term in terms:
            alias = clean_display_text(term, "")
            token = normalize_major_key(alias)
            if not alias or not token or token in canonical_by_token:
                continue
            canonical_by_token[token] = {"canonical": canonical, "matched_alias": alias}
            if alias != canonical:
                clean_aliases.append(alias)
        entries.append({"canonical": canonical, "aliases": clean_aliases})
    return {"source_path": str(path), "canonical_by_token": canonical_by_token, "entries": entries}


def canonicalize_major(value: Any, aliases: dict[str, Any]) -> dict[str, Any]:
    original_major = clean_display_text(value, "_unknown-major")
    token = normalize_major_key(original_major)
    matched = aliases.get("canonical_by_token", {}).get(token)
    if matched:
        return {
            "original_major": original_major,
            "canonical_major": matched["canonical"],
            "alias_matched": True,
            "matched_alias": matched["matched_alias"],
        }
    return {
        "original_major": original_major,
        "canonical_major": original_major,
        "alias_matched": False,
        "matched_alias": None,
    }


def reset_management_output_root(output_root: Path, expected_generated_by: str) -> None:
    if output_root.exists() and any(output_root.iterdir()):
        manifest_path = output_root / "_manifest.json"
        if not manifest_path.exists():
            raise ValueError(f"refusing to replace non-generated management directory: {output_root}")
        manifest = read_json(manifest_path)
        if manifest.get("generated_by") != expected_generated_by:
            raise ValueError(f"refusing to replace directory with unexpected manifest: {output_root}")
        resolved = output_root.resolve()
        if len(resolved.parts) < 3:
            raise ValueError(f"refusing to replace unsafe output root: {output_root}")
        assert_no_locked_output_files(output_root)
        remove_generated_output_contents(output_root)
    output_root.mkdir(parents=True, exist_ok=True)


def assert_no_locked_output_files(output_root: Path) -> None:
    for path in output_root.rglob("*"):
        if not path.is_file() or path.name.startswith("~$"):
            continue
        try:
            with path.open("r+b"):
                pass
        except PermissionError as exc:
            raise ValueError(f"close open workbook before rebuilding management output: {path}") from exc


def remove_generated_output_contents(output_root: Path) -> None:
    for path in sorted(output_root.rglob("*"), key=lambda item: len(item.parts), reverse=True):
        if path.name.startswith("~$"):
            continue
        if path.is_dir():
            try:
                path.rmdir()
            except OSError:
                continue
        else:
            path.unlink()


def workbook_region_from_filename(path: Path) -> tuple[str, list[str]]:
    stem = clean_display_text(path.stem, "_unknown-region")
    suffix = "\u603b\u8868"
    warnings: list[str] = []
    if stem.endswith(suffix) and len(stem) > len(suffix):
        return stem[: -len(suffix)], warnings
    warnings.append("nonstandard_source_workbook_name")
    return stem, warnings


def row_values(cells: tuple[Any, ...]) -> list[Any]:
    return [cell.value for cell in cells]


def is_blank_values(values: list[Any]) -> bool:
    return all(value is None or str(value).strip() == "" for value in values)


def mentor_present(values: list[Any]) -> bool:
    mentor_column_index = 7
    return (
        len(values) > mentor_column_index
        and values[mentor_column_index] is not None
        and str(values[mentor_column_index]).strip() != ""
    )


def default_header_projection() -> dict[str, list[int]]:
    return {column: [index] for index, column in enumerate(CANONICAL_COLUMNS, 1)}


def source_header_projection(values: list[Any]) -> dict[str, list[int]]:
    projection: dict[str, list[int]] = {}
    for column_index, value in enumerate(values, 1):
        canonical = normalize_header_cell(value)
        if canonical:
            projection.setdefault(canonical, []).append(column_index)
    for column, indexes in default_header_projection().items():
        projection.setdefault(column, indexes)
    return projection


def merge_projected_source_values(
    column: str,
    source_cells: tuple[Any, ...],
    source_indexes: list[int],
    header_values: list[Any],
) -> tuple[Any, Any | None]:
    parts: list[str] = []
    first_source_cell: Any | None = None
    non_empty_count = 0
    for source_index in source_indexes:
        if source_index < 1 or source_index > len(source_cells):
            continue
        source_cell = source_cells[source_index - 1]
        value = source_cell.value
        if value is None or str(value).strip() == "":
            continue
        non_empty_count += 1
        if first_source_cell is None:
            first_source_cell = source_cell
        header_value = header_values[source_index - 1] if source_index <= len(header_values) else None
        header_label = clean_display_text(header_value, "")
        is_exact_header = normalize_token(header_label) == normalize_token(column)
        value_text = str(value)
        if len(source_indexes) > 1 and header_label and not is_exact_header:
            parts.append(f"{header_label}:\n{value_text}")
        else:
            parts.append(value_text)
    if not parts:
        return None, first_source_cell
    if non_empty_count == 1 and first_source_cell is not None:
        return first_source_cell.value, first_source_cell
    return "\n\n".join(parts), first_source_cell


def project_source_cells(
    source_cells: tuple[Any, ...],
    projection: dict[str, list[int]],
    header_values: list[Any],
) -> tuple[list[Any], list[Any | None]]:
    values: list[Any] = []
    source_metadata: list[Any | None] = []
    for column in CANONICAL_COLUMNS:
        value, source_cell = merge_projected_source_values(
            column,
            source_cells,
            projection.get(column, []),
            header_values,
        )
        values.append(value)
        source_metadata.append(source_cell)
    return values, source_metadata


def copy_openpyxl_cell(source: Any, target: Any) -> None:
    target.value = source.value
    if source.has_style:
        target._style = copy(source._style)
    if source.number_format:
        target.number_format = source.number_format
    if source.font:
        target.font = copy(source.font)
    if source.fill:
        target.fill = copy(source.fill)
    if source.border:
        target.border = copy(source.border)
    if source.alignment:
        target.alignment = copy(source.alignment)
    if source.protection:
        target.protection = copy(source.protection)
    if source.hyperlink:
        target._hyperlink = copy(source.hyperlink)
    if source.comment:
        target.comment = copy(source.comment)


def copy_cells_to_row(source_cells: tuple[Any, ...], target_sheet: Any, row_index: int) -> None:
    for column_index, source_cell in enumerate(source_cells[:13], 1):
        copy_openpyxl_cell(source_cell, target_sheet.cell(row_index, column_index))


def copy_sheet_layout(source_sheet: Any, target_sheet: Any) -> None:
    try:
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise RuntimeError("openpyxl is required for worksheet layout copying") from exc

    target_sheet.freeze_panes = source_sheet.freeze_panes
    target_sheet.sheet_view.showGridLines = source_sheet.sheet_view.showGridLines
    target_sheet.sheet_format.defaultRowHeight = source_sheet.sheet_format.defaultRowHeight
    target_sheet.sheet_format.defaultColWidth = source_sheet.sheet_format.defaultColWidth
    target_sheet.page_margins = copy(source_sheet.page_margins)
    target_sheet.page_setup = copy(source_sheet.page_setup)
    target_sheet.print_options = copy(source_sheet.print_options)
    for column_index in range(1, 14):
        column_letter = get_column_letter(column_index)
        source_dimension = source_sheet.column_dimensions[column_letter]
        target_dimension = target_sheet.column_dimensions[column_letter]
        target_dimension.width = source_dimension.width
        target_dimension.hidden = source_dimension.hidden
        target_dimension.outlineLevel = source_dimension.outlineLevel
        target_dimension.collapsed = source_dimension.collapsed


def copy_row_layout(source_sheet: Any, target_sheet: Any, source_row_index: int, target_row_index: int) -> None:
    source_dimension = source_sheet.row_dimensions[source_row_index]
    target_dimension = target_sheet.row_dimensions[target_row_index]
    target_dimension.height = source_dimension.height
    target_dimension.hidden = source_dimension.hidden
    target_dimension.outlineLevel = source_dimension.outlineLevel
    target_dimension.collapsed = source_dimension.collapsed


def copy_cell_metadata(source: Any | None, target: Any) -> None:
    if source is None:
        return
    if source.hyperlink:
        hyperlink = copy(source.hyperlink)
        hyperlink.ref = target.coordinate
        target._hyperlink = hyperlink
    if source.comment:
        target.comment = copy(source.comment)


def write_template_header(target_sheet: Any, row_index: int, template_sheet: Any) -> None:
    for column_index, column in enumerate(CANONICAL_COLUMNS, 1):
        target = target_sheet.cell(row_index, column_index, column)
        copy_cell_format(template_sheet.cell(1, column_index), target)


def write_template_data_row(
    target_sheet: Any,
    row_index: int,
    values: list[Any],
    source_metadata: list[Any | None],
    template_sheet: Any,
) -> None:
    for column_index, value in enumerate(values, 1):
        target = target_sheet.cell(row_index, column_index, value)
        copy_cell_format(template_sheet.cell(2, column_index), target)
        copy_cell_metadata(source_metadata[column_index - 1], target)
    text_values = ["" if value is None else str(value) for value in values]
    target_sheet.row_dimensions[row_index].height = estimate_row_height(text_values)


def merge_continuation_shared_cells(
    target_sheet: Any,
    start_row: int,
    end_row: int,
    header_rows: set[int] | None = None,
) -> None:
    if end_row <= start_row:
        return
    header_rows = header_rows or set()
    shared_column_indexes = [
        index
        for index, column in enumerate(CANONICAL_COLUMNS, 1)
        if column in SHARED_WORKBOOK_COLUMNS
    ]

    def finish_run(column_index: int, run_start: int | None, run_end: int) -> None:
        if run_start is not None and run_end > run_start:
            target_sheet.merge_cells(
                start_row=run_start,
                start_column=column_index,
                end_row=run_end,
                end_column=column_index,
            )

    for column_index in shared_column_indexes:
        run_start: int | None = None
        for row_index in range(start_row, end_row + 1):
            if row_index in header_rows:
                finish_run(column_index, run_start, row_index - 1)
                run_start = None
                continue
            value = target_sheet.cell(row_index, column_index).value
            if value is not None and str(value).strip() != "":
                finish_run(column_index, run_start, row_index - 1)
                run_start = row_index
        finish_run(column_index, run_start, end_row)


def write_fallback_header(target_sheet: Any, row_index: int) -> None:
    for column_index, column in enumerate(CANONICAL_COLUMNS, 1):
        target_sheet.cell(row_index, column_index, column)


def management_manifest_base(kind: str, source_root: Path, output_root: Path, alias_file: Path | None) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "kind": kind,
        "generated_at": utc_now(),
        "source_root": str(source_root),
        "output_root": str(output_root),
        "alias_file": str(alias_file or default_major_alias_file()),
    }


def source_workbook_files(root: Path) -> list[Path]:
    return sorted(
        path
        for path in root.iterdir()
        if path.is_file()
        and not path.name.startswith("~$")
        and path.suffix.lower() in {".xlsx", ".xlsm"}
    )


def compact_search_text(values: list[Any], *context: Any) -> str:
    parts = [clean_display_text(item, "") for item in [*context, *values]]
    return " ".join(part for part in parts if part)


MENTOR_INDEX_WORKBOOK_COLUMNS = [
    ("index_id", "索引ID"),
    ("region", "地区"),
    ("school", "学校"),
    ("canonical_major", "规范专业"),
    ("original_major", "原专业"),
    ("mentor_name", "导师姓名"),
    ("mentor_homepage", "导师官网"),
    ("source_path", "源总表"),
    ("source_sheet", "源Sheet"),
    ("source_row", "源行"),
    ("output_path", "管理表"),
    ("output_row", "管理行"),
    ("alias_matched", "同义词命中"),
    ("matched_alias", "命中同义词"),
    ("warnings", "Warnings"),
    ("search_text", "检索文本"),
]


def mentor_index_id(source_path: Any, source_row: Any) -> str:
    raw = f"{source_path}#{source_row}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def extract_mentor_name(mentor_text: Any) -> str:
    text = clean_display_text(mentor_text, "")
    if not text:
        return ""
    match = re.search(
        r"导师姓名\s*[:：]\s*(.+?)(?=(?:\s+性别\s*[:：]|\s+职称\s*[:：]|\n|\r|\*注|$))",
        text,
    )
    if match:
        return match.group(1).strip(' "\'“”')
    first_line = next((line.strip() for line in str(mentor_text).splitlines() if line.strip()), "")
    return first_line[:120].strip(' "\'“”')


def write_mentor_index_workbook(index_path: Path, entries: list[dict[str, Any]]) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise RuntimeError("openpyxl is required for mentor index workbook generation") from exc

    wb = Workbook()
    ws = wb.active
    ws.title = "导师索引"
    ws.freeze_panes = "A2"
    ws.sheet_view.showGridLines = False
    thin = Side(style="thin", color="D9EAF7")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill("solid", fgColor="D9EAF7")
    header_font = Font(name="Arial", size=10, bold=True)
    data_font = Font(name="Arial", size=10)
    alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for column_index, (_, header) in enumerate(MENTOR_INDEX_WORKBOOK_COLUMNS, 1):
        cell = ws.cell(1, column_index, header)
        cell.fill = header_fill
        cell.font = header_font
        cell.border = border
        cell.alignment = alignment
    for row_index, entry in enumerate(entries, 2):
        for column_index, (field, _) in enumerate(MENTOR_INDEX_WORKBOOK_COLUMNS, 1):
            value = entry.get(field)
            if isinstance(value, list):
                value = "; ".join(str(item) for item in value)
            elif isinstance(value, bool):
                value = "是" if value else "否"
            cell = ws.cell(row_index, column_index, value)
            cell.font = data_font
            cell.border = border
            cell.alignment = alignment
        ws.row_dimensions[row_index].height = 72
    widths = {
        1: 16,
        2: 14,
        3: 34,
        4: 42,
        5: 42,
        6: 24,
        7: 42,
        8: 48,
        9: 14,
        10: 10,
        11: 52,
        12: 10,
        13: 12,
        14: 24,
        15: 28,
        16: 80,
    }
    for column_index, width in widths.items():
        ws.column_dimensions[get_column_letter(column_index)].width = width
    ws.auto_filter.ref = ws.dimensions
    index_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(index_path)
    wb.close()


def normalize_search_text(value: Any) -> str:
    return re.sub(r"\s+", " ", clean_display_text(value, "")).casefold()


def search_mentor_management_index(
    index_path: Path | None = None,
    query: str = "",
    region: str | None = None,
    school: str | None = None,
    major: str | None = None,
    limit: int = 50,
    match_mode: str = "all",
    include_full: bool = False,
) -> dict[str, Any]:
    index_path = index_path or (default_mentor_management_root() / "_index.json")
    index = read_json(index_path)
    if match_mode not in {"all", "any"}:
        raise ValueError("match_mode must be all or any")
    query_terms = [
        normalize_search_text(term)
        for term in re.split(r"\s+", query)
        if normalize_search_text(term)
    ]
    filters = {
        "region": normalize_search_text(region),
        "school": normalize_search_text(school),
        "canonical_major": normalize_search_text(major),
    }
    hits: list[dict[str, Any]] = []
    for entry in index.get("entries", []):
        search_text = normalize_search_text(entry.get("search_text", ""))
        if query_terms and match_mode == "all" and not all(term in search_text for term in query_terms):
            continue
        if query_terms and match_mode == "any" and not any(term in search_text for term in query_terms):
            continue
        if filters["region"] and filters["region"] not in normalize_search_text(entry.get("region", "")):
            continue
        if filters["school"] and filters["school"] not in normalize_search_text(entry.get("school", "")):
            continue
        if filters["canonical_major"] and filters["canonical_major"] not in normalize_search_text(
            entry.get("canonical_major", "")
        ):
            continue
        score = sum(search_text.count(term) for term in query_terms) if query_terms else 0
        hit = dict(entry)
        hit["score"] = score
        hits.append(hit)
    hits.sort(key=lambda item: (-int(item.get("score", 0)), item.get("output_path", ""), item.get("source_row", 0)))
    limited_hits = hits[: max(0, min(limit, 100))]
    return {
        "query": query,
        "index_path": str(index_path),
        "match_mode": match_mode,
        "filters": {key: value for key, value in {"region": region, "school": school, "major": major}.items() if value},
        "hits": limited_hits if include_full else [summarize_mentor_index_hit(hit) for hit in limited_hits],
        "total_hits": len(hits),
    }


def summarize_mentor_index_hit(hit: dict[str, Any]) -> dict[str, Any]:
    keys = [
        "index_id",
        "score",
        "region",
        "school",
        "canonical_major",
        "original_major",
        "mentor_name",
        "mentor_homepage",
        "source_path",
        "source_sheet",
        "source_row",
        "output_path",
        "output_row",
        "warnings",
    ]
    return {key: hit.get(key) for key in keys if key in hit}


def build_mentor_management(
    source_root: Path | None = None,
    output_root: Path | None = None,
    alias_file: Path | None = None,
    template_path: Path | None = None,
) -> dict[str, Any]:
    try:
        from openpyxl import Workbook, load_workbook
    except ImportError as exc:
        raise RuntimeError("openpyxl is required for mentor management") from exc

    source_root = source_root or default_source_workbooks_root()
    output_root = output_root or default_mentor_management_root()
    alias_file = alias_file or default_major_alias_file()
    template_path = template_path or default_workbook_template_path()
    aliases = load_major_aliases(alias_file)
    generated_by = "mentor_selection_cli.build_mentor_management"
    reset_management_output_root(output_root, generated_by)
    template_wb = load_workbook(template_path)
    template_sheet = template_wb[template_wb.sheetnames[0]]

    groups: dict[tuple[str, str, str], dict[str, Any]] = {}
    entries: list[dict[str, Any]] = []
    index_entries: list[dict[str, Any]] = []
    needs_review_rows = 0
    source_files = source_workbook_files(source_root)

    try:
        for source_path in source_files:
            region, region_warnings = workbook_region_from_filename(source_path)
            source_wb = load_workbook(source_path)
            try:
                source_sheet = source_wb[source_wb.sheetnames[0]]
                current_header_values: list[Any] = list(CANONICAL_COLUMNS)
                current_projection = default_header_projection()
                current_school: str | None = None
                current_major: str | None = None
                for source_row_index, source_cells in enumerate(
                    source_sheet.iter_rows(min_row=1, max_col=source_sheet.max_column),
                    start=1,
                ):
                    raw_values = row_values(source_cells)
                    if is_blank_values(raw_values):
                        continue
                    if is_header_row(raw_values):
                        current_header_values = raw_values
                        current_projection = source_header_projection(raw_values)
                        continue
                    values, source_metadata = project_source_cells(
                        source_cells,
                        current_projection,
                        current_header_values,
                    )
                    row_warnings = list(region_warnings)
                    if values[0] is not None and str(values[0]).strip():
                        current_school = clean_display_text(values[0])
                    if len(values) >= 4 and values[3] is not None and str(values[3]).strip():
                        current_major = clean_display_text(values[3])
                    if not current_school:
                        current_school = "_needs-review"
                        row_warnings.append("missing_school_context")
                    if not current_major:
                        current_major = "_needs-review"
                        row_warnings.append("missing_major_context")
                    major_info = canonicalize_major(current_major, aliases)
                    canonical_major = major_info["canonical_major"]
                    if current_school == "_needs-review" or canonical_major == "_needs-review":
                        needs_review_rows += 1
                    key = (region, current_school, canonical_major)
                    output_path = (
                        output_root
                        / safe_path_segment(region)
                        / safe_path_segment(current_school)
                        / safe_path_segment(canonical_major)
                        / "\u5bfc\u5e08\u8868.xlsx"
                    )
                    group = groups.get(key)
                    if group is None:
                        out_wb = Workbook()
                        out_ws = out_wb.active
                        out_ws.title = "Sheet1"
                        copy_sheet_layout(template_sheet, out_ws)
                        write_template_header(out_ws, 1, template_sheet)
                        out_ws.row_dimensions[1].height = template_sheet.row_dimensions[1].height
                        group = {
                            "workbook": out_wb,
                            "sheet": out_ws,
                            "output_path": output_path,
                            "region": region,
                            "school": current_school,
                            "canonical_major": canonical_major,
                            "mentor_count": 0,
                            "row_count": 0,
                            "source_workbooks": set(),
                        }
                        groups[key] = group
                    target_row_index = int(group["row_count"]) + 2
                    write_template_data_row(
                        group["sheet"],
                        target_row_index,
                        values,
                        source_metadata,
                        template_sheet,
                    )
                    group["row_count"] += 1
                    group["source_workbooks"].add(str(source_path))
                    has_mentor = mentor_present(values)
                    if has_mentor:
                        group["mentor_count"] += 1
                    entry = {
                        "source_path": str(source_path),
                        "source_sheet": source_sheet.title,
                        "source_row": source_row_index,
                        "output_path": str(output_path),
                        "output_row": target_row_index,
                        "region": region,
                        "school": current_school,
                        "original_major": current_major,
                        "canonical_major": canonical_major,
                        "alias_matched": major_info["alias_matched"],
                        "matched_alias": major_info["matched_alias"],
                        "mentor_present": has_mentor,
                        "warnings": row_warnings,
                    }
                    entries.append(entry)
                    if has_mentor:
                        search_text = compact_search_text(values, region, current_school, current_major, canonical_major)
                        mentor_text = clean_display_text(values[7], "")
                        index_entries.append(
                            {
                                **entry,
                                "index_id": mentor_index_id(source_path, source_row_index),
                                "mentor_name": extract_mentor_name(mentor_text),
                                "mentor_text": mentor_text,
                                "mentor_homepage": clean_display_text(values[10] if len(values) > 10 else "", ""),
                                "search_text": search_text,
                            }
                        )
            finally:
                source_wb.close()
    finally:
        template_wb.close()

    group_summaries: list[dict[str, Any]] = []
    for group in groups.values():
        output_path = Path(group["output_path"])
        output_path.parent.mkdir(parents=True, exist_ok=True)
        merge_continuation_shared_cells(group["sheet"], 2, int(group["row_count"]) + 1)
        group["workbook"].save(output_path)
        group["workbook"].close()
        group_summaries.append(
            {
                "output_path": str(output_path),
                "region": group["region"],
                "school": group["school"],
                "canonical_major": group["canonical_major"],
                "mentor_count": group["mentor_count"],
                "row_count": group["row_count"],
                "source_workbooks": sorted(group["source_workbooks"]),
            }
        )

    manifest = {
        **management_manifest_base("mentor-management", source_root, output_root, alias_file),
        "generated_by": generated_by,
        "template_path": str(template_path),
        "mentor_index_workbook": str(output_root / "_index.xlsx"),
        "totals": {
            "source_workbooks": len(source_files),
            "classified_rows": len(entries),
            "mentor_rows": sum(1 for entry in entries if entry["mentor_present"]),
            "needs_review_rows": needs_review_rows,
            "output_workbooks": len(group_summaries),
            "index_entries": len(index_entries),
        },
        "groups": sorted(group_summaries, key=lambda item: item["output_path"]),
        "entries": entries,
    }
    index = {
        **management_manifest_base("mentor-management-index", source_root, output_root, alias_file),
        "generated_by": generated_by,
        "template_path": str(template_path),
        "index_workbook": str(output_root / "_index.xlsx"),
        "entries": index_entries,
    }
    write_json(output_root / "_manifest.json", manifest)
    write_json(output_root / "_index.json", index)
    write_mentor_index_workbook(output_root / "_index.xlsx", index_entries)
    return manifest


def format_single_source_workbook(source_path: Path, output_path: Path, template_sheet: Any) -> dict[str, Any]:
    try:
        from openpyxl import Workbook, load_workbook
    except ImportError as exc:
        raise RuntimeError("openpyxl is required for source workbook formatting") from exc

    source_wb = load_workbook(source_path)
    formatted_wb = Workbook()
    formatted_ws = formatted_wb.active
    output_rows = 0
    source_rows = 0
    try:
        source_sheet = source_wb[source_wb.sheetnames[0]]
        formatted_ws.title = source_sheet.title[:31]
        copy_sheet_layout(template_sheet, formatted_ws)
        current_header_values: list[Any] = list(CANONICAL_COLUMNS)
        current_projection = default_header_projection()
        header_written = False
        header_rows: set[int] = set()
        for source_row_index, source_cells in enumerate(
            source_sheet.iter_rows(min_row=1, max_col=source_sheet.max_column),
            start=1,
        ):
            raw_values = row_values(source_cells)
            if is_blank_values(raw_values):
                continue
            source_rows = source_row_index
            if is_header_row(raw_values):
                current_header_values = raw_values
                current_projection = source_header_projection(raw_values)
                output_rows += 1
                write_template_header(formatted_ws, output_rows, template_sheet)
                formatted_ws.row_dimensions[output_rows].height = template_sheet.row_dimensions[1].height
                header_rows.add(output_rows)
                header_written = True
                continue
            if not header_written:
                output_rows += 1
                write_template_header(formatted_ws, output_rows, template_sheet)
                formatted_ws.row_dimensions[output_rows].height = template_sheet.row_dimensions[1].height
                header_rows.add(output_rows)
                header_written = True
            values, source_metadata = project_source_cells(
                source_cells,
                current_projection,
                current_header_values,
            )
            output_rows += 1
            write_template_data_row(
                formatted_ws,
                output_rows,
                values,
                source_metadata,
                template_sheet,
            )
        merge_continuation_shared_cells(formatted_ws, 1, output_rows, header_rows)
    finally:
        source_wb.close()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    formatted_wb.save(output_path)
    formatted_wb.close()
    return {
        "source_path": str(source_path),
        "output_path": str(output_path),
        "source_rows_seen": source_rows,
        "output_rows": output_rows,
    }


def format_source_workbooks(
    source_root: Path | None = None,
    output_root: Path | None = None,
    template_path: Path | None = None,
    in_place: bool = False,
) -> dict[str, Any]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("openpyxl is required for source workbook formatting") from exc

    source_root = source_root or default_source_workbooks_root()
    template_path = template_path or default_workbook_template_path()
    if in_place and output_root is not None:
        raise ValueError("--output-root cannot be used with --in-place")
    if output_root is None:
        output_root = source_root if in_place else source_root.with_name(f"{source_root.name}-formatted")
    template_wb = load_workbook(template_path)
    template_sheet = template_wb[template_wb.sheetnames[0]]
    entries: list[dict[str, Any]] = []
    try:
        for source_path in source_workbook_files(source_root):
            output_path = source_path if in_place else output_root / source_path.name
            entries.append(format_single_source_workbook(source_path, output_path, template_sheet))
    finally:
        template_wb.close()
    return {
        "schema_version": 1,
        "generated_by": "mentor_selection_cli.format_source_workbooks",
        "generated_at": utc_now(),
        "source_root": str(source_root),
        "output_root": str(output_root),
        "template_path": str(template_path),
        "in_place": in_place,
        "totals": {
            "source_workbooks": len(entries),
            "formatted_workbooks": len(entries),
        },
        "entries": entries,
    }


def parse_student_history_filename(path: Path) -> dict[str, Any]:
    stem = clean_display_text(path.stem, "")
    parts = [clean_display_text(part, "") for part in re.split(r"\s*[-－]\s*", stem)]
    parts = [part for part in parts if part]
    warnings: list[str] = []
    if parts and parts[0].casefold().startswith("copy of "):
        parts[0] = parts[0][len("copy of ") :].strip()
        warnings.append("copy_prefix_removed")
    if len(parts) < 3:
        return {
            "region": "_needs-review",
            "major": "_needs-review",
            "student": safe_path_segment(stem or path.stem, "_unknown-student"),
            "advisor": None,
            "date_label": None,
            "warnings": [*warnings, "filename_has_too_few_parts"],
        }
    return {
        "region": parts[0],
        "major": parts[1],
        "student": parts[2],
        "advisor": parts[3] if len(parts) > 3 else None,
        "date_label": parts[4] if len(parts) > 4 else None,
        "warnings": warnings,
    }


def short_path_hash(path: Path) -> str:
    return hashlib.sha1(str(path).encode("utf-8")).hexdigest()[:8]


def build_student_management(
    historical_root: Path | None = None,
    output_root: Path | None = None,
    alias_file: Path | None = None,
) -> dict[str, Any]:
    historical_root = historical_root or default_historical_results_root()
    output_root = output_root or default_student_management_root()
    alias_file = alias_file or default_major_alias_file()
    aliases = load_major_aliases(alias_file)
    generated_by = "mentor_selection_cli.build_student_management"
    reset_management_output_root(output_root, generated_by)

    entries: list[dict[str, Any]] = []
    used_outputs: set[Path] = set()
    needs_review_files = 0
    for source_path in sorted(historical_root.rglob("*")):
        if source_path.name.startswith("~$") or source_path.suffix.lower() not in {".xlsx", ".xlsm"}:
            continue
        parsed = parse_student_history_filename(source_path)
        major_info = canonicalize_major(parsed["major"], aliases)
        region = parsed["region"]
        canonical_major = major_info["canonical_major"]
        if region == "_needs-review" or canonical_major == "_needs-review":
            needs_review_files += 1
        suffix = source_path.suffix.lower()
        base_output_path = (
            output_root
            / safe_path_segment(region)
            / safe_path_segment(canonical_major)
            / f"{safe_path_segment(parsed['student'], '_unknown-student')}{suffix}"
        )
        output_path = base_output_path
        if output_path in used_outputs or output_path.exists():
            output_path = output_path.with_name(
                f"{output_path.stem}-{short_path_hash(source_path)}{output_path.suffix}"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, output_path)
        used_outputs.add(output_path)
        entries.append(
            {
                "source_path": str(source_path),
                "output_path": str(output_path),
                "region": region,
                "original_major": parsed["major"],
                "canonical_major": canonical_major,
                "alias_matched": major_info["alias_matched"],
                "matched_alias": major_info["matched_alias"],
                "student": parsed["student"],
                "advisor": parsed["advisor"],
                "date_label": parsed["date_label"],
                "warnings": parsed["warnings"],
            }
        )

    manifest = {
        **management_manifest_base("student-management", historical_root, output_root, alias_file),
        "generated_by": generated_by,
        "totals": {
            "student_files": len(entries),
            "needs_review_files": needs_review_files,
            "output_files": len(used_outputs),
        },
        "entries": entries,
    }
    write_json(output_root / "_manifest.json", manifest)
    return manifest


def build_knowledge_management(
    historical_root: Path | None = None,
    source_root: Path | None = None,
    mentor_output_root: Path | None = None,
    student_output_root: Path | None = None,
    alias_file: Path | None = None,
    template_path: Path | None = None,
) -> dict[str, Any]:
    mentor_manifest = build_mentor_management(source_root, mentor_output_root, alias_file, template_path)
    student_manifest = build_student_management(historical_root, student_output_root, alias_file)
    return {
        "generated_at": utc_now(),
        "mentor_management_manifest": str(Path(mentor_manifest["output_root"]) / "_manifest.json"),
        "student_management_manifest": str(Path(student_manifest["output_root"]) / "_manifest.json"),
        "mentor_totals": mentor_manifest["totals"],
        "student_totals": student_manifest["totals"],
    }


CHINESE_NUMBERS = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}

SCHOOL_ALIASES = {
    "澳门大学": "澳门大学",
    "澳大": "澳门大学",
    "澳科大": "澳门科技大学",
    "澳门科技大学": "澳门科技大学",
    "奥塔哥": "奥塔哥大学",
    "奥塔哥大学": "奥塔哥大学",
    "奥克兰": "奥克兰大学",
    "奥克兰大学": "奥克兰大学",
    "港大": "香港大学",
    "香港大学": "香港大学",
    "港中文": "香港中文大学",
    "香港中文大学": "香港中文大学",
    "墨尔本大学": "墨尔本大学",
    "澳国立": "澳大利亚国立大学",
    "澳大利亚国立大学": "澳大利亚国立大学",
    "悉尼大学": "悉尼大学",
    "新南威尔士大学": "新南威尔士大学",
    "澳门理工大学": "澳门理工大学",
    "澳门科技大学": "澳门科技大学",
}

REGION_ALIASES = {
    "香港": "香港",
    "中国香港": "香港",
    "澳门": "澳门",
    "台湾": "台湾",
    "新西兰": "新西兰",
    "澳大利亚": "澳大利亚",
    "澳洲": "澳大利亚",
    "美国": "美国",
    "新加坡": "新加坡",
    "欧陆": "欧陆",
}

DAILY_BATCH_FIELD_BOUNDARY_MARKERS = (
    "申请入学年份",
    "申请年份",
    "意向国家",
    "意向国家/地区",
    "具体意向院校",
    "有无院校排名偏好",
    "意向学校排名",
    "专业范围",
    "不接受",
    "是否有其他特殊需求",
    "能否接受交叉",
    "是否接受导师5年内",
    "导师5年内",
    "是否理解",
    "参考导师",
    "其他特殊需求",
    "业务详情",
    "沟通与协调专员",
    "客户经理",
    "择导类型",
    "择导个数",
    "择导数量",
    "DDL",
)


def chinese_number_to_int(text: str) -> int | None:
    text = text.strip()
    if text.isdigit():
        return int(text)
    if not text:
        return None
    if text == "十":
        return 10
    if "十" in text:
        left, _, right = text.partition("十")
        tens = CHINESE_NUMBERS.get(left, 1 if not left else 0)
        ones = CHINESE_NUMBERS.get(right, 0) if right else 0
        value = tens * 10 + ones
        return value if value > 0 else None
    return CHINESE_NUMBERS.get(text)


def extract_declared_student_count(text: str) -> int | None:
    match = re.search(r"([一二两三四五六七八九十\d]{1,3})\s*个\s*需求", text)
    if not match:
        return None
    return chinese_number_to_int(match.group(1))


def normalize_daily_batch_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def is_daily_batch_student_heading(line: str) -> bool:
    text = line.strip()
    if not re.fullmatch(r"[\u4e00-\u9fff]{2,8}", text):
        return False
    return not any(marker in text for marker in ("需求", "详情", "业务", "申请", "专业", "择导"))


def split_daily_batch_students(text: str) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    current_name: str | None = None
    current_lines: list[str] = []
    for line in normalize_daily_batch_text(text).splitlines():
        if is_daily_batch_student_heading(line):
            if current_name is not None:
                blocks.append((current_name, "\n".join(current_lines).strip()))
            current_name = line.strip()
            current_lines = [line.strip()]
            continue
        if current_name is not None:
            current_lines.append(line)
    if current_name is not None:
        blocks.append((current_name, "\n".join(current_lines).strip()))
    return blocks


def strip_daily_batch_number_prefix(line: str) -> str:
    text = line.strip()
    text = re.sub(r"^[^\w\u4e00-\u9fff]*", "", text)
    text = re.sub(r"^\d+\s*[\.、]\s*", "", text)
    return text.strip()


def is_daily_batch_field_boundary(line: str) -> bool:
    text = strip_daily_batch_number_prefix(line)
    return any(marker in text for marker in DAILY_BATCH_FIELD_BOUNDARY_MARKERS)


def line_contains_any_label(line: str, labels: tuple[str, ...]) -> bool:
    text = strip_daily_batch_number_prefix(line)
    return any(label in text for label in labels)


def text_after_colon(line: str) -> str:
    if "：" in line:
        return line.split("：", 1)[1].strip()
    if ":" in line:
        return line.split(":", 1)[1].strip()
    return ""


def extract_daily_batch_field(block: str, labels: tuple[str, ...]) -> str:
    lines = block.splitlines()
    for index, line in enumerate(lines):
        if not line_contains_any_label(line, labels):
            continue
        values = [text_after_colon(line)]
        for follow in lines[index + 1:]:
            if is_daily_batch_field_boundary(follow):
                break
            values.append(follow.strip())
        return "\n".join(value for value in values if value).strip()
    return ""


def normalize_entry_year(value: str) -> str:
    text = value.strip()
    if not text:
        return ""
    if re.search(r"26\s*秋.*27\s*春|26秋.*27春", text):
        return "2026 Fall primary; 2027 Spring secondary"
    year_match = re.search(r"(20)?(\d{2})", text)
    if not year_match:
        return text
    year = int(year_match.group(2))
    full_year = year if year >= 100 else 2000 + year
    if re.search(r"秋|fall", text, re.IGNORECASE):
        return f"{full_year} Fall"
    if re.search(r"春|spring", text, re.IGNORECASE):
        return f"{full_year} Spring"
    return str(full_year)


def normalize_deadline(value: str, default_date: str) -> str:
    text = value.strip()
    match = re.search(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?", text)
    if match:
        return f"{int(match.group(1)):04d}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"
    match = re.search(r"(\d{1,2})\s*[./]\s*(\d{1,2})", text)
    if match:
        return f"{default_date[:4]}-{int(match.group(1)):02d}-{int(match.group(2)):02d}"
    match = re.fullmatch(r"(\d{2})(\d{2})", text)
    if match:
        return f"{default_date[:4]}-{int(match.group(1)):02d}-{int(match.group(2)):02d}"
    return text


def extract_deadline(block: str, default_date: str) -> str:
    match = re.search(r"DDL\s*[：:]\s*([^\n，,]+)", block, re.IGNORECASE)
    if not match:
        return ""
    return normalize_deadline(match.group(1), default_date)


def extract_target_count(block: str, school_quotas: list[dict[str, Any]], region_quotas: list[dict[str, Any]]) -> int | None:
    for pattern in (
        r"(?:择导个数|择导数量)\s*[：:]?\s*(\d+)\s*(?:个|位)?",
        r"(?:第一轮筛选|第[一二三四五六七八九十\d]+\s*轮筛选)\s*(\d+)\s*位",
    ):
        match = re.search(pattern, block)
        if match:
            return int(match.group(1))
    quota_sum = sum(int(quota["count"]) for quota in [*school_quotas, *region_quotas])
    return quota_sum or None


def extract_urls(text: str) -> list[dict[str, str]]:
    urls = re.findall(r"https?://[^\s，,。)）]+", text)
    return [{"url": url.rstrip("。.,，、；;")} for url in unique_preserve_order(urls)]


def normalize_alias_name(name: str, aliases: dict[str, str]) -> str | None:
    cleaned = re.sub(r"\s+", "", name)
    cleaned = cleaned.strip("：:，,、/（）()[]【】")
    if cleaned in aliases:
        return aliases[cleaned]
    for alias, canonical in aliases.items():
        if alias in cleaned and len(alias) >= 2:
            return canonical
    return None


def parse_named_quotas(text: str, aliases: dict[str, str]) -> list[dict[str, Any]]:
    quotas: list[dict[str, Any]] = []
    for match in re.finditer(r"([\u4e00-\u9fffA-Za-z（）()]+?)\s*[-－]?\s*(\d+)\s*(?:个名额|位老师|位导师|个导师|位|个|名)?", text):
        canonical = normalize_alias_name(match.group(1), aliases)
        if not canonical:
            continue
        quotas.append({"name": canonical, "count": int(match.group(2)), "hard": True})
    deduped: list[dict[str, Any]] = []
    seen: set[str] = set()
    for quota in quotas:
        key = quota["name"]
        if key in seen:
            continue
        seen.add(key)
        deduped.append(quota)
    return deduped


def parse_direction_quotas(text: str) -> list[dict[str, Any]]:
    quotas: list[dict[str, Any]] = []
    if "民族音乐学" in text and "中国音乐研究" in text:
        match = re.search(r"中国音乐研究\s*[-－]?\s*(\d+)", text)
        if match:
            quotas.append({"name": "民族音乐学/中国音乐研究", "count": int(match.group(1)), "hard": True})
    if "音乐教育" in text:
        match = re.search(r"音乐教育.*?[-－]\s*(\d+)", text)
        if match:
            quotas.append({"name": "音乐教育", "count": int(match.group(1)), "hard": True})
    return quotas


def split_regions(value: str) -> list[str]:
    regions: list[str] = []
    for chunk in re.split(r"[，,、/\s]+", value):
        canonical = normalize_alias_name(chunk, REGION_ALIASES)
        if canonical:
            regions.append(canonical)
    return unique_preserve_order(regions)


def extract_business_info(block: str, date: str) -> dict[str, Any]:
    coordinator = ""
    match = re.search(r"(?:沟通与协调专员|客户经理)\s*[：:]\s*([^\n，,]+)", block)
    if match:
        coordinator = match.group(1).strip()
        coordinator = re.split(r"择导类型|择导个数|择导数量|DDL", coordinator)[0].strip("，, ")
    selection_type = ""
    match = re.search(r"择导类型\s*[：:]\s*([^\n，,]+)", block)
    if match:
        selection_type = re.split(r"择导个数|择导数量|DDL", match.group(1))[0].strip("，, ")
    return {
        "coordinator": coordinator,
        "selection_type": selection_type,
        "deadline": extract_deadline(block, date),
    }


def round_label(round_number: int | None) -> str:
    if round_number is None:
        return "未标明轮次"
    return f"第 {round_number} 轮"


def parse_selection_round_number(text: str) -> int | None:
    if not text:
        return None
    patterns = (
        r"第\s*([一二两三四五六七八九十\d]{1,3})\s*轮",
        r"([一二两三四五六七八九十\d]{1,3})\s*轮\s*择导",
        r"([一二两三四五六七八九十\d]{1,3})\s*轮",
        r"第\s*([一二两三四五六七八九十\d]{1,3})\s*批\s*择导",
        r"([一二两三四五六七八九十\d]{1,3})\s*批\s*择导",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if not match:
            continue
        value = chinese_number_to_int(match.group(1))
        if value is not None:
            return value
    return None


def extract_selection_round(block: str) -> dict[str, Any]:
    raw = ""
    match = re.search(r"(?:当前择导轮数|择导轮数|择导类型)\s*[：:]\s*([^\n，,]+)", block)
    if match:
        raw = match.group(1).strip()
    current_round = parse_selection_round_number(raw) or parse_selection_round_number(block)
    return {
        "current_round": current_round,
        "round_label": round_label(current_round),
        "raw": raw,
    }


def parse_round_number_list(text: str) -> list[int]:
    rounds: list[int] = []
    for match in re.finditer(r"第?\s*([一二两三四五六七八九十\d]{1,3})\s*轮", text):
        value = chinese_number_to_int(match.group(1))
        if value is not None:
            rounds.append(value)
    return sorted(set(rounds))


def extract_explicit_avoid_rounds(block: str) -> list[int]:
    match = re.search(r"(?:避开的择导轮数|避开择导轮数|避开轮数)\s*[：:]\s*([^\n]+)", block)
    if not match:
        return []
    return parse_round_number_list(match.group(1))


def bool_from_yes_no_line(block: str, label_pattern: str) -> bool:
    target = "导师" if "导师" in label_pattern else "院校"
    match = None
    for line in block.splitlines():
        compact_line = re.sub(r"\s+", "", line)
        if "避开之前" not in compact_line or target not in compact_line:
            continue
        label_value_pattern = rf"避开之前[^\n：:]*{re.escape(target)}[^\n：:]*[：:]\s*([^\n]*)"
        match = re.search(label_value_pattern, line)
        if not match:
            match = re.search(r"(?:为|=)\s*(是|否|yes|no|true|false|0|1)", compact_line, re.IGNORECASE)
        if match:
            break
    if not match:
        return False
    value = match.group(1).strip().lower()
    normalized = re.sub(r"\s+", "", value)
    negative_prefixes = ("否", "无", "不", "未提供", "none", "no", "false", "0", "/", "na", "n/a")
    return bool(normalized) and not normalized.startswith(negative_prefixes)


def extract_round_exclusion_policy(block: str, selection_round: dict[str, Any]) -> dict[str, Any]:
    current_round = selection_round.get("current_round")
    avoid_previous_mentors = bool_from_yes_no_line(block, r"❌?是否避开之前导师")
    avoid_previous_schools = bool_from_yes_no_line(block, r"❌?是否避开之前院校")
    explicit_rounds = extract_explicit_avoid_rounds(block)
    mentor_rounds = explicit_rounds
    if not mentor_rounds and avoid_previous_mentors and isinstance(current_round, int) and current_round > 1:
        mentor_rounds = list(range(1, current_round))
    return {
        "avoid_previous_mentors": avoid_previous_mentors,
        "avoid_previous_schools": avoid_previous_schools,
        "avoid_all_previous_mentor_rounds": bool(avoid_previous_mentors and not explicit_rounds),
        "mentor_rounds_to_avoid": mentor_rounds,
        "mentor_round_labels_to_avoid": [round_label(number) for number in mentor_rounds],
        "excluded_mentor_names": [],
        "excluded_result_sources": [],
        "missing_round_result_dirs": [],
    }


def extract_constraints(block: str, interdisciplinary: str, special: str, not_accept: str) -> tuple[list[str], list[str], list[str]]:
    combined = "\n".join([block, interdisciplinary, special, not_accept]).lower()
    hard: list[str] = []
    soft: list[str] = []
    notes: list[str] = []
    if any(term in combined for term in ("需要有奖学金", "必须有奖学金", "全奖", "只考虑有奖学金")):
        hard.append("scholarship_required")
    if "实践型phd" in combined or "实践型 phd" in combined:
        hard.append("practice_phd_only")
    if "不要偏理论" in combined or "不能是理论型" in combined:
        hard.append("no_theory")
    if "交论文" in combined:
        hard.append("no_thesis_graduation")
    if "不要亚洲导师" in combined:
        hard.append("no_asian_mentor")
    if "正教授" in combined or "professor" in combined:
        hard.append("professor_required")
    if "社会和组织心理" in combined:
        hard.append("avoid_social_or_organizational_psychology")
    if re.search(r"能否接受交叉[^：:]*[：:]?\s*否|不接受交叉", combined):
        hard.append("no_interdisciplinary")
    if "不太能太偏ai" in combined or "不太能太偏 ai" in combined:
        soft.append("avoid_too_ai")
    if "宿舍" in combined:
        notes.append("housing_required")
    if "香港身份" in combined:
        notes.append("hk_identity")
    return unique_preserve_order(hard), unique_preserve_order(soft), unique_preserve_order(notes)


def extract_blacklist_risks(block: str) -> list[dict[str, str]]:
    risks: list[dict[str, str]] = []
    if re.search(r"避开之前导师\s*[：:]\s*是", block) and not re.search(r"避开之前导师\s*[：:]\s*是\s*[^\n；;，,]*名单", block):
        risks.append({"code": "previous_mentor_blacklist_missing", "message": "要求避开之前导师，但未提供具体名单。"})
    if re.search(r"避开之前院校\s*[：:]\s*是", block) and not re.search(r"避开之前院校\s*[：:]\s*是\s*[^\n；;，,]*名单", block):
        risks.append({"code": "previous_school_blacklist_missing", "message": "要求避开之前院校，但未提供具体名单。"})
    return risks


def assess_interdisciplinary_review(
    block: str,
    interdisciplinary: str,
    direction: str,
    not_accept: str,
    special: str,
    hard_constraints: list[str],
    soft_constraints: list[str],
) -> dict[str, Any]:
    if "no_interdisciplinary" in hard_constraints:
        return {
            "status": "not_required",
            "complexity": "not_applicable",
            "requires_iterative_confirmation": False,
            "reasons": ["student_rejects_interdisciplinary"],
            "review_steps": [],
            "recommended_gate": "continue_with_single_discipline_anchor",
        }

    combined = "\n".join([block, interdisciplinary, direction, not_accept, special])
    combined_lower = combined.lower()
    accepts_cross = bool(
        re.search(r"接受且希望|可以接受|可接受|接受|能接受|是", interdisciplinary)
        or re.search(r"交叉|跨学科|跨领域|\+", direction)
    )
    if not accepts_cross:
        return {
            "status": "not_required",
            "complexity": "simple",
            "requires_iterative_confirmation": False,
            "reasons": [],
            "review_steps": [],
            "recommended_gate": "continue",
        }

    domain_groups = {
        "education": ("教育", "pedagogy", "learning"),
        "art_culture": ("艺术", "插画", "装置", "文化", "遗产", "民俗", "音乐"),
        "therapy_psych_neuro": ("疗愈", "心理", "autism", "gaba", "decision making", "neuro"),
        "law_policy": ("法律", "法学", "合规", "政策", "监管", "ip", "copyright", "隐私", "oecd"),
        "tech_data_ai": ("ai", "aigc", "数据", "计算", "平台", "algorithm"),
        "business_econ": ("商务", "经济", "税", "finance", "supply chain", "logistics", "供应链"),
        "politics_comm": ("政治", "传播", "社群", "地缘", "治理", "international relations"),
        "practice_media": ("电影", "导演", "编剧", "制片", "实践", "产业"),
    }
    matched_domains = [
        name
        for name, terms in domain_groups.items()
        if any(term.lower() in combined_lower for term in terms)
    ]
    reasons: list[str] = []
    if len(matched_domains) >= 2:
        reasons.append("multiple_discipline_domains")
    if re.search(r"不太|不能|不要|不接受|不行|偏|限制|边界|但是|但", combined):
        reasons.append("has_cross_boundary_constraints")
    if "avoid_too_ai" in soft_constraints:
        reasons.append("ai_boundary_requires_review")
    if re.search(r"自动划入|fallback|如果.*再看|先看看|不够", combined, flags=re.IGNORECASE):
        reasons.append("has_fallback_or_reallocation_rule")

    if not reasons:
        return {
            "status": "not_required",
            "complexity": "simple",
            "requires_iterative_confirmation": False,
            "reasons": [],
            "review_steps": [],
            "recommended_gate": "continue",
        }

    return {
        "status": "review_required",
        "complexity": "complex",
        "requires_iterative_confirmation": True,
        "reasons": unique_preserve_order(reasons),
        "matched_domains": unique_preserve_order(matched_domains),
        "review_steps": [
            "confirm_main_discipline_anchor",
            "confirm_allowed_departments_and_exclusions",
            "evaluate_candidate_department_fit",
            "recheck_after_candidate_pool",
        ],
        "recommended_gate": "confirm_before_heavy_search_and_recheck_after_candidate_pool",
    }


STRUCTURED_REQUIREMENT_ROWS: tuple[tuple[str, str], ...] = (
    ("基本信息", "学生姓名"),
    ("基本信息", "申请层级"),
    ("基本信息", "申请入学年份"),
    ("学术背景", "本科院校"),
    ("学术背景", "本科专业"),
    ("学术背景", "本科成绩"),
    ("学术背景", "硕士院校"),
    ("学术背景", "硕士专业"),
    ("学术背景", "硕士成绩"),
    ("语言情况", "语言能力"),
    ("研究准备", "RP"),
    ("研究准备", "RP / 研究题目简述"),
    ("研究准备", "科研 / 发表"),
    ("研究准备", "需参考已发表论文"),
    ("经历背景", "实习 / 工作 / 项目经验"),
    ("申请需求", "意向国家 / 地区"),
    ("申请需求", "具体意向院校"),
    ("申请需求", "院校筛选逻辑 / 名额分配"),
    ("申请需求", "排名偏好"),
    ("专业方向", "专业范围"),
    ("专业方向", "细分研究方向 / 关键词"),
    ("专业方向", "导师偏好"),
    ("排除项", "不接受学校"),
    ("排除项", "不接受专业"),
    ("排除项", "不接受研究方向"),
    ("排除项", "不接受院系部门"),
    ("排除项", "不接受地理位置"),
    ("交叉学科", "是否接受交叉学科"),
    ("交叉学科", "交叉学科限制"),
    ("导师要求", "近年发表要求"),
    ("参考导师", "参考导师主页链接"),
    ("参考导师", "是否可纳入"),
    ("避开要求", "需避开导师"),
    ("避开要求", "需避开院校"),
    ("奖学金需求", "奖学金要求"),
    ("特殊需求", "其他特殊需求"),
    ("沟通确认", "是否理解择导可调整"),
    ("内部业务信息", "沟通 / 协调专员"),
    ("内部业务信息", "择导轮次 / 类型"),
    ("内部业务信息", "择导个数"),
    ("内部业务信息", "DDL"),
    ("内部业务信息", "内部备注"),
)


def normalize_requirement_cell(value: Any) -> str:
    text = "" if value is None else str(value).strip()
    if text in {"/", "／", "N/A", "n/a", "NA", "na"}:
        return ""
    return text


def extract_single_line_field(block: str, labels: tuple[str, ...]) -> str:
    for line in block.splitlines():
        if line_contains_any_label(line, labels):
            return normalize_requirement_cell(text_after_colon(line))
    return ""


def split_school_major_score(value: str) -> tuple[str, str, str]:
    text = normalize_requirement_cell(value)
    if not text:
        return "", "", ""
    text = re.sub(r"^(?:专科|本科|硕士)[-：:]*", "", text).strip()
    parts = [part.strip() for part in re.split(r"[，,；;+/]+", text) if part.strip()]
    if len(parts) >= 3:
        return parts[0], parts[1], "，".join(parts[2:])
    if len(parts) == 2:
        return parts[0], parts[1], ""
    return text, "", ""


def extract_academic_background(block: str) -> dict[str, str]:
    undergraduate = extract_single_line_field(
        block,
        (
            "本科院校及专业",
            "本科院校 + 专业 + 成绩",
            "本科院校+专业+成绩",
            "本科院校",
        ),
    )
    undergraduate_score = extract_single_line_field(block, ("本科均分/等级", "本科成绩", "本科均分"))
    ug_school, ug_major, ug_score_from_line = split_school_major_score(undergraduate)
    master = extract_single_line_field(
        block,
        (
            "硕士院校及专业",
            "硕士院校 + 专业 + 成绩",
            "硕士院校+专业+成绩",
            "硕士院校",
        ),
    )
    master_score = extract_single_line_field(block, ("硕士均分/等级", "硕士成绩", "硕士均分"))
    master_school, master_major, master_score_from_line = split_school_major_score(master)
    return {
        "undergraduate_school": ug_school,
        "undergraduate_major": ug_major,
        "undergraduate_score": undergraduate_score or ug_score_from_line,
        "master_school": master_school,
        "master_major": master_major,
        "master_score": master_score or master_score_from_line,
    }


def extract_degree_level_display(block: str) -> str:
    explicit = extract_single_line_field(block, ("申请层级", "申请学位", "申请等级"))
    compact = re.sub(r"\s+", "", block)
    if explicit:
        return explicit.strip("/ ")
    if re.search(r"\bMPhil\b|研究型硕士|哲学硕士|/MPhil/", block, flags=re.IGNORECASE) or re.search(
        r"/MPhil/", compact, flags=re.IGNORECASE
    ):
        return "MPhil"
    if re.search(r"\bPhD\b|博士", block, flags=re.IGNORECASE):
        return "PhD"
    return "PhD（默认）"


def extract_research_preparation(block: str) -> dict[str, str]:
    rp = extract_single_line_field(block, ("是否有RP", "是否有 RP", "RP"))
    rp_summary = extract_single_line_field(block, ("RP题目", "RP简述", "研究题目"))
    if not rp_summary:
        match = re.search(r"RP题目\s*=\s*([^】\]\n]+)", block)
        if match:
            rp_summary = match.group(1).strip()
    publication = extract_single_line_field(block, ("是否有科研或发表", "是否有期刊发表", "科研 / 发表"))
    reference_papers = extract_single_line_field(block, ("是否需要参考已发表论文", "需要参考的已发表论文"))
    experience = extract_single_line_field(
        block,
        (
            "是否有相关实习或工作经验",
            "是否有需要参考的实习、工作经历",
            "相关实习或工作经验",
            "实习、工作经历",
            "项目经验",
        ),
    )
    return {
        "rp": rp,
        "rp_summary": rp_summary,
        "publication": publication,
        "reference_papers": reference_papers,
        "experience": experience,
    }


def extract_not_accept_detail(raw: str, labels: tuple[str, ...]) -> str:
    for line in raw.splitlines():
        if line_contains_any_label(line, labels):
            return normalize_requirement_cell(text_after_colon(line))
    return ""


def format_quota_logic(student: dict[str, Any]) -> str:
    quotas: list[str] = []
    hard_quotas = student.get("hard_quotas") if isinstance(student.get("hard_quotas"), dict) else {}
    for quota in hard_quotas.get("schools") or []:
        quotas.append(f"{quota.get('name')}：{quota.get('count')}")
    for quota in hard_quotas.get("regions") or []:
        quotas.append(f"{quota.get('name')}：{quota.get('count')}")
    for quota in hard_quotas.get("directions") or []:
        quotas.append(f"{quota.get('name')}：{quota.get('count')}")
    if hard_quotas.get("per_school"):
        quotas.append("每个目标学校筛导 1 位")
    return "；".join(str(quota) for quota in quotas if str(quota).strip())


def format_seeded_urls(urls: Any) -> str:
    if not isinstance(urls, list):
        return ""
    values = [str(item.get("url") if isinstance(item, dict) else item).strip() for item in urls]
    return "\n".join(unique_preserve_order([value for value in values if value]))


def format_avoidance(policy: Any, key: str) -> str:
    if not isinstance(policy, dict):
        return ""
    flag = bool(policy.get(key))
    names_key = "excluded_mentor_names" if key == "avoid_previous_mentors" else "excluded_school_names"
    names = [str(name).strip() for name in policy.get(names_key, []) if str(name).strip()]
    if flag and names:
        return "是：" + "、".join(unique_preserve_order(names))
    if flag:
        return "是，名单未提供"
    return "否"


def extract_special_requirement_value(special: str, hard_constraints: list[str]) -> str:
    if "scholarship_required" in hard_constraints:
        return special or "需要奖学金"
    if "奖学金" in special or "全奖" in special:
        return special
    return ""


def build_structured_requirement_table(student: dict[str, Any]) -> list[dict[str, str]]:
    background = student.get("academic_background") if isinstance(student.get("academic_background"), dict) else {}
    research = student.get("research_preparation") if isinstance(student.get("research_preparation"), dict) else {}
    business = student.get("business") if isinstance(student.get("business"), dict) else {}
    exclusion_policy = student.get("exclusion_policy") if isinstance(student.get("exclusion_policy"), dict) else {}
    not_accept = str(student.get("not_accepted") or "")
    special = str(student.get("special_requirements") or "")
    hard_constraints = [str(item) for item in student.get("hard_constraints", [])]
    seeded_urls = format_seeded_urls(student.get("user_seeded_mentors"))
    countries = str(student.get("countries_or_regions_text") or "")
    if not countries and isinstance(student.get("countries_or_regions"), list):
        countries = "、".join(str(item) for item in student["countries_or_regions"])

    values = {
        ("基本信息", "学生姓名"): str(student.get("student_name") or ""),
        ("基本信息", "申请层级"): str(student.get("degree_level_display") or student.get("degree_level") or "PhD（默认）"),
        ("基本信息", "申请入学年份"): str(student.get("entry_year") or ""),
        ("学术背景", "本科院校"): str(background.get("undergraduate_school") or ""),
        ("学术背景", "本科专业"): str(background.get("undergraduate_major") or ""),
        ("学术背景", "本科成绩"): str(background.get("undergraduate_score") or ""),
        ("学术背景", "硕士院校"): str(background.get("master_school") or ""),
        ("学术背景", "硕士专业"): str(background.get("master_major") or ""),
        ("学术背景", "硕士成绩"): str(background.get("master_score") or ""),
        ("语言情况", "语言能力"): str(student.get("language_ability") or ""),
        ("研究准备", "RP"): str(research.get("rp") or ""),
        ("研究准备", "RP / 研究题目简述"): str(research.get("rp_summary") or ""),
        ("研究准备", "科研 / 发表"): str(research.get("publication") or ""),
        ("研究准备", "需参考已发表论文"): str(research.get("reference_papers") or ""),
        ("经历背景", "实习 / 工作 / 项目经验"): str(research.get("experience") or ""),
        ("申请需求", "意向国家 / 地区"): countries,
        ("申请需求", "具体意向院校"): str(student.get("target_schools_text") or ""),
        ("申请需求", "院校筛选逻辑 / 名额分配"): str(student.get("school_selection_logic") or format_quota_logic(student)),
        ("申请需求", "排名偏好"): str(student.get("ranking_preference") or ""),
        ("专业方向", "专业范围"): str(student.get("research_directions") or ""),
        ("专业方向", "细分研究方向 / 关键词"): str(student.get("research_keywords") or ""),
        ("专业方向", "导师偏好"): str(student.get("mentor_preference") or ""),
        ("排除项", "不接受学校"): extract_not_accept_detail(not_accept, ("不接受的学校", "不接受学校")),
        ("排除项", "不接受专业"): extract_not_accept_detail(not_accept, ("不接受的专业", "不接受专业")),
        ("排除项", "不接受研究方向"): extract_not_accept_detail(not_accept, ("不接受的研究方向", "不接受研究方向")),
        ("排除项", "不接受院系部门"): extract_not_accept_detail(not_accept, ("不接受的院系部门", "不接受院系部门")),
        ("排除项", "不接受地理位置"): extract_not_accept_detail(not_accept, ("不接受的地理位置", "不接受地理位置")) or not_accept,
        ("交叉学科", "是否接受交叉学科"): str(student.get("interdisciplinary") or ""),
        ("交叉学科", "交叉学科限制"): str(student.get("interdisciplinary_limits") or ""),
        ("导师要求", "近年发表要求"): str(student.get("recent_publication_requirement") or ""),
        ("参考导师", "参考导师主页链接"): seeded_urls,
        ("参考导师", "是否可纳入"): "",
        ("避开要求", "需避开导师"): format_avoidance(exclusion_policy, "avoid_previous_mentors"),
        ("避开要求", "需避开院校"): str(student.get("avoid_schools_text") or format_avoidance(exclusion_policy, "avoid_previous_schools")),
        ("奖学金需求", "奖学金要求"): extract_special_requirement_value(special, hard_constraints),
        ("特殊需求", "其他特殊需求"): special,
        ("沟通确认", "是否理解择导可调整"): str(student.get("adjustment_acknowledgement") or ""),
        ("内部业务信息", "沟通 / 协调专员"): str(business.get("coordinator") or ""),
        ("内部业务信息", "择导轮次 / 类型"): str(business.get("selection_type") or ""),
        ("内部业务信息", "择导个数"): "" if student.get("target_count") is None else str(student.get("target_count")),
        ("内部业务信息", "DDL"): str(business.get("deadline") or ""),
        ("内部业务信息", "内部备注"): str(student.get("internal_notes") or ""),
    }
    return [
        {"module": module, "field": field, "value": normalize_requirement_cell(values.get((module, field), ""))}
        for module, field in STRUCTURED_REQUIREMENT_ROWS
    ]


def render_structured_requirement_markdown(student: dict[str, Any]) -> str:
    rows = student.get("structured_requirement_table")
    if not isinstance(rows, list):
        rows = build_structured_requirement_table(student)
    lines = [
        f"# {student.get('student_name') or student.get('case_id') or '学生'} 结构化需求表",
        "",
        "| 模块 | 字段 | 信息 |",
        "|---|---|---|",
    ]
    for row in rows:
        module = str(row.get("module") or "").replace("|", "\\|")
        field = str(row.get("field") or "").replace("|", "\\|")
        value = str(row.get("value") or "").replace("|", "\\|").replace("\n", "<br>")
        lines.append(f"| {module} | {field} | {value} |")
    lines.append("")
    return "\n".join(lines)


def parse_daily_batch_student(name: str, block: str, date: str) -> dict[str, Any]:
    entry = extract_daily_batch_field(block, ("申请入学年份", "申请年份"))
    countries_text = extract_daily_batch_field(block, ("意向国家/地区", "意向国家"))
    schools_text = extract_daily_batch_field(block, ("具体意向院校",))
    ranking = extract_daily_batch_field(block, ("有无院校排名偏好", "意向学校排名"))
    direction = extract_daily_batch_field(block, ("专业范围",))
    not_accept = extract_daily_batch_field(block, ("不接受",))
    interdisciplinary = extract_daily_batch_field(block, ("能否接受交叉",))
    special = extract_daily_batch_field(block, ("其他特殊需求", "是否有其他特殊需求"))
    reference_mentor_raw = extract_daily_batch_field(block, ("参考导师主页链接", "参考导师"))
    recent_publication_requirement = extract_daily_batch_field(block, ("是否接受导师5年内", "导师5年内"))
    adjustment_acknowledgement = extract_daily_batch_field(block, ("是否理解根据实际情况", "是否理解"))
    language_ability = extract_single_line_field(block, ("语言能力", "雅思", "托福", "GRE"))
    academic_background = extract_academic_background(block)
    research_preparation = extract_research_preparation(block)
    degree_level_display = extract_degree_level_display(block)
    school_quotas = parse_named_quotas(schools_text, SCHOOL_ALIASES)
    region_quotas = parse_named_quotas(countries_text, REGION_ALIASES)
    direction_quotas = parse_direction_quotas(direction)
    hard_constraints, soft_constraints, special_notes = extract_constraints(block, interdisciplinary, special, not_accept)
    interdisciplinary_review = assess_interdisciplinary_review(
        block,
        interdisciplinary,
        direction,
        not_accept,
        special,
        hard_constraints,
        soft_constraints,
    )
    if interdisciplinary_review["status"] == "review_required":
        soft_constraints = unique_preserve_order([*soft_constraints, "complex_interdisciplinary_review"])
    risks = extract_blacklist_risks(block)
    if interdisciplinary_review["status"] == "review_required":
        risks.append(
            {
                "code": "complex_interdisciplinary_review_required",
                "message": "复杂交叉学科需求需要确认主学科锚点、院系边界，并在候选导师后复评匹配度。",
            }
        )
    target_count = extract_target_count(block, school_quotas, region_quotas)
    selection_round = extract_selection_round(block)
    hard_quotas = {
        "schools": school_quotas,
        "regions": region_quotas,
        "directions": direction_quotas,
        "per_school": bool(re.search(r"每(?:个)?学校\s*筛?导?\s*1\s*位|每校\s*1\s*位", block)),
    }
    raw_hash = hashlib.sha1(block.encode("utf-8")).hexdigest()[:8]
    student = {
        "student_name": name,
        "case_id": safe_path_segment(f"{name}-{date}-{raw_hash}"),
        "entry_year": normalize_entry_year(entry),
        "degree_level": "PhD",
        "degree_level_display": degree_level_display,
        "academic_background": academic_background,
        "language_ability": language_ability,
        "research_preparation": research_preparation,
        "countries_or_regions": split_regions(countries_text),
        "countries_or_regions_text": countries_text,
        "target_schools_text": schools_text,
        "school_selection_logic": format_quota_logic({"hard_quotas": hard_quotas}),
        "ranking_preference": ranking,
        "research_directions": direction,
        "not_accepted": not_accept,
        "interdisciplinary": interdisciplinary,
        "special_requirements": special,
        "recent_publication_requirement": recent_publication_requirement,
        "reference_mentor_raw": reference_mentor_raw,
        "adjustment_acknowledgement": adjustment_acknowledgement,
        "target_count": target_count,
        "selection_round": selection_round,
        "exclusion_policy": extract_round_exclusion_policy(block, selection_round),
        "hard_quotas": hard_quotas,
        "hard_constraints": hard_constraints,
        "soft_constraints": soft_constraints,
        "interdisciplinary_review": interdisciplinary_review,
        "special_notes": special_notes,
        "user_seeded_mentors": extract_urls(block),
        "business": extract_business_info(block, date),
        "risks": risks,
        "raw_text": block,
    }
    student["structured_requirement_table"] = build_structured_requirement_table(student)
    return student


def parse_daily_batch_text(text: str, date: str) -> dict[str, Any]:
    normalized = normalize_daily_batch_text(text)
    student_blocks = split_daily_batch_students(normalized)
    students = [parse_daily_batch_student(name, block, date) for name, block in student_blocks]
    declared_count = extract_declared_student_count(normalized)
    warnings: list[dict[str, Any]] = []
    if declared_count is not None and declared_count != len(students):
        warnings.append(
            {
                "code": "declared_count_mismatch",
                "message": f"文档声明 {declared_count} 个需求，实际解析到 {len(students)} 个学生。",
                "declared": declared_count,
                "parsed": len(students),
            }
        )
    return {
        "batch_id": date,
        "date": date,
        "generated_at": utc_now(),
        "declared_student_count": declared_count,
        "parsed_student_count": len(students),
        "warnings": warnings,
        "students": students,
    }


def extract_docx_text(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        raw = archive.read("word/document.xml")
    root = ElementTree.fromstring(raw)
    paragraphs: list[str] = []
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    for paragraph in root.iter(f"{namespace}p"):
        parts = [node.text or "" for node in paragraph.iter(f"{namespace}t")]
        paragraphs.append("".join(parts))
    return "\n".join(paragraphs)


def parse_daily_batch_input(input_path: Path, date: str) -> dict[str, Any]:
    suffix = input_path.suffix.lower()
    if suffix == ".docx":
        text = extract_docx_text(input_path)
    else:
        text = input_path.read_text(encoding="utf-8-sig")
    return parse_daily_batch_text(text, date)


def default_daily_run_root(date: str) -> Path:
    return Path("daily_runs") / date


def daily_case_dir(cases_root: Path, student: dict[str, Any]) -> Path:
    student_segment = safe_path_segment(student.get("student_name") or student.get("case_id") or "student")
    selection_round = student.get("selection_round")
    round_segment = "未标明轮次"
    if isinstance(selection_round, dict):
        round_segment = safe_path_segment(selection_round.get("round_label") or round_segment)
    return cases_root / student_segment / round_segment / "择导结果"


def daily_case_final_workbook_name(student: dict[str, Any]) -> str:
    return "择导结果.xlsx"


def write_case_requirement_artifacts(case_dir: Path, student: dict[str, Any]) -> None:
    case_dir.mkdir(parents=True, exist_ok=True)
    (case_dir / "stages").mkdir(parents=True, exist_ok=True)
    raw_brief = case_dir / "raw_brief.txt"
    if not raw_brief.exists():
        raw_brief.write_text(str(student.get("raw_text") or ""), encoding="utf-8-sig")
    if not isinstance(student.get("structured_requirement_table"), list):
        student = {**student, "structured_requirement_table": build_structured_requirement_table(student)}
    write_json(case_dir / "batch_requirement.json", student)
    write_json(
        case_dir / "structured_requirement_table.json",
        {
            "student_name": student.get("student_name"),
            "case_id": student.get("case_id"),
            "rows": student.get("structured_requirement_table") or [],
        },
    )
    (case_dir / "structured_requirement_table.md").write_text(
        render_structured_requirement_markdown(student),
        encoding="utf-8-sig",
    )


def resolve_student_stage_path(student: dict[str, Any], case_dir: Path) -> Path | None:
    explicit = student.get("stage_output")
    if explicit:
        path = Path(str(explicit))
        if path.exists():
            return path
    for relative in ("stages/human_review.json", "stages/workbook.json", "stages/candidate_pool.json"):
        path = case_dir / relative
        if path.exists():
            return path
    return None


def mentor_name_from_cell(value: Any) -> str:
    text = str(value or "")
    for line in text.splitlines():
        if "导师姓名" not in line:
            continue
        _, _, right = line.partition("：")
        if not right:
            _, _, right = line.partition(":")
        return right.strip()
    return ""


def extract_mentor_names_from_workbook(workbook_path: Path) -> list[str]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("openpyxl is required for previous-round mentor exclusion") from exc

    wb = load_workbook(workbook_path, read_only=False, data_only=False)
    try:
        ws = wb[wb.sheetnames[0]]
        rows = workbook_data_rows_from_sheet(ws)
    finally:
        wb.close()
    mentor_column = CANONICAL_COLUMNS.index("导师研究方向（论文）")
    names = [mentor_name_from_cell(row[mentor_column]) for row in rows]
    return unique_preserve_order([name for name in names if name])


def collect_previous_round_exclusions(cases_root: Path, student: dict[str, Any]) -> dict[str, Any]:
    policy = dict(student.get("exclusion_policy") or {})
    rounds = [int(value) for value in policy.get("mentor_rounds_to_avoid") or [] if str(value).isdigit()]
    if not policy.get("avoid_previous_mentors") or not rounds:
        return {**student, "exclusion_policy": policy}
    student_segment = safe_path_segment(student.get("student_name") or student.get("case_id") or "student")
    excluded_names: list[str] = list(policy.get("excluded_mentor_names") or [])
    sources: list[str] = list(policy.get("excluded_result_sources") or [])
    missing_dirs: list[str] = list(policy.get("missing_round_result_dirs") or [])
    for round_number in rounds:
        result_dir = cases_root / student_segment / safe_path_segment(round_label(round_number)) / "择导结果"
        if not result_dir.exists():
            missing_dirs.append(str(result_dir))
            continue
        workbooks = [
            path
            for path in sorted(result_dir.glob("*.xlsx"))
            if not path.name.startswith("~$") and "preview" not in path.name.lower()
        ]
        if not workbooks:
            missing_dirs.append(str(result_dir))
            continue
        for workbook_path in workbooks:
            try:
                names = extract_mentor_names_from_workbook(workbook_path)
            except (OSError, ValueError, RuntimeError) as exc:
                missing_dirs.append(f"{workbook_path}: {exc}")
                continue
            excluded_names.extend(names)
            sources.append(str(workbook_path))
    policy.update(
        {
            "excluded_mentor_names": unique_preserve_order(excluded_names),
            "excluded_result_sources": unique_preserve_order(sources),
            "missing_round_result_dirs": unique_preserve_order(missing_dirs),
        }
    )
    return {**student, "exclusion_policy": policy}


def selected_stage_mentor_names(stage: StageOutput) -> list[str]:
    names: list[str] = []
    candidate_review_rows = stage.outputs.get("candidate_review_rows")
    if isinstance(candidate_review_rows, list):
        for row in candidate_review_rows:
            if not isinstance(row, dict):
                continue
            checked = row.get("human_review_checked")
            if checked is None:
                checked = row.get("review_decision") == "selected"
            if checked is True:
                names.append(str(row.get("mentor_name") or "").strip())
    workbook_rows = stage.outputs.get("workbook_rows")
    if isinstance(workbook_rows, list):
        for row in workbook_rows:
            if isinstance(row, dict):
                names.append(str(row.get("mentor_name") or "").strip())
    return unique_preserve_order([name for name in names if name])


def reused_excluded_mentor_names(stage: StageOutput, excluded_mentor_names: list[str]) -> list[str]:
    excluded_keys = {normalized_candidate_key(name) for name in excluded_mentor_names}
    return [
        name
        for name in selected_stage_mentor_names(stage)
        if normalized_candidate_key(name) in excluded_keys
    ]


def write_placeholder_human_review(case_dir: Path, student: dict[str, Any], message: str) -> Path:
    path = case_dir / "human-review.html"
    content = f"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<title>{html.escape(str(student.get("student_name") or ""))} - human review</title>
<body>
<h1>{html.escape(str(student.get("student_name") or ""))} human-review.html</h1>
<p>{html.escape(message)}</p>
<p>该学生不会阻塞批量运行；请补齐候选导师 stage 后重新运行本 case 或本批次。</p>
</body>
</html>
"""
    path.write_text(content, encoding="utf-8-sig")
    return path


def process_daily_batch_student(student: dict[str, Any], cases_root: Path, auto_final_timeout: int) -> dict[str, Any]:
    student = collect_previous_round_exclusions(cases_root, student)
    case_id = str(student.get("case_id") or safe_path_segment(student.get("student_name") or "student"))
    case_dir = daily_case_dir(cases_root, student)
    write_case_requirement_artifacts(case_dir, student)
    stage_path = resolve_student_stage_path(student, case_dir)
    base_result: dict[str, Any] = {
        "student_name": student.get("student_name"),
        "case_id": case_id,
        "case_dir": str(case_dir),
        "target_count": student.get("target_count"),
        "round_label": (student.get("selection_round") or {}).get("round_label")
        if isinstance(student.get("selection_round"), dict)
        else None,
    }
    if stage_path is None:
        html_path = write_placeholder_human_review(case_dir, student, "尚未生成可最终化的 human_review stage。")
        return {
            **base_result,
            "status": "needs_attention",
            "human_review_html": str(html_path),
            "attention": {
                "code": "stage_output_missing",
                "message": "该学生需求已入批量队列，但尚未有 workbook_rows/candidate_review_rows stage 可直接生成最终 Excel。",
            },
        }
    try:
        stage = load_stage(stage_path)
        stage_copy = case_dir / "stages" / "human_review.json"
        write_json(stage_copy, stage.model_dump(mode="json"))
        exclusion_policy = student.get("exclusion_policy") if isinstance(student.get("exclusion_policy"), dict) else {}
        reused = reused_excluded_mentor_names(
            stage,
            [str(name) for name in exclusion_policy.get("excluded_mentor_names", [])],
        )
        if reused:
            html_path = write_placeholder_human_review(
                case_dir,
                student,
                "当前候选包含需要避开的历史轮次导师：" + "、".join(reused),
            )
            return {
                **base_result,
                "status": "needs_attention",
                "stage_output": str(stage_copy),
                "human_review_html": str(html_path),
                "attention": {
                    "code": "excluded_previous_round_mentor_reused",
                    "message": "当前候选包含需要避开的历史轮次导师：" + "、".join(reused),
                    "mentor_names": reused,
                },
            }
        validate_finalization_ready(stage)
        html_path = case_dir / "human-review.html"
        html_path.write_text(render_human_review_html(stage), encoding="utf-8-sig")
        confirmed_json = case_dir / "stages" / "workbook.confirmed.json"
        final_workbook = case_dir / daily_case_final_workbook_name(student)
        build_final_workbook_from_human_review(
            stage_copy,
            None,
            confirmed_json,
            final_workbook,
            default_approved_after_timeout=auto_final_timeout,
        )
        return {
            **base_result,
            "status": "completed",
            "stage_output": str(stage_copy),
            "human_review_html": str(html_path),
            "confirmed_json": str(confirmed_json),
            "final_workbook": str(final_workbook),
            "validation": [
                "validate-finalization-ready",
                "build-final-workbook-from-human-review --default-approved-after-timeout",
            ],
        }
    except Exception as exc:
        html_path = write_placeholder_human_review(case_dir, student, str(exc))
        return {
            **base_result,
            "status": "needs_attention",
            "human_review_html": str(html_path),
            "attention": {"code": "finalization_not_ready", "message": str(exc)},
        }


def daily_batch_preflight() -> dict[str, Any]:
    result: dict[str, Any] = {
        "generated_at": utc_now(),
        "plugins": check_required_plugins(),
    }
    index_path = default_mentor_management_root() / "_index.json"
    result["mentor_management_index"] = str(index_path)
    result["mentor_management_index_exists"] = index_path.exists()
    if not index_path.exists():
        try:
            manifest = build_mentor_management()
            result["mentor_management_built"] = True
            result["mentor_management_totals"] = manifest.get("totals", {})
        except Exception as exc:
            result["mentor_management_built"] = False
            result["mentor_management_warning"] = str(exc)
    return result


def write_daily_batch_index(daily_root: Path, summary: dict[str, Any]) -> Path:
    rows = []
    for item in summary.get("cases", []):
        status = html.escape(str(item.get("status") or ""))
        name = html.escape(str(item.get("student_name") or ""))
        round_text = html.escape(str(item.get("round_label") or "未标明轮次"))
        result_dir = item.get("case_dir")
        final_path = item.get("final_workbook")
        review_path = item.get("human_review_html")
        attention = item.get("attention") or {}
        rows.append(
            "<tr>"
            f"<td>{name}</td>"
            f"<td>{round_text}</td>"
            f"<td>{status}</td>"
            f"<td>{html_link(result_dir, '择导结果') if result_dir else ''}</td>"
            f"<td>{html_link(final_path, 'Excel') if final_path else ''}</td>"
            f"<td>{html_link(review_path, 'human-review.html') if review_path else ''}</td>"
            f"<td>{html.escape(str(attention.get('message') or ''))}</td>"
            "</tr>"
        )
    warning_items = "".join(
        f"<li>{html.escape(str(warning.get('message') or warning))}</li>"
        for warning in summary.get("warnings", [])
    )
    content = f"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<title>每日批量择导 {html.escape(str(summary.get('date') or ''))}</title>
<style>
body{{font-family:Arial,'Microsoft YaHei',sans-serif;margin:24px;line-height:1.5;color:#1f2933}}
table{{border-collapse:collapse;width:100%;table-layout:fixed}}
th,td{{border:1px solid #d9dee7;padding:8px;vertical-align:top;word-break:break-word}}
th{{background:#f3f5f8;text-align:left}}
.counts{{margin:12px 0;color:#4b5563}}
</style>
<body>
<h1>每日批量择导 {html.escape(str(summary.get('date') or ''))}</h1>
<div class="counts">completed: {summary.get('completed_count', 0)} | needs_attention: {summary.get('needs_attention_count', 0)}</div>
<ul>{warning_items}</ul>
<table>
<thead><tr><th>学生</th><th>轮次</th><th>状态</th><th>结果目录</th><th>最终表格</th><th>人审页</th><th>待关注事项</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table>
</body>
</html>
"""
    path = daily_root / "index.html"
    path.write_text(content, encoding="utf-8-sig")
    return path


def html_link(path_value: Any, label: str) -> str:
    if not path_value:
        return ""
    path = str(path_value)
    return f'<a href="{html.escape(path)}">{html.escape(label)}</a>'


def run_daily_batch(
    batch_json: Path,
    cases_root: Path,
    concurrency: int = 1,
    auto_final_timeout: int = 120,
    preflight: bool = True,
) -> dict[str, Any]:
    batch = read_json(batch_json)
    daily_root = batch_json.parent
    daily_root.mkdir(parents=True, exist_ok=True)
    students = [student for student in batch.get("students", []) if isinstance(student, dict)]
    max_workers = max(1, min(int(concurrency or 1), max(1, len(students))))
    results_by_index: dict[int, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(process_daily_batch_student, student, cases_root, auto_final_timeout): index
            for index, student in enumerate(students)
        }
        for future in as_completed(futures):
            index = futures[future]
            try:
                results_by_index[index] = future.result()
            except Exception as exc:
                student = students[index]
                results_by_index[index] = {
                    "student_name": student.get("student_name"),
                    "case_id": student.get("case_id"),
                    "status": "needs_attention",
                    "attention": {"code": "unexpected_case_error", "message": str(exc)},
                }
    case_results = [results_by_index[index] for index in range(len(students))]
    summary = {
        "batch_id": batch.get("batch_id"),
        "date": batch.get("date"),
        "generated_at": utc_now(),
        "batch_json": str(batch_json),
        "cases_root": str(cases_root),
        "concurrency": max_workers,
        "execution_strategy": {
            "heavy_case_concurrency": max_workers,
            "lightweight_pipeline": "requirements_are_preparsed_before_heavy_selection",
            "policy": "only lightweight requirement analysis and case bookkeeping may overlap; mentor recall, official verification, human review finalization stay serial by default",
        },
        "auto_final_timeout": auto_final_timeout,
        "preflight": daily_batch_preflight() if preflight else {"skipped": True},
        "declared_student_count": batch.get("declared_student_count"),
        "parsed_student_count": batch.get("parsed_student_count", len(students)),
        "warnings": batch.get("warnings", []),
        "cases": case_results,
    }
    summary["completed_count"] = sum(1 for item in case_results if item.get("status") == "completed")
    summary["needs_attention_count"] = sum(1 for item in case_results if item.get("status") == "needs_attention")
    index_path = write_daily_batch_index(daily_root, summary)
    summary["index_html"] = str(index_path)
    write_json(daily_root / "summary.json", summary)
    return summary


def init_case(case_id: str, brief_file: Path, cases_root: Path) -> Path:
    case_dir = cases_root / case_id
    case_dir.mkdir(parents=True, exist_ok=True)
    raw_brief_path = case_dir / "raw_brief.txt"
    shutil.copyfile(brief_file, raw_brief_path)
    manifest = CaseManifest(
        case_id=case_id,
        current_state="initialized",
        retry_count=0,
        artifacts={"raw_brief": str(raw_brief_path)},
        history=[{"state": "initialized", "at": utc_now(), "note": "case initialized"}],
    )
    manifest_path = case_dir / "case_manifest.json"
    write_json(manifest_path, manifest.model_dump(mode="json"))
    return manifest_path


def advance_manifest(manifest_path: Path, new_state: str, note: str) -> CaseManifest:
    manifest = load_manifest(manifest_path)
    allowed = TRANSITIONS.get(manifest.current_state, set())
    if new_state not in allowed:
        raise ValueError(f"invalid transition: {manifest.current_state} -> {new_state}")
    if manifest.current_state == "waiting_requirement_confirmation" and new_state == "candidate_selection":
        confirmation = manifest.artifacts.get("requirement_confirmation")
        if not isinstance(confirmation, dict) or confirmation.get("confirmed") is not True:
            raise ValueError("requirement confirmation is required before candidate selection")
    if manifest.current_state == "human_review" and new_state == "workbook_generation":
        approval = manifest.artifacts.get("human_review")
        if not isinstance(approval, dict) or approval.get("approved") is not True:
            raise ValueError("human review approval is required before workbook generation")
    retry_count = manifest.retry_count
    if new_state == "candidate_selection_retry":
        retry_count += 1
        if retry_count > 2:
            raise ValueError("candidate selection retry limit exceeded")
    updated = manifest.model_copy(
        update={
            "current_state": new_state,
            "retry_count": retry_count,
            "history": [
                *manifest.history,
                {"state": new_state, "at": utc_now(), "note": note},
            ],
        }
    )
    write_json(manifest_path, updated.model_dump(mode="json"))
    return updated


def autonomous_mode_enabled(manifest: CaseManifest) -> bool:
    mode = manifest.artifacts.get("autonomous_mode")
    return (
        isinstance(mode, dict)
        and mode.get("enabled") is True
        and mode.get("actor") == "ai_autonomous"
        and mode.get("requires_human_confirmation") is False
    )


def ensure_gate_actor_allowed(manifest: CaseManifest, actor: DecisionActor) -> None:
    if actor == "ai_autonomous" and not autonomous_mode_enabled(manifest):
        raise ValueError("ai_autonomous gate decisions require autonomous mode to be enabled first")


def enable_autonomous_mode(manifest_path: Path, note: str) -> CaseManifest:
    manifest = load_manifest(manifest_path)
    now = utc_now()
    artifacts = {
        **manifest.artifacts,
        "autonomous_mode": {
            "enabled": True,
            "actor": "ai_autonomous",
            "command": "autonomous-mentor-selection",
            "requires_human_confirmation": False,
            "at": now,
            "note": note,
        },
    }
    updated = manifest.model_copy(
        update={
            "artifacts": artifacts,
            "history": [
                *manifest.history,
                {
                    "state": manifest.current_state,
                    "event": "autonomous_mode_enabled",
                    "at": now,
                    "note": note,
                },
            ],
        }
    )
    write_json(manifest_path, updated.model_dump(mode="json"))
    return updated


def confirm_requirements(manifest_path: Path, note: str, actor: DecisionActor = "human") -> CaseManifest:
    manifest = load_manifest(manifest_path)
    if manifest.current_state != "waiting_requirement_confirmation":
        raise ValueError("requirements can only be confirmed from waiting_requirement_confirmation")
    ensure_gate_actor_allowed(manifest, actor)
    artifacts = {
        **manifest.artifacts,
        "requirement_confirmation": {"confirmed": True, "actor": actor, "at": utc_now(), "note": note},
    }
    updated = manifest.model_copy(update={"artifacts": artifacts})
    write_json(manifest_path, updated.model_dump(mode="json"))
    return updated


def approve_human_review(
    manifest_path: Path,
    confirmed_json: Path,
    note: str,
    actor: DecisionActor = "human",
) -> CaseManifest:
    manifest = load_manifest(manifest_path)
    if manifest.current_state != "human_review":
        raise ValueError("human review can only be approved from human_review")
    ensure_gate_actor_allowed(manifest, actor)
    if not confirmed_json.exists():
        raise ValueError(f"confirmed JSON does not exist: {confirmed_json}")
    artifacts = {
        **manifest.artifacts,
        "human_review": {
            "approved": True,
            "actor": actor,
            "at": utc_now(),
            "note": note,
            "confirmed_json": str(confirmed_json),
        },
    }
    updated = manifest.model_copy(update={"artifacts": artifacts})
    write_json(manifest_path, updated.model_dump(mode="json"))
    return updated


def markdown_table_cell(value: Any) -> str:
    return str(value).replace("|", "&#124;").replace("\n", "<br>")


def candidate_decision_label(decision: Any) -> str:
    return {
        "selected": "入选",
        "deferred": "次级候选",
        "rejected": "直接拒绝",
        "needs_research": "待深查",
    }.get(str(decision), str(decision or ""))


def candidate_fit_label(fit_level: Any) -> str:
    return {
        "high": "高",
        "medium": "中",
        "low": "低",
        "unknown": "待定",
    }.get(str(fit_level), str(fit_level or ""))


def candidate_source_label(source: Any, seeded_by_user: Any = False) -> str:
    if seeded_by_user:
        return "用户指定"
    return {
        "source_workbook": "总表召回待官网核验",
        "official_surface": "官网",
        "mixed": "总表召回+官网核验",
        "user_seeded": "用户指定",
    }.get(str(source), str(source or ""))


def candidate_human_status_label(row: dict[str, Any]) -> str:
    status = str(row.get("human_review_status") or "").strip()
    if status == "approved":
        return "人审通过"
    if status == "human_rejected":
        return "人审拒绝"
    return "待人审"


def candidate_human_reason(row: dict[str, Any]) -> str:
    reason = str(row.get("human_rejection_reason") or "").strip()
    if reason:
        return reason
    if row.get("human_review_status") == "human_rejected":
        return "人审未勾选，未填写具体拒绝理由"
    return ""


CANDIDATE_DECISION_ORDER = {
    "selected": 0,
    "deferred": 1,
    "rejected": 2,
    "needs_research": 3,
}
UNKNOWN_SCHOOL_LABEL = "未标明学校"


def candidate_school_label(row: dict[str, Any]) -> str:
    school = bilingual_label(row.get("school_name_zh"), row.get("school_name_en"), row.get("school"))
    return school or UNKNOWN_SCHOOL_LABEL


def candidate_checkbox_mark(row: dict[str, Any]) -> str:
    checked = row.get("human_review_checked")
    if checked is None:
        checked = row.get("review_decision") == "selected"
    return "- [x]" if checked is True else "- [ ]"


def candidate_is_human_checked(row: dict[str, Any]) -> bool:
    checked = row.get("human_review_checked")
    if checked is None:
        return row.get("review_decision") == "selected"
    return checked is True


def row_candidate_id(row: dict[str, Any]) -> str:
    return str(row.get("candidate_id") or "").strip()


def grouped_candidate_review_rows(rows: list[Any]) -> list[tuple[str, list[dict[str, Any]]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    unknown_rows: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        school = candidate_school_label(row)
        if school == UNKNOWN_SCHOOL_LABEL:
            unknown_rows.append(row)
            continue
        groups.setdefault(school, []).append(row)
    if unknown_rows:
        groups[UNKNOWN_SCHOOL_LABEL] = unknown_rows
    return list(groups.items())


def sorted_candidate_review_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    indexed_rows = list(enumerate(rows))
    indexed_rows.sort(
        key=lambda item: (
            CANDIDATE_DECISION_ORDER.get(str(item[1].get("review_decision")), 99),
            item[0],
        )
    )
    return [row for _, row in indexed_rows]


def candidate_evidence_links(row: dict[str, Any], evidence_by_field: dict[str, EvidenceItem]) -> str:
    fields = unique_preserve_order(
        [str(field) for field in (row.get("selection_evidence_fields") or []) + (row.get("evidence_fields") or [])]
    )
    urls: list[str] = []
    has_local_source = False
    for field in fields:
        item = evidence_by_field.get(field)
        if not item:
            continue
        source_url = str(item.source_url)
        if source_url.startswith(("http://", "https://")):
            urls.append(source_url)
        elif source_url.startswith("file://"):
            has_local_source = True
    links = [
        f"[证据{index}]({url})<br>{url}"
        for index, url in enumerate(unique_preserve_order(urls), 1)
    ]
    if has_local_source:
        links.append("本地总表记录")
    return "<br>".join(links)


def candidate_evidence_html_links(row: dict[str, Any], evidence_by_field: dict[str, EvidenceItem]) -> str:
    fields = unique_preserve_order(
        [str(field) for field in (row.get("selection_evidence_fields") or []) + (row.get("evidence_fields") or [])]
    )
    urls: list[str] = []
    has_local_source = False
    for field in fields:
        item = evidence_by_field.get(field)
        if not item:
            continue
        source_url = str(item.source_url)
        if source_url.startswith(("http://", "https://")):
            urls.append(source_url)
        elif source_url.startswith("file://"):
            has_local_source = True
    links = [
        (
            f"<a href=\"{html_attr(url)}\" target=\"_blank\" rel=\"noreferrer\">证据{index}</a>"
            f"<br>{html.escape(url)}"
        )
        for index, url in enumerate(unique_preserve_order(urls), 1)
    ]
    if has_local_source:
        links.append("本地总表记录")
    return "<br>".join(links)


def render_human_review(stage: StageOutput) -> str:
    lines = [f"# Candidate Review Rows: {stage.case_id}", ""]
    candidate_review_rows = stage.outputs.get("candidate_review_rows") or []
    if not isinstance(candidate_review_rows, list) or not candidate_review_rows:
        lines.append("无 Candidate Review Rows。")
        return "\n".join(lines)

    evidence_by_field = {item.field: item for item in stage.evidence}
    for school, school_rows in grouped_candidate_review_rows(candidate_review_rows):
        lines.extend(
            [
                f"## {school}",
                "",
                "| Review | Human Status | Type | Mentor | Homepage | Fit | Matched Terms | Reason | Human Reason | Evidence | Source |",
                "|---|---|---|---|---|---|---|---|---|---|---|",
            ]
        )
        for row in sorted_candidate_review_rows(school_rows):
            homepage_url = str(row.get("mentor_homepage_url", ""))
            homepage = f"[导师主页]({homepage_url})<br>{homepage_url}" if homepage_url else ""
            reason = row.get("selection_reason") if row.get("review_decision") == "selected" else row.get("non_selection_reason")
            values = [
                candidate_checkbox_mark(row),
                candidate_human_status_label(row),
                candidate_decision_label(row.get("review_decision")),
                row.get("mentor_name", ""),
                homepage,
                candidate_fit_label(row.get("fit_level")),
                ", ".join(str(term) for term in row.get("matched_user_terms") or []),
                reason or "",
                candidate_human_reason(row),
                candidate_evidence_links(row, evidence_by_field),
                candidate_source_label(row.get("candidate_source"), row.get("seeded_by_user")),
            ]
            lines.append("| " + " | ".join(markdown_table_cell(value) for value in values) + " |")
        lines.append("")
    return "\n".join(lines)


def html_attr(value: Any) -> str:
    return html.escape(str(value or ""), quote=True)


def render_human_review_html(stage: StageOutput) -> str:
    candidate_review_rows = stage.outputs.get("candidate_review_rows") or []
    evidence_by_field = {item.field: item for item in stage.evidence}
    row_sections: list[str] = []
    for school, school_rows in grouped_candidate_review_rows(candidate_review_rows):
        body_rows: list[str] = []
        for row in sorted_candidate_review_rows(school_rows):
            candidate_id = row_candidate_id(row)
            checked = " checked" if candidate_is_human_checked(row) else ""
            homepage_url = str(row.get("mentor_homepage_url", ""))
            reason = row.get("selection_reason") if row.get("review_decision") == "selected" else row.get("non_selection_reason")
            human_reason = candidate_human_reason(row)
            body_rows.append(
                "<tr>"
                f"<td><input type=\"checkbox\" data-candidate-id=\"{html_attr(candidate_id)}\"{checked}></td>"
                f"<td>{html.escape(candidate_human_status_label(row))}</td>"
                f"<td>{html.escape(candidate_decision_label(row.get('review_decision')))}</td>"
                f"<td>{html.escape(str(row.get('mentor_name') or ''))}</td>"
                f"<td><a href=\"{html_attr(homepage_url)}\" target=\"_blank\" rel=\"noreferrer\">导师主页</a>"
                f"<br>{html.escape(homepage_url)}</td>"
                f"<td>{html.escape(candidate_fit_label(row.get('fit_level')))}</td>"
                f"<td>{html.escape(', '.join(str(term) for term in row.get('matched_user_terms') or []))}</td>"
                f"<td>{html.escape(str(reason or ''))}</td>"
                "<td>"
                f"<textarea class=\"row-note\" data-review-note-candidate-id=\"{html_attr(candidate_id)}\" "
                "placeholder=\"人审拒绝理由（可选）\">"
                f"{html.escape(str(row.get('human_rejection_reason') or ''))}</textarea>"
                f"<div class=\"human-reason-preview\">{html.escape(human_reason)}</div>"
                "</td>"
                f"<td>{candidate_evidence_html_links(row, evidence_by_field)}</td>"
                f"<td>{html.escape(candidate_source_label(row.get('candidate_source'), row.get('seeded_by_user')))}</td>"
                "</tr>"
            )
        row_sections.append(
            f"<section><h2>{html.escape(school)}</h2>"
            "<table><thead><tr>"
            "<th>Review</th><th>Human Status</th><th>Type</th><th>Mentor</th><th>Homepage</th><th>Fit</th>"
            "<th>Matched Terms</th><th>Reason</th><th>Human Reason</th><th>Evidence</th><th>Source</th>"
            "</tr></thead><tbody>"
            + "".join(body_rows)
            + "</tbody></table></section>"
        )

    submission_seed = json.dumps(
        {
            "case_id": stage.case_id,
            "checked_candidate_ids": [],
            "research_route_adjustment": "",
            "candidate_review_notes": {},
            "submitted_by": "human",
        },
        ensure_ascii=False,
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>Candidate Review Rows: {html.escape(stage.case_id)}</title>
  <style>
    body {{ font-family: Arial, "Microsoft YaHei", sans-serif; margin: 24px; color: #111827; }}
    table {{ border-collapse: collapse; width: 100%; margin: 12px 0 28px; table-layout: fixed; }}
    th, td {{ border: 1px solid #e5e7eb; padding: 8px; vertical-align: top; font-size: 13px; overflow-wrap: anywhere; }}
    th {{ background: #f3f4f6; text-align: left; }}
    td:nth-child(1), th:nth-child(1) {{ width: 56px; text-align: center; }}
    td:nth-child(2), th:nth-child(2) {{ width: 78px; }}
    td:nth-child(3), th:nth-child(3) {{ width: 72px; }}
    td:nth-child(5), th:nth-child(5) {{ width: 84px; }}
    td:nth-child(6), th:nth-child(6) {{ width: 48px; }}
    textarea {{ width: 100%; min-height: 110px; padding: 10px; border: 1px solid #d1d5db; border-radius: 6px; }}
    textarea.row-note {{ min-height: 58px; padding: 6px; font-size: 12px; }}
    .human-reason-preview {{ margin-top: 6px; color: #6b7280; font-size: 12px; }}
    button {{ margin-top: 12px; padding: 9px 14px; border: 0; border-radius: 6px; background: #2563eb; color: white; font-weight: 600; cursor: pointer; }}
    #submissionStatus {{ margin-top: 10px; color: #374151; font-size: 13px; }}
    pre {{ white-space: pre-wrap; background: #f9fafb; border: 1px solid #e5e7eb; padding: 12px; border-radius: 6px; }}
  </style>
</head>
<body>
  <h1>Candidate Review Rows: {html.escape(stage.case_id)}</h1>
  {''.join(row_sections) if row_sections else '<p>无 Candidate Review Rows。</p>'}
  <section>
    <h2>人审提交</h2>
    <label for="researchRouteAdjustment">重新搜索路线 / 人审备注</label>
    <textarea id="researchRouteAdjustment" placeholder="例如：澳门地区数量不足，补充搜索教育学院 full-time faculty 与研究生导师列表。"></textarea>
    <br>
    <button type="button" id="submitHumanReview" onclick="submitHumanReview()">提交人审结果</button>
    <p id="submissionStatus">提示：通过 localhost review server 打开时可直接写回 JSON；file:// 静态预览会显示并下载 submission JSON。</p>
    <pre id="submissionPreview">{html.escape(submission_seed)}</pre>
  </section>
  <script>
    const humanReviewAutoSubmitSeconds = 120;
    let humanReviewSubmitted = false;
    function buildSubmission(autoSubmitted = false) {{
      const checked = Array.from(document.querySelectorAll('input[type="checkbox"][data-candidate-id]:checked'))
        .map((item) => item.dataset.candidateId)
        .filter(Boolean);
      const notes = {{}};
      Array.from(document.querySelectorAll('[data-review-note-candidate-id]')).forEach((item) => {{
        const text = (item.value || '').trim();
        if (text) {{
          notes[item.dataset.reviewNoteCandidateId] = text;
        }}
      }});
      const payload = {{
        case_id: {json.dumps(stage.case_id, ensure_ascii=False)},
        checked_candidate_ids: checked,
        research_route_adjustment: document.getElementById('researchRouteAdjustment').value,
        candidate_review_notes: notes,
        submitted_by: autoSubmitted ? 'timeout_default' : 'human',
        submitted_at: new Date().toISOString()
      }};
      if (autoSubmitted) {{
        payload.auto_approved_after_seconds = humanReviewAutoSubmitSeconds;
      }}
      return payload;
    }}
    async function submitHumanReview(autoSubmitted = false) {{
      if (humanReviewSubmitted) {{
        return;
      }}
      humanReviewSubmitted = true;
      const payload = buildSubmission(autoSubmitted);
      const text = JSON.stringify(payload, null, 2);
      document.getElementById('submissionPreview').textContent = text;
      const status = document.getElementById('submissionStatus');
      status.textContent = '正在提交人审结果...';
      try {{
        const response = await fetch('/human-review-submit', {{
          method: 'POST',
          headers: {{ 'content-type': 'application/json' }},
          body: text
        }});
        if (response.ok) {{
          const result = await response.json();
          if (result.quota_shortfalls && result.quota_shortfalls.length) {{
            const shortfallText = result.quota_shortfalls
              .map((item) => `${{item.expected || item.scope}} 需要 ${{item.min_selected}}，当前 ${{item.actual_selected}}`)
              .join('；');
            status.textContent = '人审结果已提交并写回，但配额不足，已路由到补充搜索：' + shortfallText;
          }} else {{
            status.textContent = '人审结果已提交并写回：' + (result.output || 'confirmed JSON');
          }}
          return;
        }}
      }} catch (error) {{
        // Static preview fallback.
      }}
      status.textContent = '当前是 file:// 静态预览，无法直接写回本地 JSON。已在下方生成 submission JSON，并尝试下载 human-review-submission.json；若要一键写回，请用 serve-human-review 打开的 localhost 页面。';
      const blob = new Blob([text], {{ type: 'application/json' }});
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'human-review-submission.json';
      link.click();
      URL.revokeObjectURL(url);
    }}
    const statusElement = document.getElementById('submissionStatus');
    if (window.location.protocol === 'file:') {{
      statusElement.textContent += ' 默认规则：2 分钟无回复时，主线程将按当前勾选项生成最终表。';
    }} else {{
      statusElement.textContent += ` 默认规则：${{humanReviewAutoSubmitSeconds}} 秒无提交时，将按当前勾选项自动提交。`;
      window.setTimeout(() => submitHumanReview(true), humanReviewAutoSubmitSeconds * 1000);
    }}
  </script>
</body>
</html>
"""


def ensure_stage_ready_for_human_review_pack(stage: StageOutput) -> None:
    if stage.stage != "candidate_pool":
        return
    recall_plan = stage.outputs.get("recall_plan")
    if not isinstance(recall_plan, dict):
        raise ValueError("candidate_pool human review pack requires outputs.recall_plan")
    if stage.status not in {"passed", "waiting_human"}:
        raise ValueError(
            "candidate_pool is incomplete; finish official surface recall before generating a human review pack"
        )
    if recall_plan.get("required_surfaces_completed") is not True:
        raise ValueError(
            "candidate_pool required_surfaces_completed must be true before generating a human review pack"
        )
    if recall_plan.get("mentor_level_surfaces_completed") is not True:
        raise ValueError(
            "candidate_pool mentor_level_surfaces_completed must be true before generating a human review pack"
        )
    validate_candidate_pool_school_full_recall(stage.outputs, stage.status)


def workbook_cell_value(row: dict[str, Any], column: str) -> str:
    cells = row.get("cells")
    if not isinstance(cells, dict) or column not in cells:
        return ""
    cell = cells[column]
    if isinstance(cell, dict):
        return "" if cell.get("value") is None else str(cell.get("value"))
    return "" if cell is None else str(cell)


def checked_candidate_ids(candidate_review_rows: list[Any]) -> set[str]:
    checked: set[str] = set()
    for row in candidate_review_rows:
        if not isinstance(row, dict):
            continue
        candidate_id = row_candidate_id(row)
        if candidate_id and candidate_is_human_checked(row):
            checked.add(candidate_id)
    return checked


def default_human_review_submission(stage: StageOutput, timeout_seconds: int = 120) -> dict[str, Any]:
    candidate_review_rows = stage.outputs.get("candidate_review_rows")
    if not isinstance(candidate_review_rows, list):
        raise ValueError("stage outputs.candidate_review_rows is required for default human review submission")
    if timeout_seconds < 1:
        raise ValueError("timeout_seconds must be positive")
    return {
        "case_id": stage.case_id,
        "checked_candidate_ids": sorted(checked_candidate_ids(candidate_review_rows)),
        "research_route_adjustment": "",
        "candidate_review_notes": {},
        "submitted_by": "timeout_default",
        "submitted_at": utc_now(),
        "auto_approved_after_seconds": timeout_seconds,
    }


def apply_human_review_submission(stage: StageOutput, submission: dict[str, Any]) -> StageOutput:
    candidate_review_rows = stage.outputs.get("candidate_review_rows")
    if not isinstance(candidate_review_rows, list):
        raise ValueError("stage outputs.candidate_review_rows is required for human review submission")
    checked_ids = {
        str(candidate_id).strip()
        for candidate_id in submission.get("checked_candidate_ids", [])
        if str(candidate_id).strip()
    }
    raw_notes = submission.get("candidate_review_notes") or {}
    if not isinstance(raw_notes, dict):
        raise ValueError("candidate_review_notes must be an object keyed by candidate_id")
    candidate_review_notes = {
        str(candidate_id).strip(): str(note).strip()
        for candidate_id, note in raw_notes.items()
        if str(candidate_id).strip() and str(note).strip()
    }
    updated_rows: list[dict[str, Any]] = []
    for row in candidate_review_rows:
        if not isinstance(row, dict):
            continue
        updated_row = dict(row)
        candidate_id = row_candidate_id(updated_row)
        is_checked = candidate_id in checked_ids
        updated_row["human_review_checked"] = is_checked
        if is_checked:
            updated_row["human_review_status"] = "approved"
            updated_row.pop("human_rejection_reason", None)
        elif updated_row.get("review_decision") == "selected":
            updated_row["human_review_status"] = "human_rejected"
            note = candidate_review_notes.get(candidate_id)
            if note:
                updated_row["human_rejection_reason"] = note
            else:
                updated_row.pop("human_rejection_reason", None)
        else:
            updated_row["human_review_status"] = "pending"
            if candidate_id in candidate_review_notes:
                updated_row["human_rejection_reason"] = candidate_review_notes[candidate_id]
        updated_rows.append(updated_row)
    outputs = dict(stage.outputs)
    outputs["candidate_review_rows"] = updated_rows
    human_rejected_ids = sorted(
        row_candidate_id(row)
        for row in updated_rows
        if (
            isinstance(row, dict)
            and row.get("review_decision") == "selected"
            and row_candidate_id(row)
            and row_candidate_id(row) not in checked_ids
        )
    )
    outputs["human_rejected_candidate_ids"] = human_rejected_ids
    outputs["human_review_submission"] = {
        "checked_candidate_ids": sorted(checked_ids),
        "research_route_adjustment": str(submission.get("research_route_adjustment") or "").strip(),
        "candidate_review_notes": candidate_review_notes,
        "submitted_by": str(submission.get("submitted_by") or "human"),
        "submitted_at": str(submission.get("submitted_at") or utc_now()),
    }
    if "auto_approved_after_seconds" in submission:
        outputs["human_review_submission"]["auto_approved_after_seconds"] = submission["auto_approved_after_seconds"]
    quota_requirements = outputs.get("review_quota_requirements") or []
    shortfalls = human_review_quota_shortfalls(updated_rows, quota_requirements)
    outputs["human_review_quota_shortfalls"] = shortfalls
    if shortfalls:
        return stage.model_copy(
            update={
                "status": "needs_revision",
                "outputs": outputs,
                "next_action": {
                    "type": "candidate_selection_retry",
                    "instructions": (
                        "Human-unchecked candidates are rejected for final delivery. "
                        "Supplement new mentor candidates for the listed quota shortfalls before workbook generation."
                    ),
                    "shortfalls": shortfalls,
                    "human_rejected_candidate_ids": human_rejected_ids,
                    "research_route_adjustment": outputs["human_review_submission"]["research_route_adjustment"],
                },
            }
        )
    return stage.model_copy(update={"outputs": outputs})


def quota_min_selected(requirement: dict[str, Any]) -> int:
    for key in ("min_selected", "required_count", "quota", "count", "target_count"):
        value = requirement.get(key)
        if value is None:
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            raise ValueError(f"review quota requirement has invalid {key}: {value!r}") from None
    raise ValueError("review quota requirement must include min_selected")


def quota_requirement_label(requirement: dict[str, Any], scope: str) -> str:
    if scope == "school":
        zh, en = split_bilingual_label(requirement.get("school") or requirement.get("school_name"))
        return bilingual_label(
            requirement.get("school_name_zh") or requirement.get("school_name_cn") or zh,
            requirement.get("school_name_en") or requirement.get("school_name_english") or en,
            requirement.get("school") or requirement.get("school_name") or requirement.get("name"),
        )
    if scope == "region":
        zh, en = split_bilingual_label(requirement.get("region") or requirement.get("region_name"))
        return bilingual_label(
            requirement.get("region_name_zh") or requirement.get("region_name_cn") or zh,
            requirement.get("region_name_en") or requirement.get("region_name_english") or en,
            requirement.get("region") or requirement.get("region_name") or requirement.get("name"),
        )
    return str(requirement.get("name") or scope).strip()


def candidate_region_label(row: dict[str, Any]) -> str:
    return bilingual_label(row.get("region_name_zh"), row.get("region_name_en"), row.get("region"))


def label_matches(actual: str, expected: str) -> bool:
    if not expected:
        return False
    actual_key = normalized_candidate_key(actual)
    expected_key = normalized_candidate_key(expected)
    if actual_key == expected_key:
        return True
    actual_parts = {normalized_candidate_key(part) for part in re.split(r"[/\n|]+", actual) if part.strip()}
    expected_parts = {normalized_candidate_key(part) for part in re.split(r"[/\n|]+", expected) if part.strip()}
    return bool(actual_parts & expected_parts)


def human_review_quota_shortfalls(
    candidate_review_rows: list[Any],
    quota_requirements: Any,
) -> list[dict[str, Any]]:
    if not quota_requirements:
        return []
    if not isinstance(quota_requirements, list):
        raise ValueError("review_quota_requirements must be a list")

    selected_ids = checked_candidate_ids(candidate_review_rows)
    checked_rows = [
        row for row in candidate_review_rows
        if isinstance(row, dict) and row_candidate_id(row) in selected_ids
    ]
    shortfalls: list[dict[str, Any]] = []
    for requirement in quota_requirements:
        if not isinstance(requirement, dict):
            raise ValueError("review_quota_requirements entries must be objects")
        scope = str(requirement.get("scope") or "").strip().lower()
        minimum = quota_min_selected(requirement)
        expected = quota_requirement_label(requirement, scope)
        if scope == "school":
            actual = sum(1 for row in checked_rows if label_matches(candidate_school_label(row), expected))
        elif scope == "region":
            actual = sum(1 for row in checked_rows if label_matches(candidate_region_label(row), expected))
        elif scope == "total":
            actual = len(checked_rows)
            expected = expected or "total"
        else:
            raise ValueError(f"unsupported review quota scope: {scope}")
        if actual < minimum:
            shortfalls.append(
                {
                    "scope": scope,
                    "expected": expected or scope,
                    "min_selected": minimum,
                    "actual_selected": actual,
                }
            )
    return shortfalls


def quota_shortfall_messages(shortfalls: list[dict[str, Any]]) -> list[str]:
    return [
        (
            f"{item.get('scope')} {item.get('expected') or 'total'} "
            f"requires {item.get('min_selected')}, got {item.get('actual_selected')}"
        )
        for item in shortfalls
    ]


def validate_human_review_selection(stage: StageOutput) -> list[dict[str, Any]]:
    rows = stage.outputs.get("workbook_rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("stage outputs.workbook_rows is required for workbook generation")
    candidate_review_rows = stage.outputs.get("candidate_review_rows")
    if not isinstance(candidate_review_rows, list) or not candidate_review_rows:
        return rows

    selected_ids = checked_candidate_ids(candidate_review_rows)
    if not selected_ids:
        raise ValueError("human review must check at least one candidate before workbook generation")

    row_by_candidate_id: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        candidate_id = row_candidate_id(row)
        if candidate_id:
            row_by_candidate_id[candidate_id] = row
    missing = sorted(candidate_id for candidate_id in selected_ids if candidate_id not in row_by_candidate_id)
    if missing:
        raise ValueError("checked candidate is missing workbook_rows entry: " + ", ".join(missing))

    checked_rows = [
        row for row in candidate_review_rows
        if isinstance(row, dict) and row_candidate_id(row) in selected_ids
    ]
    quota_requirements = stage.outputs.get("review_quota_requirements") or []
    if quota_requirements:
        shortfalls = human_review_quota_shortfalls(candidate_review_rows, quota_requirements)
        if shortfalls:
            raise ValueError(
                "human review quota shortfall; rerun candidate_selection_retry to supplement candidates: "
                + "; ".join(quota_shortfall_messages(shortfalls))
            )

    return [
        row for row in rows
        if isinstance(row, dict) and row_candidate_id(row) in selected_ids
    ]


def effective_workbook_stage(stage: StageOutput) -> StageOutput:
    candidate_review_rows = stage.outputs.get("candidate_review_rows")
    if not isinstance(candidate_review_rows, list) or not candidate_review_rows:
        return stage
    outputs = dict(stage.outputs)
    outputs["workbook_rows"] = validate_human_review_selection(stage)
    return stage.model_copy(update={"outputs": outputs})


def workbook_group_key(row: dict[str, Any]) -> tuple[str, str, str]:
    return (
        workbook_cell_value(row, "学校名称（中英文）"),
        workbook_cell_value(row, "专业名称（中英文）"),
        workbook_cell_value(row, "专业链接"),
    )


def grouped_workbook_rows(rows: list[Any]) -> list[list[dict[str, Any]]]:
    groups: list[list[dict[str, Any]]] = []
    current_key: tuple[str, str, str] | None = None
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = workbook_group_key(row)
        if groups and key == current_key:
            groups[-1].append(row)
        else:
            groups.append([row])
            current_key = key
    return groups


def copy_cell_format(source: Any, target: Any) -> None:
    if source.has_style:
        target.font = copy(source.font)
        target.fill = copy(source.fill)
        target.border = copy(source.border)
        target.alignment = copy(source.alignment)
        target.number_format = source.number_format
        target.protection = copy(source.protection)


def estimate_row_height(values: list[str]) -> float:
    lines = max((str(value).count("\n") + 1 for value in values), default=1)
    return float(min(max(42, lines * 17), 320))


def normalized_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().lower()


def numbered_sections(value: str) -> list[str]:
    matches = list(re.finditer(r"(?m)^\s*\d+[.、]", value))
    if not matches:
        return []
    sections: list[str] = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(value)
        sections.append(value[start:end].strip())
    return sections


def has_url(value: str) -> bool:
    return bool(re.search(r"https?://\S+", value))


def section_heading(section: str) -> str:
    return next((line.strip() for line in section.splitlines() if line.strip()), "")


def is_language_test_section(section: str) -> bool:
    heading = section_heading(section).lower()
    return bool(
        re.match(r"\s*\d+[.、]\s*(语言要求|雅思|托福|pte|pearson)", heading, flags=re.IGNORECASE)
    )


def language_test_tokens(value: str) -> set[str]:
    lowered = value.lower()
    tokens: set[str] = set()
    if "ielts" in lowered or "雅思" in value:
        tokens.add("IELTS")
    if "toefl" in lowered or "托福" in value:
        tokens.add("TOEFL")
    if "pte" in lowered or "pearson" in lowered:
        tokens.add("PTE")
    return tokens


COMPACT_REQUIREMENT_FALLBACK_MARKERS = (
    "官网未明确",
    "未明确列出",
    "无明确",
    "not specified",
    "not stated",
    "not listed",
    "not explicitly",
    "no specific",
)


def requirement_value(value: Any, fallback: str = "无") -> str:
    text = "" if value is None else str(value).strip()
    return text or fallback


def requirement_source_url(section: Any, fallback: Any, label: str) -> str:
    candidates: list[Any] = []
    if isinstance(section, dict):
        candidates.extend([section.get("source_url"), section.get("url")])
    candidates.append(fallback)
    for candidate in candidates:
        text = "" if candidate is None else str(candidate).strip()
        if text:
            return text
    raise ValueError(f"{label} source_url is required for Pattern B requirement block")


def language_score_line(prefix: str, scores: Any) -> str:
    data = scores if isinstance(scores, dict) else {}
    return (
        f"{prefix}总分：{requirement_value(data.get('overall'))} | "
        f"阅读：{requirement_value(data.get('reading'))} | "
        f"听力：{requirement_value(data.get('listening'))} | "
        f"口语：{requirement_value(data.get('speaking'))} | "
        f"写作：{requirement_value(data.get('writing'))}"
    )


def build_requirement_pattern_b(payload: dict[str, Any]) -> str:
    if not isinstance(payload, dict):
        raise ValueError("Pattern B requirement payload must be an object")
    language_source = payload.get("language_source_url") or payload.get("source_url")
    ielts = payload.get("ielts") if isinstance(payload.get("ielts"), dict) else {}
    toefl = payload.get("toefl") if isinstance(payload.get("toefl"), dict) else {}
    pte = payload.get("pte") if isinstance(payload.get("pte"), dict) else None
    degree = payload.get("degree_requirements")
    degree_data = degree if isinstance(degree, dict) else {"text": degree}
    gre_gmat = payload.get("gre_gmat")
    gre_gmat_text = (
        requirement_value(gre_gmat.get("text"))
        if isinstance(gre_gmat, dict)
        else requirement_value(gre_gmat, "不需要")
    )
    materials = payload.get("materials")
    materials_data = materials if isinstance(materials, dict) else {"source_url": materials}

    sections = [
        (
            "1、雅思（IELTS）\n"
            f"{language_score_line('雅思', ielts)}\n"
            f"来源链接：{requirement_source_url(ielts, language_source, 'IELTS')}"
        )
    ]
    new_toefl = (
        toefl.get("from_21_january_2026")
        or toefl.get("from_21_jan_2026")
        or toefl.get("new_scale")
        or {}
    )
    sections.append(
        "2、托福（TOEFL）\n"
        f"{language_score_line('托福', toefl)}\n"
        f"托福总分 from 21 January 2026：{requirement_value(new_toefl.get('overall') if isinstance(new_toefl, dict) else None)} | "
        f"阅读：{requirement_value(new_toefl.get('reading') if isinstance(new_toefl, dict) else None)} | "
        f"听力：{requirement_value(new_toefl.get('listening') if isinstance(new_toefl, dict) else None)} | "
        f"口语：{requirement_value(new_toefl.get('speaking') if isinstance(new_toefl, dict) else None)} | "
        f"写作：{requirement_value(new_toefl.get('writing') if isinstance(new_toefl, dict) else None)}\n"
        f"来源链接：{requirement_source_url(toefl, language_source, 'TOEFL')}"
    )
    section_number = 3
    if pte:
        sections.append(
            f"{section_number}、PTE\n"
            f"{language_score_line('PTE', pte)}\n"
            f"来源链接：{requirement_source_url(pte, language_source, 'PTE')}"
        )
        section_number += 1
    sections.append(
        f"{section_number}、学位和成绩要求（Degree Requirements）\n"
        f"{requirement_value(degree_data.get('text'))}\n"
        f"来源链接：{requirement_source_url(degree_data, payload.get('degree_source_url'), 'Degree Requirements')}"
    )
    section_number += 1
    sections.append(f"{section_number}、GRE & GMAT\n{gre_gmat_text}")
    section_number += 1
    sections.append(
        f"{section_number}、申请材料链接\n"
        f"{requirement_source_url(materials_data, payload.get('materials_source_url'), 'application materials')}"
    )
    return "\n\n".join(sections)


def grouped_requirement_sections(sections: list[str]) -> list[str]:
    groups: list[str] = []
    index = 0
    while index < len(sections):
        section = sections[index]
        if is_language_test_section(section):
            language_group = [section]
            index += 1
            while index < len(sections) and is_language_test_section(sections[index]):
                language_group.append(sections[index])
                index += 1
            groups.append("\n".join(language_group))
            continue
        groups.append(section)
        index += 1
    return groups


def requirement_section_can_omit_link(section: str) -> bool:
    heading = section_heading(section).lower().replace(" ", "")
    return "gre" in heading or "gmat" in heading


def validate_requirement_material_sections(sections: list[str], row_index: int) -> None:
    for section in sections:
        heading = section_heading(section)
        if "具体申请材料" not in heading and "申请材料链接" not in heading:
            continue
        if "请见详情页" not in heading and "申请材料链接" not in heading:
            raise ValueError(
                f"申请要求及材料 in row {row_index} must write 具体申请材料，请见详情页 instead of summarized material lists"
            )


def validate_requirement_degree_sections(sections: list[str], row_index: int) -> None:
    for section in sections:
        heading = section_heading(section)
        if "学位和成绩要求" not in heading:
            continue
        content_lines = [
            line.strip()
            for line in section.splitlines()[1:]
            if line.strip() and not has_url(line) and "来源链接" not in line
        ]
        heading_content = heading.split("：", 1)[1].strip() if "：" in heading else ""
        content = "\n".join([heading_content, *content_lines]).strip()
        if content and not contains_latin(content):
            raise ValueError(f"申请要求及材料 in row {row_index} must keep Degree Requirements in official English wording")


def validate_requirement_cell_format(value: str, row_index: int) -> None:
    compact_labels = ("1.语言要求", "2.学位和成绩要求", "3.具体申请材料")
    detailed_patterns = (
        r"(?m)^\s*1[.、]\s*雅思",
        r"(?m)^\s*2[.、]\s*托福",
        r"学位和成绩要求",
        r"(具体申请材料|申请材料链接)",
    )
    compact_missing = [label for label in compact_labels if label not in value]
    detailed_missing = [pattern for pattern in detailed_patterns if not re.search(pattern, value)]
    if detailed_missing and compact_missing:
        raise ValueError(
            f"申请要求及材料 in row {row_index} must use Pattern B detailed IELTS/TOEFL sections by default"
        )
    sections = numbered_sections(value)
    if sections:
        first_section = sections[0]
        if detailed_missing and not compact_missing:
            if language_test_tokens(first_section):
                raise ValueError(
                    f"申请要求及材料 in row {row_index} must use Pattern B detailed IELTS/TOEFL sections; "
                    "Pattern A is only allowed when no separable language-test requirements are published"
                )
            lowered = value.lower()
            if not any(marker in value or marker in lowered for marker in COMPACT_REQUIREMENT_FALLBACK_MARKERS):
                raise ValueError(
                    f"申请要求及材料 in row {row_index} uses Pattern A without documenting that official "
                    "separable IELTS/TOEFL/PTE requirements are unavailable"
                )
        if "语言要求" in section_heading(first_section) and len(language_test_tokens(first_section)) >= 2:
            raise ValueError(
                f"申请要求及材料 in row {row_index} must use detailed IELTS/TOEFL historical style when multiple tests are listed"
            )
        validate_requirement_material_sections(sections, row_index)
        validate_requirement_degree_sections(sections, row_index)


def contains_cjk(value: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", value))


def contains_latin(value: str) -> bool:
    return bool(re.search(r"[A-Za-z]", value))


def validate_school_name_cell(value: str, row_index: int) -> None:
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    if len(lines) < 2:
        raise ValueError(f"学校名称（中英文） in row {row_index} must contain Chinese and English names on separate lines")
    if not contains_cjk(lines[0]) or not contains_latin(lines[1]):
        raise ValueError(f"学校名称（中英文） in row {row_index} must use historical order: Chinese name then English name")


def validate_deadline_display(value: str, row_index: int) -> None:
    if not value.lstrip().startswith("仅供参考"):
        raise ValueError(f"申请截止日期 in row {row_index} must start with 仅供参考")


def validate_mentor_cell_format(value: str, row_index: int) -> None:
    if "*注：" not in value and "*注:" not in value:
        raise ValueError(f"导师研究方向（论文） in row {row_index} must use historical *注： recommendation label")


def validate_recommendation_fit(value: str, row_index: int) -> None:
    blocked_markers = ("中等匹配", "低匹配", "medium fit", "low fit", "medium-fit", "low-fit")
    lowered = value.lower()
    if any(marker in value or marker in lowered for marker in blocked_markers):
        raise ValueError(f"推荐理由 in row {row_index} contains medium/low fit language and cannot enter final workbook rows")


def source_lines_after_content(value: str) -> list[str]:
    lines = [line.strip() for line in value.splitlines() if line.strip()]
    return [
        lines[index]
        for index in range(1, len(lines))
        if has_url(lines[index]) and not has_url(lines[index - 1])
    ]


DEEP_RP_SOURCE_KINDS = {
    "rp_guidance",
    "proposal_guidance",
    "proposal_template",
    "supporting_document",
    "supporting_documents",
    "how_to_apply",
    "application_guidance",
    "application_materials",
    "research_proposal_guidance",
}


def evidence_extra(item: EvidenceItem, key: str) -> Any:
    extra = item.model_extra or {}
    return extra.get(key, getattr(item, key, None))


def validate_rp_source_depth(
    row: dict[str, Any],
    evidence_by_field: dict[str, EvidenceItem],
    row_index: int,
) -> None:
    cells = row.get("cells", {})
    rp_cell = cells.get("RP字数要求") if isinstance(cells, dict) else None
    fields = rp_cell.get("evidence_fields", []) if isinstance(rp_cell, dict) else []
    rp_items = [
        evidence_by_field[str(field)]
        for field in fields
        if str(field) in evidence_by_field and evidence_by_field[str(field)].content_mode == "verbatim"
    ]
    for item in rp_items:
        source_kind = str(evidence_extra(item, "source_kind") or "").strip()
        if source_kind in DEEP_RP_SOURCE_KINDS:
            continue
        if source_kind == "programme_page_fallback":
            if evidence_extra(item, "deep_source_available") is True:
                raise ValueError(
                    f"RP字数要求 in row {row_index} must use the deeper proposal/RP guidance source when it exists"
                )
            search_path = evidence_extra(item, "source_search_path")
            fallback_risk = evidence_extra(item, "fallback_risk") or evidence_extra(item, "fallback_reason")
            if not isinstance(search_path, list) or not search_path or not str(fallback_risk or "").strip():
                raise ValueError(
                    f"RP字数要求 in row {row_index} programme-page fallback must record source_search_path and fallback_risk"
                )
            continue
        raise ValueError(
            f"RP字数要求 in row {row_index} must bind RP evidence with deep source_kind, not generic programme-page evidence"
        )


def validate_scholarship_display(value: str, row_index: int) -> None:
    if not value.strip().startswith("仅供参考"):
        raise ValueError(f"奖学金项目 in row {row_index} must start with 仅供参考")
    if not has_url(value):
        raise ValueError(f"奖学金项目 in row {row_index} must include visible official funding URL")
    lowered = value.lower()
    blocked_markers = (
        "是否需要手动申请",
        "eligibility",
        "eligible applicants",
        "applicants must",
        "students must submit",
        "must submit",
        "fee waiver",
        "maintenance grant",
        "bursary",
    )
    if any(marker in value or marker in lowered for marker in blocked_markers):
        raise ValueError(f"奖学金项目 in row {row_index} must be DDL-only and keep eligibility/application narrative out of the cell")


def has_tuition_year_marker(value: str) -> bool:
    return bool(
        re.search(r"\b20\d{2}\s*/\s*\d{2}\b", value)
        or re.search(r"\b20\d{2}\s*-\s*\d{2}\b", value)
        or re.search(r"\b20\d{2}\s+(?:entry|academic year)\b", value, flags=re.IGNORECASE)
    )


def has_tuition_amount(value: str) -> bool:
    currency = r"(?:£|GBP|HKD|MOP|AUD|NZD|USD|CAD|EUR|SGD|CNY|RMB|人民币)"
    amount = r"[0-9][0-9,]*(?:\.\d+)?"
    return bool(
        re.search(rf"{currency}\s*{amount}", value, flags=re.IGNORECASE)
        or re.search(rf"{amount}\s*{currency}", value, flags=re.IGNORECASE)
    )


def validate_tuition_display(value: str, row_index: int) -> None:
    if not has_url(value):
        raise ValueError(f"学费 in row {row_index} must include visible official tuition URL")
    if not has_tuition_year_marker(value):
        raise ValueError(f"学费 in row {row_index} must include the published fee year or entry cycle")
    if not has_tuition_amount(value):
        raise ValueError(f"学费 in row {row_index} must include an official published tuition amount")
    lowered = value.lower()
    blocked_markers = (
        "具体金额需以",
        "以最新",
        "offer 为准",
        "to be confirmed",
        "amount to be confirmed",
    )
    if any(marker in value or marker in lowered for marker in blocked_markers):
        raise ValueError(f"学费 in row {row_index} must use the latest official published cycle amount, not a placeholder")


def has_no_publication_evidence(row: dict[str, Any], evidence_by_field: dict[str, EvidenceItem]) -> bool:
    fields = row.get("cells", {}).get("导师研究方向（论文）", {}).get("evidence_fields", [])
    if not isinstance(fields, list):
        return False
    for field in fields:
        field_name = str(field).lower()
        item = evidence_by_field.get(str(field))
        if "publication_none" in field_name or "no_publication" in field_name:
            return True
        if item and "确无可用论文" in item.source_excerpt:
            return True
    return False


def mentor_article_text(value: str) -> str:
    match = re.search(r"(?ms)^\s*(?:近期文章|文章)[:：]?\s*(.*)$", value)
    return match.group(1).strip() if match else ""


def has_any(value: str, options: tuple[str, ...]) -> bool:
    return any(option in value for option in options)


def validate_workbook_content(stage: StageOutput) -> None:
    rows = stage.outputs.get("workbook_rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("stage outputs.workbook_rows is required for workbook generation")
    evidence_by_field = {item.field: item for item in stage.evidence}
    for row_index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"workbook row {row_index} must be an object")
        cells = row.get("cells")
        if not isinstance(cells, dict):
            raise ValueError(f"workbook row {row_index} is missing cells")
        missing_columns = [column for column in CANONICAL_COLUMNS if column not in cells]
        if missing_columns:
            raise ValueError(f"workbook row {row_index} missing columns: {', '.join(missing_columns)}")

        validate_school_name_cell(workbook_cell_value(row, "学校名称（中英文）"), row_index)
        validate_deadline_display(workbook_cell_value(row, "申请截止日期"), row_index)

        for column in VERBATIM_WORKBOOK_COLUMNS:
            value = workbook_cell_value(row, column)
            if not has_url(value) or not source_lines_after_content(value):
                raise ValueError(f"{column} in row {row_index} must place a visible source URL after copied content")
            fields = cells[column].get("evidence_fields", []) if isinstance(cells[column], dict) else []
            verbatim_items = [
                evidence_by_field[str(field)]
                for field in fields
                if str(field) in evidence_by_field and evidence_by_field[str(field)].content_mode == "verbatim"
            ]
            if not verbatim_items:
                raise ValueError(f"{column} in row {row_index} must bind at least one verbatim evidence item")
            normalized_cell = normalized_text(value)
            for item in verbatim_items:
                excerpt = normalized_text(item.source_excerpt)
                if excerpt and excerpt not in normalized_cell:
                    raise ValueError(f"{column} in row {row_index} must copy source_excerpt verbatim")
        validate_rp_source_depth(row, evidence_by_field, row_index)

        requirement_value = workbook_cell_value(row, "申请要求及材料")
        validate_requirement_cell_format(requirement_value, row_index)
        sections = numbered_sections(requirement_value)
        if len(sections) < 3:
            raise ValueError(f"申请要求及材料 in row {row_index} must contain at least three numbered sections")
        section_groups = grouped_requirement_sections(sections)
        missing_link_sections = [
            section.splitlines()[0]
            for section in section_groups
            if not has_url(section) and not requirement_section_can_omit_link(section)
        ]
        if missing_link_sections:
            raise ValueError(
                f"申请要求及材料 in row {row_index} has sections without source links: {', '.join(missing_link_sections)}"
            )
        missing_trailing_source_sections = [
            section.splitlines()[0]
            for section in section_groups
            if not source_lines_after_content(section) and not requirement_section_can_omit_link(section)
        ]
        if missing_trailing_source_sections:
            raise ValueError(
                f"申请要求及材料 in row {row_index} must place source links after content in sections: {', '.join(missing_trailing_source_sections)}"
            )

        mentor_value = workbook_cell_value(row, "导师研究方向（论文）")
        validate_mentor_cell_format(mentor_value, row_index)
        required_label_groups = (
            ("导师姓名：", "导师姓名:", "导师姓名"),
            ("性别：", "性别:"),
            ("职称：", "职称:"),
            ("注：建议学生主要关注该导师", "注：建议学生关注该导师", "*注：建议学生主要关注该导师", "*注：建议学生关注该导师"),
        )
        for labels in required_label_groups:
            if not has_any(mentor_value, labels):
                raise ValueError(f"导师研究方向（论文） in row {row_index} is missing {labels[0]}")
        article_text = mentor_article_text(mentor_value)
        if not article_text:
            raise ValueError(f"导师研究方向（论文） in row {row_index} must include publication content")
        if article_text.startswith("无") and not has_no_publication_evidence(row, evidence_by_field):
            raise ValueError(f"导师研究方向（论文） in row {row_index} cannot use 无 without no-publication evidence")

        validate_recommendation_fit(workbook_cell_value(row, "推荐理由"), row_index)
        validate_tuition_display(workbook_cell_value(row, "学费"), row_index)
        validate_scholarship_display(workbook_cell_value(row, "奖学金项目"), row_index)


def write_validated_workbook(stage: StageOutput, output_path: Path, template_path: Path | None = None) -> Path:
    try:
        from openpyxl import Workbook, load_workbook
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise RuntimeError("openpyxl is required for workbook generation") from exc

    rows = stage.outputs.get("workbook_rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("stage outputs.workbook_rows is required for workbook generation")
    columns = stage.outputs.get("workbook_columns")
    if not isinstance(columns, list) or not columns:
        columns = CANONICAL_COLUMNS
    columns = [str(column) for column in columns]
    if columns[: len(CANONICAL_COLUMNS)] != CANONICAL_COLUMNS:
        raise ValueError("workbook_columns must start with the 13 canonical columns")

    if template_path is None:
        template_path = default_workbook_template_path()
    template_wb = load_workbook(template_path)
    template_ws = template_wb[template_wb.sheetnames[0]]

    wb = Workbook()
    ws = wb.active
    ws.title = "择导结果"
    for index in range(1, len(CANONICAL_COLUMNS) + 1):
        letter = get_column_letter(index)
        width = template_ws.column_dimensions[letter].width
        if width:
            ws.column_dimensions[letter].width = width

    current_row = 1
    for group in grouped_workbook_rows(rows):
        for col_index, column in enumerate(CANONICAL_COLUMNS, 1):
            target = ws.cell(current_row, col_index, column)
            copy_cell_format(template_ws.cell(1, col_index), target)
        ws.row_dimensions[current_row].height = template_ws.row_dimensions[1].height or 30
        current_row += 1

        data_start = current_row
        for row in group:
            values = [workbook_cell_value(row, column) for column in CANONICAL_COLUMNS]
            for col_index, value in enumerate(values, 1):
                target = ws.cell(current_row, col_index, value)
                copy_cell_format(template_ws.cell(2, col_index), target)
            ws.row_dimensions[current_row].height = estimate_row_height(values)
            current_row += 1

        data_end = current_row - 1
        if data_end > data_start:
            for column in SHARED_WORKBOOK_COLUMNS:
                col_index = CANONICAL_COLUMNS.index(column) + 1
                ws.merge_cells(start_row=data_start, start_column=col_index, end_row=data_end, end_column=col_index)

    note = (
        f"以上信息于{datetime.now().date().isoformat()}标准化整理，申请/奖学金页面可能会有更新和变化，"
        "请以院校官网/导师主页的实时信息为准。"
    )
    ws.cell(current_row, 1, note)
    copy_cell_format(template_ws.cell(template_ws.max_row, 1), ws.cell(current_row, 1))
    ws.merge_cells(start_row=current_row, start_column=1, end_row=current_row, end_column=len(CANONICAL_COLUMNS))
    ws.row_dimensions[current_row].height = template_ws.row_dimensions[template_ws.max_row].height or 36

    for row in ws.iter_rows():
        for cell in row:
            if cell.__class__.__name__ == "MergedCell":
                continue
            cell.hyperlink = None

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return output_path


def generate_workbook(stage: StageOutput, output_path: Path, template_path: Path | None = None) -> Path:
    stage = effective_workbook_stage(stage)
    validate_workbook_content(stage)
    return write_validated_workbook(stage, output_path, template_path)


def build_human_review_from_config(
    case_dir: Path,
    config_path: Path,
    output_path: Path | None = None,
    manifest_path: Path | None = None,
    update_manifest: bool = False,
) -> StageOutput:
    stage = StageOutput.model_validate(read_json(config_path))
    if output_path is None:
        output_path = case_dir / "stages" / "human_review.json"
    write_json(output_path, stage.model_dump(mode="json"))

    manifest_target = manifest_path or case_dir / "case_manifest.json"
    if update_manifest and manifest_target.exists():
        repo_root = case_dir.parent.parent

        def artifact_path(path: Path) -> str:
            try:
                return str(path.relative_to(repo_root))
            except ValueError:
                return str(path)

        manifest = read_json(manifest_target)
        manifest["current_state"] = "human_review"
        artifacts = manifest.setdefault("artifacts", {})
        artifacts["human_review_workbook_rows"] = artifact_path(output_path)
        artifacts["human_review_config"] = artifact_path(config_path)
        manifest.setdefault("history", []).append(
            {
                "state": "human_review",
                "at": utc_now(),
                "note": "human_review stage rebuilt from shared JSON config",
            }
        )
        write_json(manifest_target, manifest)
    return stage


def merged_cell_value(ws: Any, row_index: int, column_index: int) -> Any:
    cell = ws.cell(row_index, column_index)
    if cell.value is not None:
        return cell.value
    coordinate = cell.coordinate
    for merged_range in ws.merged_cells.ranges:
        if coordinate in merged_range:
            return ws.cell(merged_range.min_row, merged_range.min_col).value
    return None


def workbook_data_rows_from_sheet(ws: Any) -> list[list[str]]:
    rows: list[list[str]] = []
    mentor_column = CANONICAL_COLUMNS.index("导师研究方向（论文）") + 1
    for row_index in range(1, ws.max_row + 1):
        first_value = merged_cell_value(ws, row_index, 1)
        mentor_value = merged_cell_value(ws, row_index, mentor_column)
        if first_value == CANONICAL_COLUMNS[0]:
            continue
        if isinstance(first_value, str) and first_value.startswith("以上信息于"):
            continue
        if not (isinstance(mentor_value, str) and "导师姓名" in mentor_value):
            continue
        rows.append(
            [
                "" if (value := merged_cell_value(ws, row_index, column_index)) is None else str(value)
                for column_index in range(1, len(CANONICAL_COLUMNS) + 1)
            ]
        )
    return rows


def assert_workbook_matches_stage(stage: StageOutput, workbook_path: Path) -> None:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("openpyxl is required for workbook finalization") from exc

    rows = stage.outputs.get("workbook_rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("stage outputs.workbook_rows is required for workbook finalization")
    wb = load_workbook(workbook_path, data_only=False)
    ws = wb[wb.sheetnames[0]]
    workbook_rows = workbook_data_rows_from_sheet(ws)
    if len(workbook_rows) != len(rows):
        raise ValueError(
            f"preview workbook row count {len(workbook_rows)} does not match workbook_rows {len(rows)}"
        )
    for row_index, (actual, expected_row) in enumerate(zip(workbook_rows, rows), 1):
        for column_index, column in enumerate(CANONICAL_COLUMNS):
            expected = workbook_cell_value(expected_row, column)
            if actual[column_index] != expected:
                raise ValueError(
                    f"preview workbook mismatch row {row_index} column {column}: "
                    f"expected {expected!r}, got {actual[column_index]!r}"
                )


def finalize_workbook(
    stage_path: Path,
    preview_workbook: Path,
    confirmed_json: Path,
    final_workbook: Path,
) -> Path:
    stage = effective_workbook_stage(load_stage(stage_path))
    validate_workbook_content(stage)
    assert_workbook_matches_stage(stage, preview_workbook)
    write_json(confirmed_json, stage.model_dump(mode="json"))
    final_workbook.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(preview_workbook, final_workbook)
    return final_workbook


def build_final_workbook(
    stage_path: Path,
    confirmed_json: Path,
    final_workbook: Path,
    template_path: Path | None = None,
) -> Path:
    stage = effective_workbook_stage(load_stage(stage_path))
    validate_workbook_content(stage)
    output = write_validated_workbook(stage, final_workbook, template_path)
    write_json(confirmed_json, stage.model_dump(mode="json"))
    return output


def validate_finalization_ready(stage: StageOutput) -> StageOutput:
    stage = effective_workbook_stage(stage)
    validate_workbook_content(stage)
    return stage


def build_final_workbook_from_human_review(
    stage_path: Path,
    submission_json: Path | None,
    confirmed_json: Path,
    final_workbook: Path,
    template_path: Path | None = None,
    default_approved_after_timeout: int | None = None,
) -> Path:
    stage = load_stage(stage_path)
    if submission_json is None:
        if default_approved_after_timeout is None:
            raise ValueError("submission_json is required unless default_approved_after_timeout is set")
        submission = default_human_review_submission(stage, default_approved_after_timeout)
    else:
        submission = read_json(submission_json)
    submitted = apply_human_review_submission(stage, submission)
    stage = validate_finalization_ready(submitted)
    output = write_validated_workbook(stage, final_workbook, template_path)
    write_json(confirmed_json, stage.model_dump(mode="json"))
    return output


def propose_knowledge_update(feedback_file: Path) -> dict[str, Any]:
    feedback = feedback_file.read_text(encoding="utf-8-sig")
    return {
        "case_id": feedback_file.stem,
        "stage": "knowledge_update",
        "status": "waiting_human",
        "inputs": {"feedback_file": str(feedback_file)},
        "outputs": {
            "feedback_summary": feedback.strip(),
            "proposed_update_status": "proposal_only",
            "requires_human_approval": True,
        },
        "evidence": [],
        "risks": [
            {
                "message": "Knowledge updates are proposals only until a human approves the exact target file and change.",
                "severity": "medium",
            }
        ],
        "review_items": [],
        "next_action": {"type": "human_review_update_proposal"},
    }


def cmd_validate_stage(args: argparse.Namespace) -> int:
    stage = load_stage(Path(args.file))
    print(f"OK stage_output case_id={stage.case_id} stage={stage.stage} status={stage.status}")
    return 0


def cmd_validate_manifest(args: argparse.Namespace) -> int:
    manifest = load_manifest(Path(args.file))
    print(f"OK case_manifest case_id={manifest.case_id} state={manifest.current_state}")
    return 0


def cmd_init_case(args: argparse.Namespace) -> int:
    manifest_path = init_case(args.case_id, Path(args.brief_file), Path(args.cases_root))
    print(str(manifest_path))
    return 0


def cmd_advance(args: argparse.Namespace) -> int:
    manifest = advance_manifest(Path(args.manifest), args.to_state, args.note)
    print(f"OK advanced case_id={manifest.case_id} state={manifest.current_state}")
    return 0


def cmd_enable_autonomous_mode(args: argparse.Namespace) -> int:
    manifest = enable_autonomous_mode(Path(args.manifest), args.note)
    print(f"OK autonomous_mode_enabled case_id={manifest.case_id} state={manifest.current_state}")
    return 0


def cmd_confirm_requirements(args: argparse.Namespace) -> int:
    manifest = confirm_requirements(Path(args.manifest), args.note, args.actor)
    print(f"OK requirement_confirmed case_id={manifest.case_id} actor={args.actor}")
    return 0


def cmd_approve_human_review(args: argparse.Namespace) -> int:
    manifest = approve_human_review(Path(args.manifest), Path(args.confirmed_json), args.note, args.actor)
    print(f"OK human_review_approved case_id={manifest.case_id} actor={args.actor}")
    return 0


def cmd_scan_headers(args: argparse.Namespace) -> int:
    result = scan_headers(Path(args.root))
    if args.output:
        write_json(Path(args.output), result)
    print(json.dumps({k: result[k] for k in ("files_with_headers", "unique_normalized_variants")}, ensure_ascii=False))
    return 0


def cmd_human_review_pack(args: argparse.Namespace) -> int:
    if not args.output and not args.html_output:
        raise ValueError("human-review-pack requires --output or --html-output")
    stage = load_stage(Path(args.stage_output))
    ensure_stage_ready_for_human_review_pack(stage)
    written_paths: list[str] = []
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(render_human_review(stage), encoding="utf-8-sig")
        written_paths.append(str(args.output))
    if args.html_output:
        html_output = Path(args.html_output)
        html_output.parent.mkdir(parents=True, exist_ok=True)
        html_output.write_text(render_human_review_html(stage), encoding="utf-8-sig")
        written_paths.append(str(args.html_output))
    print("\n".join(written_paths))
    return 0


def cmd_apply_human_review_submission(args: argparse.Namespace) -> int:
    stage = load_stage(Path(args.stage_output))
    submission = read_json(Path(args.submission_json))
    updated = apply_human_review_submission(stage, submission)
    output = Path(args.output)
    write_json(output, updated.model_dump(mode="json"))
    print(str(output))
    return 0


def find_available_port(host: str = "127.0.0.1", port: int = 0) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            if port == 0:
                raise
            sock.bind((host, 0))
        return int(sock.getsockname()[1])


def default_human_review_output(stage_path: Path) -> Path:
    return stage_path.parent / "human_review.confirmed.json"


def default_human_review_session_json(output_path: Path) -> Path:
    return output_path.with_suffix(".session.json")


def detached_process_kwargs() -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "stdin": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
    else:
        kwargs["start_new_session"] = True
    return kwargs


def start_human_review_session(
    stage_path: Path,
    output_path: Path | None = None,
    host: str = "127.0.0.1",
    port: int = 0,
    session_json: Path | None = None,
) -> dict[str, Any]:
    stage_path = stage_path.resolve()
    load_stage(stage_path)
    output_path = (output_path or default_human_review_output(stage_path)).resolve()
    session_json = (session_json or default_human_review_session_json(output_path)).resolve()
    selected_port = find_available_port(host, port)
    script_path = Path(__file__).resolve()
    command = [
        sys.executable,
        str(script_path),
        "serve-human-review",
        "--stage-output",
        str(stage_path),
        "--output",
        str(output_path),
        "--host",
        host,
        "--port",
        str(selected_port),
    ]
    process = subprocess.Popen(command, **detached_process_kwargs())
    session = {
        "url": f"http://{host}:{selected_port}/human-review",
        "host": host,
        "port": selected_port,
        "pid": process.pid,
        "stage_output": str(stage_path),
        "output": str(output_path),
        "session_json": str(session_json),
        "command": command,
        "started_at": utc_now(),
        "codex_open_hint": "Open this URL in Codex in-app browser with @browser-use.",
    }
    write_json(session_json, session)
    return session


def cmd_open_human_review(args: argparse.Namespace) -> int:
    session = start_human_review_session(
        Path(args.stage_output),
        Path(args.output) if args.output else None,
        host=args.host,
        port=args.port,
        session_json=Path(args.session_json) if args.session_json else None,
    )
    if args.json:
        print(json.dumps(session, ensure_ascii=False, indent=2))
    else:
        print(session["url"])
        print(f"session_json={session['session_json']}")
        print(f"output={session['output']}")
    return 0


def serve_human_review(stage_path: Path, output_path: Path, host: str, port: int) -> None:
    class ReviewHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def send_text(self, status: int, content: str, content_type: str) -> None:
            encoded = content.encode("utf-8")
            self.send_response(status)
            self.send_header("content-type", f"{content_type}; charset=utf-8")
            self.send_header("content-length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:
            if self.path not in {"/", "/human-review"}:
                self.send_text(404, "not found", "text/plain")
                return
            stage = load_stage(stage_path)
            self.send_text(200, render_human_review_html(stage), "text/html")

        def do_POST(self) -> None:
            if self.path != "/human-review-submit":
                self.send_text(404, "not found", "application/json")
                return
            length = int(self.headers.get("content-length", "0") or "0")
            raw = self.rfile.read(length).decode("utf-8")
            try:
                submission = json.loads(raw)
                stage = load_stage(stage_path)
                updated = apply_human_review_submission(stage, submission)
                write_json(output_path, updated.model_dump(mode="json"))
            except Exception as exc:
                self.send_text(400, json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), "application/json")
                return
            self.send_text(
                200,
                json.dumps(
                    {
                        "ok": True,
                        "output": str(output_path),
                        "status": updated.status,
                        "next_action": updated.next_action,
                        "quota_shortfalls": updated.outputs.get("human_review_quota_shortfalls", []),
                        "human_rejected_candidate_ids": updated.outputs.get("human_rejected_candidate_ids", []),
                    },
                    ensure_ascii=False,
                ),
                "application/json",
            )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with socketserver.TCPServer((host, port), ReviewHandler) as server:
        print(f"http://{host}:{port}/human-review")
        server.serve_forever()


def cmd_serve_human_review(args: argparse.Namespace) -> int:
    serve_human_review(Path(args.stage_output), Path(args.output), args.host, args.port)
    return 0


def cmd_generate_workbook(args: argparse.Namespace) -> int:
    stage = load_stage(Path(args.stage_output))
    output_path = generate_workbook(
        stage,
        Path(args.output),
        Path(args.template) if args.template else None,
    )
    print(str(output_path))
    return 0


def cmd_build_human_review(args: argparse.Namespace) -> int:
    output = Path(args.output) if args.output else None
    manifest = Path(args.manifest) if args.manifest else None
    stage = build_human_review_from_config(
        Path(args.case_dir),
        Path(args.config),
        output_path=output,
        manifest_path=manifest,
        update_manifest=args.update_manifest,
    )
    target = output or Path(args.case_dir) / "stages" / "human_review.json"
    print(f"OK build_human_review case_id={stage.case_id} output={target}")
    return 0


def cmd_finalize_workbook(args: argparse.Namespace) -> int:
    output = finalize_workbook(
        Path(args.stage_output),
        Path(args.preview_workbook),
        Path(args.confirmed_json),
        Path(args.output),
    )
    print(str(output))
    return 0


def cmd_build_final_workbook(args: argparse.Namespace) -> int:
    output = build_final_workbook(
        Path(args.stage_output),
        Path(args.confirmed_json),
        Path(args.output),
        Path(args.template) if args.template else None,
    )
    print(str(output))
    return 0


def cmd_validate_finalization_ready(args: argparse.Namespace) -> int:
    stage = validate_finalization_ready(load_stage(Path(args.stage_output)))
    rows = stage.outputs.get("workbook_rows")
    row_count = len(rows) if isinstance(rows, list) else 0
    print(f"OK finalization_ready case_id={stage.case_id} rows={row_count}")
    return 0


def cmd_build_final_workbook_from_human_review(args: argparse.Namespace) -> int:
    submission_json = Path(args.submission_json) if args.submission_json else None
    if submission_json is None and args.default_approved_after_timeout is None:
        raise ValueError(
            "build-final-workbook-from-human-review requires --submission-json or --default-approved-after-timeout"
        )
    output = build_final_workbook_from_human_review(
        Path(args.stage_output),
        submission_json,
        Path(args.confirmed_json),
        Path(args.output),
        Path(args.template) if args.template else None,
        args.default_approved_after_timeout,
    )
    print(str(output))
    return 0


def cmd_validate_workbook_content(args: argparse.Namespace) -> int:
    stage = load_stage(Path(args.stage_output))
    validate_workbook_content(stage)
    print(f"OK workbook_content case_id={stage.case_id}")
    return 0


def cmd_propose_update(args: argparse.Namespace) -> int:
    proposal = propose_knowledge_update(Path(args.feedback_file))
    write_json(Path(args.output), proposal)
    print(str(args.output))
    return 0


def cmd_build_mentor_management(args: argparse.Namespace) -> int:
    result = build_mentor_management(
        Path(args.source_root) if args.source_root else None,
        Path(args.output_root) if args.output_root else None,
        Path(args.alias_file) if args.alias_file else None,
        Path(args.template) if args.template else None,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(str(Path(result["output_root"]) / "_manifest.json"))
    return 0


def cmd_build_student_management(args: argparse.Namespace) -> int:
    result = build_student_management(
        Path(args.historical_root) if args.historical_root else None,
        Path(args.output_root) if args.output_root else None,
        Path(args.alias_file) if args.alias_file else None,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(str(Path(result["output_root"]) / "_manifest.json"))
    return 0


def cmd_build_knowledge_management(args: argparse.Namespace) -> int:
    result = build_knowledge_management(
        Path(args.historical_root) if args.historical_root else None,
        Path(args.source_root) if args.source_root else None,
        Path(args.mentor_output_root) if args.mentor_output_root else None,
        Path(args.student_output_root) if args.student_output_root else None,
        Path(args.alias_file) if args.alias_file else None,
        Path(args.template) if args.template else None,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result["mentor_management_manifest"])
        print(result["student_management_manifest"])
    return 0


def cmd_parse_daily_batch(args: argparse.Namespace) -> int:
    result = parse_daily_batch_input(Path(args.input), args.date)
    output = Path(args.output) if args.output else default_daily_run_root(args.date) / "batch_requirements.json"
    write_json(output, result)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(str(output))
    return 0


def cmd_run_daily_batch(args: argparse.Namespace) -> int:
    batch_json: Path
    if args.batch_json:
        batch_json = Path(args.batch_json)
    else:
        if not args.input or not args.date:
            raise ValueError("run-daily-batch requires --batch-json or both --input and --date")
        batch_json = Path(args.output) if args.output else default_daily_run_root(args.date) / "batch_requirements.json"
        write_json(batch_json, parse_daily_batch_input(Path(args.input), args.date))
    result = run_daily_batch(
        batch_json,
        Path(args.cases_root),
        concurrency=args.concurrency,
        auto_final_timeout=args.auto_final_timeout,
        preflight=not args.skip_preflight,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result["index_html"])
        print(str(batch_json))
        print(str(batch_json.parent / "summary.json"))
    return 0


def cmd_format_source_workbooks(args: argparse.Namespace) -> int:
    result = format_source_workbooks(
        Path(args.source_root) if args.source_root else None,
        Path(args.output_root) if args.output_root else None,
        Path(args.template) if args.template else None,
        args.in_place,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(str(result["output_root"]))
    return 0


def cmd_search_mentor_management_index(args: argparse.Namespace) -> int:
    result = search_mentor_management_index(
        Path(args.index) if args.index else None,
        args.query,
        region=args.region,
        school=args.school,
        major=args.major,
        limit=args.limit,
        match_mode=args.match,
        include_full=args.full,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for hit in result["hits"]:
            print(
                "\t".join(
                    [
                        str(hit.get("region", "")),
                        str(hit.get("school", "")),
                        str(hit.get("canonical_major", "")),
                        str(hit.get("source_row", "")),
                        str(hit.get("output_path", "")),
                    ]
                )
            )
    return 0


def cmd_check_plugin_dependencies(args: argparse.Namespace) -> int:
    result = check_required_plugins(
        plugin_json=Path(args.plugin_json) if args.plugin_json else None,
        codex_home=Path(args.codex_home) if args.codex_home else None,
    )
    if args.install and result["missing"]:
        install_required_plugins(result["missing"])
        result = check_required_plugins(
            plugin_json=Path(args.plugin_json) if args.plugin_json else None,
            codex_home=Path(args.codex_home) if args.codex_home else None,
        )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["ok"]:
        print("OK required Codex plugins installed: " + ", ".join(result["installed"]))
    else:
        print(
            "Missing required Codex plugins: "
            + ", ".join(result["missing"])
            + ". Install Browser Use and Superpowers, or rerun with --install for best-effort auto-install.",
            file=sys.stderr,
        )
    return 0 if result["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Mentor Selection Agent CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_stage = subparsers.add_parser("validate-stage")
    validate_stage.add_argument("file")
    validate_stage.set_defaults(func=cmd_validate_stage)

    validate_manifest = subparsers.add_parser("validate-manifest")
    validate_manifest.add_argument("file")
    validate_manifest.set_defaults(func=cmd_validate_manifest)

    init = subparsers.add_parser("init-case")
    init.add_argument("--case-id", required=True)
    init.add_argument("--brief-file", required=True)
    init.add_argument("--cases-root", default="cases")
    init.set_defaults(func=cmd_init_case)

    advance = subparsers.add_parser("advance")
    advance.add_argument("--manifest", required=True)
    advance.add_argument("--to-state", required=True)
    advance.add_argument("--note", default="")
    advance.set_defaults(func=cmd_advance)

    autonomous = subparsers.add_parser("enable-autonomous-mode")
    autonomous.add_argument("--manifest", required=True)
    autonomous.add_argument("--note", default="AI autonomous mentor selection command enabled")
    autonomous.set_defaults(func=cmd_enable_autonomous_mode)

    confirm = subparsers.add_parser("confirm-requirements")
    confirm.add_argument("--manifest", required=True)
    confirm.add_argument("--note", default="")
    confirm.add_argument("--actor", choices=["human", "ai_autonomous"], default="human")
    confirm.set_defaults(func=cmd_confirm_requirements)

    approve = subparsers.add_parser("approve-human-review")
    approve.add_argument("--manifest", required=True)
    approve.add_argument("--confirmed-json", required=True)
    approve.add_argument("--note", default="")
    approve.add_argument("--actor", choices=["human", "ai_autonomous"], default="human")
    approve.set_defaults(func=cmd_approve_human_review)

    scan = subparsers.add_parser("scan-headers")
    scan.add_argument("root")
    scan.add_argument("--output")
    scan.set_defaults(func=cmd_scan_headers)

    review = subparsers.add_parser("human-review-pack")
    review.add_argument("--stage-output", required=True)
    review.add_argument("--output")
    review.add_argument("--html-output")
    review.set_defaults(func=cmd_human_review_pack)

    apply_review = subparsers.add_parser("apply-human-review-submission")
    apply_review.add_argument("--stage-output", required=True)
    apply_review.add_argument("--submission-json", required=True)
    apply_review.add_argument("--output", required=True)
    apply_review.set_defaults(func=cmd_apply_human_review_submission)

    serve_review = subparsers.add_parser("serve-human-review")
    serve_review.add_argument("--stage-output", required=True)
    serve_review.add_argument("--output", required=True)
    serve_review.add_argument("--host", default="127.0.0.1")
    serve_review.add_argument("--port", type=int, default=8765)
    serve_review.set_defaults(func=cmd_serve_human_review)

    open_review = subparsers.add_parser("open-human-review")
    open_review.add_argument("--stage-output", required=True)
    open_review.add_argument("--output")
    open_review.add_argument("--session-json")
    open_review.add_argument("--host", default="127.0.0.1")
    open_review.add_argument("--port", type=int, default=0)
    open_review.add_argument("--json", action="store_true")
    open_review.set_defaults(func=cmd_open_human_review)

    build_review = subparsers.add_parser("build-human-review")
    build_review.add_argument("--case-dir", required=True)
    build_review.add_argument("--config", required=True)
    build_review.add_argument("--output")
    build_review.add_argument("--manifest")
    build_review.add_argument("--update-manifest", action="store_true")
    build_review.set_defaults(func=cmd_build_human_review)

    workbook = subparsers.add_parser("generate-workbook")
    workbook.add_argument("--stage-output", required=True)
    workbook.add_argument("--output", required=True)
    workbook.add_argument("--template")
    workbook.set_defaults(func=cmd_generate_workbook)

    finalize = subparsers.add_parser("finalize-workbook")
    finalize.add_argument("--stage-output", required=True)
    finalize.add_argument("--preview-workbook", required=True)
    finalize.add_argument("--confirmed-json", required=True)
    finalize.add_argument("--output", required=True)
    finalize.set_defaults(func=cmd_finalize_workbook)

    final_workbook = subparsers.add_parser("build-final-workbook")
    final_workbook.add_argument("--stage-output", required=True)
    final_workbook.add_argument("--confirmed-json", required=True)
    final_workbook.add_argument("--output", required=True)
    final_workbook.add_argument("--template")
    final_workbook.set_defaults(func=cmd_build_final_workbook)

    final_from_review = subparsers.add_parser("build-final-workbook-from-human-review")
    final_from_review.add_argument("--stage-output", required=True)
    final_from_review.add_argument("--submission-json")
    final_from_review.add_argument("--default-approved-after-timeout", type=int)
    final_from_review.add_argument("--confirmed-json", required=True)
    final_from_review.add_argument("--output", required=True)
    final_from_review.add_argument("--template")
    final_from_review.set_defaults(func=cmd_build_final_workbook_from_human_review)

    finalization_ready = subparsers.add_parser("validate-finalization-ready")
    finalization_ready.add_argument("--stage-output", required=True)
    finalization_ready.set_defaults(func=cmd_validate_finalization_ready)

    workbook_content = subparsers.add_parser("validate-workbook-content")
    workbook_content.add_argument("--stage-output", required=True)
    workbook_content.set_defaults(func=cmd_validate_workbook_content)

    update = subparsers.add_parser("propose-knowledge-update")
    update.add_argument("--feedback-file", required=True)
    update.add_argument("--output", required=True)
    update.set_defaults(func=cmd_propose_update)

    mentor_management = subparsers.add_parser("build-mentor-management")
    mentor_management.add_argument("--source-root")
    mentor_management.add_argument("--output-root")
    mentor_management.add_argument("--alias-file")
    mentor_management.add_argument("--template")
    mentor_management.add_argument("--json", action="store_true")
    mentor_management.set_defaults(func=cmd_build_mentor_management)

    student_management = subparsers.add_parser("build-student-management")
    student_management.add_argument("--historical-root")
    student_management.add_argument("--output-root")
    student_management.add_argument("--alias-file")
    student_management.add_argument("--json", action="store_true")
    student_management.set_defaults(func=cmd_build_student_management)

    knowledge_management = subparsers.add_parser("build-knowledge-management")
    knowledge_management.add_argument("--historical-root")
    knowledge_management.add_argument("--source-root")
    knowledge_management.add_argument("--mentor-output-root")
    knowledge_management.add_argument("--student-output-root")
    knowledge_management.add_argument("--alias-file")
    knowledge_management.add_argument("--template")
    knowledge_management.add_argument("--json", action="store_true")
    knowledge_management.set_defaults(func=cmd_build_knowledge_management)

    parse_batch = subparsers.add_parser("parse-daily-batch")
    parse_batch.add_argument("--input", required=True)
    parse_batch.add_argument("--date", required=True)
    parse_batch.add_argument("--output")
    parse_batch.add_argument("--json", action="store_true")
    parse_batch.set_defaults(func=cmd_parse_daily_batch)

    run_batch = subparsers.add_parser("run-daily-batch")
    run_batch.add_argument("--batch-json")
    run_batch.add_argument("--input")
    run_batch.add_argument("--date")
    run_batch.add_argument("--output")
    run_batch.add_argument("--cases-root", default="cases")
    run_batch.add_argument("--concurrency", type=int, default=1)
    run_batch.add_argument("--auto-final-timeout", type=int, default=120)
    run_batch.add_argument("--skip-preflight", action="store_true")
    run_batch.add_argument("--json", action="store_true")
    run_batch.set_defaults(func=cmd_run_daily_batch)

    source_format = subparsers.add_parser("format-source-workbooks")
    source_format.add_argument("--source-root")
    source_format.add_argument("--output-root")
    source_format.add_argument("--template")
    source_format.add_argument("--in-place", action="store_true")
    source_format.add_argument("--json", action="store_true")
    source_format.set_defaults(func=cmd_format_source_workbooks)

    mentor_index_search = subparsers.add_parser("search-mentor-management-index")
    mentor_index_search.add_argument("--index")
    mentor_index_search.add_argument("--query", required=True)
    mentor_index_search.add_argument("--region")
    mentor_index_search.add_argument("--school")
    mentor_index_search.add_argument("--major")
    mentor_index_search.add_argument("--limit", type=int, default=50)
    mentor_index_search.add_argument("--match", choices=["all", "any"], default="all")
    mentor_index_search.add_argument("--full", action="store_true")
    mentor_index_search.add_argument("--json", action="store_true")
    mentor_index_search.set_defaults(func=cmd_search_mentor_management_index)

    deps = subparsers.add_parser("check-plugin-dependencies")
    deps.add_argument("--plugin-json")
    deps.add_argument("--codex-home")
    deps.add_argument("--install", action="store_true")
    deps.add_argument("--json", action="store_true")
    deps.set_defaults(func=cmd_check_plugin_dependencies)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ValidationError, ValueError, RuntimeError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
