# -*- coding: utf-8 -*-
"""Generate test cases from the current project knowledge base."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from core.ollama_client import OllamaClient
from core.project_kb import search_project_chunks
from core.project_manager import ProjectManager
from core.six_quality_classifier import classify_requirement
from core.test_method_matcher import match_test_methods
from models.schemas import RequirementItem
from prompts.project_case_generation_prompt import build_project_case_prompt


CASE_TYPE_LABELS = {
    "功能测试": "功能测试",
    "性能测试": "性能测试",
    "六性测试": "六性测试",
}


def _json_text(data: Any) -> str:
    """Serialize prompt context in a compact and readable form."""
    return json.dumps(data or {}, ensure_ascii=False, indent=2)


def _format_chunks(chunks: List[Dict[str, Any]]) -> str:
    """Format project chunks with trace ids for the prompt."""
    blocks = []
    for row in chunks:
        blocks.append(
            _json_text(
                {
                    "source_document": row.get("filename", ""),
                    "source_chunk_id": row.get("chunk_id", ""),
                    "chunk_index": row.get("chunk_index", ""),
                    "content": row.get("content", "")[:1200],
                }
            )
        )
    return "\n".join(blocks) if blocks else "[]"


def _format_similar_cases(similar: List[Any]) -> str:
    """Format historical cases as reference-only context."""
    rows = []
    for item, score, reason in similar:
        rows.append(
            {
                "library_case_id": item.case_id,
                "case_name": item.case_name,
                "test_method": item.test_method,
                "test_steps": item.test_steps,
                "expected_result": item.expected_result,
                "reference_reason": reason,
                "score": score,
            }
        )
    return _json_text(rows)


def _need_confirmation(text: str) -> bool:
    """Return true when the requirement appears to lack explicit thresholds."""
    has_metric_word = any(k in text for k in ("性能", "响应", "并发", "吞吐", "时延", "不低于", "不高于"))
    has_number = bool(re.search(r"\d", text or ""))
    return has_metric_word and not has_number


def _fallback_case(
    project_id: str,
    requirement: Dict[str, Any],
    case_type: str,
    chunks: List[Dict[str, Any]],
    six_quality: List[str],
    methods: List[str],
) -> Dict[str, Any]:
    """Build a conservative rule-based case if the LLM is unavailable."""
    rid = str(requirement.get("requirement_id") or "REQ-000")
    desc = str(requirement.get("description") or requirement.get("title") or "")
    type_code = {
        "功能测试": "FUNC",
        "性能测试": "PERF",
        "六性测试": "QUAL",
    }.get(case_type, "GEN")
    source_docs = []
    source_chunk_ids = []
    for row in chunks:
        if row.get("filename") and row.get("filename") not in source_docs:
            source_docs.append(str(row.get("filename")))
        if row.get("chunk_id"):
            source_chunk_ids.append(str(row.get("chunk_id")))
    if requirement.get("source_document") and requirement.get("source_document") not in source_docs:
        source_docs.append(str(requirement.get("source_document")))
    if requirement.get("source_chunk_id") and requirement.get("source_chunk_id") not in source_chunk_ids:
        source_chunk_ids.append(str(requirement.get("source_chunk_id")))

    need_confirm = _need_confirmation(desc)
    pass_criteria = "需人工确认" if need_confirm else "按需求文档规定值判定"
    return {
        "case_id": f"TC-{project_id[-6:].upper()}-{type_code}-{rid.replace('REQ-', '')}",
        "case_name": f"{case_type}-{rid}-项目需求验证",
        "case_type": case_type,
        "requirement_id": rid,
        "test_purpose": f"验证当前项目需求“{desc[:80]}”在项目文档约束下是否满足。",
        "prerequisites": "当前项目文档中约定的测试环境、测试对象、接口和初始数据已准备完成。",
        "test_steps": [
            "依据来源文档确认本需求对应的测试对象、输入条件和约束条件。",
            "在当前项目测试环境中执行与需求描述一致的功能或质量特性操作。",
            "记录界面、接口返回、日志、监测数据或其他可观察证据。",
            "将实测结果与项目文档中的预期行为和判定准则进行比对。",
        ],
        "expected_results": [
            "测试对象进入当前项目文档规定的处理流程。",
            "输出、状态、接口返回或日志表现与需求描述一致。",
            "形成可追溯到来源片段的测试证据。",
            pass_criteria,
        ],
        "pass_criteria": pass_criteria,
        "source_document": source_docs,
        "source_chunk_ids": source_chunk_ids,
        "need_human_confirmation": need_confirm,
        "notes": "规则兜底生成；历史用例仅作为方法参考。"
        + (f" 推荐方法：{'、'.join(methods)}。" if methods else "")
        + (f" 六性：{'、'.join(six_quality)}。" if six_quality else ""),
    }


class ProjectCaseGenerator:
    """Generate a test case for one project requirement."""

    def __init__(
        self,
        manager: ProjectManager,
        ollama: Optional[OllamaClient] = None,
        case_library: Optional[Any] = None,
    ):
        self.manager = manager
        self.ollama = ollama
        self.case_library = case_library

    def generate(
        self,
        project_id: str,
        requirement_id: str,
        case_type: str,
        top_k_chunks: int = 5,
        top_k_history: int = 5,
        use_ollama: bool = True,
    ) -> Dict[str, Any]:
        """Generate a structured JSON test case using project-scoped context."""
        project = self.manager.get_project(project_id) or {}
        profile = self.manager.get_profile(project_id) or {}
        requirement = self.manager.get_requirement(project_id, requirement_id)
        if not requirement:
            raise ValueError(f"Requirement not found: {requirement_id}")

        req_text = str(requirement.get("description") or requirement.get("title") or "")
        chunks = search_project_chunks(self.manager, project_id, req_text, top_k=top_k_chunks)
        if not chunks and requirement.get("source_chunk_id"):
            chunks = [
                row
                for row in self.manager.list_chunks(project_id, limit=2000)
                if row.get("chunk_id") == requirement.get("source_chunk_id")
            ]

        req_item = RequirementItem(
            requirement_id=requirement_id,
            requirement_text=req_text,
            test_object=str(profile.get("test_object") or project.get("project_name") or ""),
        )
        six_quality = classify_requirement(req_item, use_ollama=False, client=None)
        methods = match_test_methods(req_item, six_quality)

        similar = []
        if self.case_library is not None:
            similar = self.case_library.search_similar_cases(
                query_text=req_text,
                six_filter=six_quality[0] if len(six_quality) == 1 else None,
                method_filter=None,
                scenario_keywords=str(profile.get("domain") or ""),
                top_k=top_k_history,
            )

        prompt = build_project_case_prompt(
            project_profile=_json_text(profile),
            requirement=_json_text(requirement),
            case_type=CASE_TYPE_LABELS.get(case_type, case_type),
            project_chunks=_format_chunks(chunks),
            similar_cases=_format_similar_cases(similar),
            six_quality="、".join(six_quality),
            test_methods="、".join(methods),
        )
        run_id = self.manager.create_generation_run(
            project_id=project_id,
            run_type="project_test_case",
            model_name=self.ollama.model if self.ollama else "",
            prompt_snapshot=prompt[:12000],
            status="created",
        )

        parsed = None
        if use_ollama and self.ollama is not None and self.ollama.check_connection():
            parsed = self.ollama.generate_json(prompt)
        if not isinstance(parsed, dict) or not parsed:
            parsed = _fallback_case(project_id, requirement, case_type, chunks, six_quality, methods)

        parsed["project_id"] = project_id
        parsed["requirement_id"] = str(parsed.get("requirement_id") or requirement_id)
        parsed["case_type"] = str(parsed.get("case_type") or case_type)
        if "source_chunk_ids" not in parsed:
            parsed["source_chunk_ids"] = [str(row.get("chunk_id")) for row in chunks if row.get("chunk_id")]
        if "source_document" not in parsed:
            parsed["source_document"] = [str(row.get("filename")) for row in chunks if row.get("filename")]
        if "need_human_confirmation" not in parsed:
            parsed["need_human_confirmation"] = _need_confirmation(req_text)
        parsed["generation_run_id"] = run_id
        parsed["_source_chunks"] = chunks
        return parsed
