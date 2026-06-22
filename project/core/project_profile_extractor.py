# -*- coding: utf-8 -*-
"""Project profile extraction with Ollama first and keyword fallback."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from core.ollama_client import OllamaClient


PROFILE_KEYS = [
    "project_name",
    "domain",
    "test_object",
    "main_functions",
    "interfaces",
    "quality_attributes",
    "constraints",
]


def _as_list(value: Any) -> List[str]:
    """Normalize a JSON value into a list of strings."""
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str):
        parts = re.split(r"[、,，;\n；]+", value)
        return [p.strip() for p in parts if p.strip()]
    return [str(value).strip()]


def _find_lines(text: str, keywords: List[str], limit: int = 8) -> List[str]:
    """Find short source lines containing any keyword."""
    rows = []
    for line in re.split(r"[\r\n]+", text or ""):
        s = re.sub(r"\s+", " ", line).strip()
        if 4 <= len(s) <= 180 and any(k in s for k in keywords):
            rows.append(s)
        if len(rows) >= limit:
            break
    return rows


def fallback_extract_profile(text: str, project_name_hint: str = "") -> Dict[str, Any]:
    """Extract a conservative profile when LLM output is unavailable."""
    name = project_name_hint.strip()
    if not name:
        m = re.search(r"(?:项目名称|系统名称|软件名称)[:：]\s*([^\n\r]{2,60})", text or "")
        name = m.group(1).strip() if m else "未命名项目"

    domain_lines = _find_lines(text, ["业务", "领域", "应用", "场景", "系统"])
    object_lines = _find_lines(text, ["测试对象", "被测", "系统", "软件", "模块"])
    function_lines = _find_lines(text, ["功能", "支持", "实现", "提供", "管理", "查询", "导入", "导出"])
    interface_lines = _find_lines(text, ["接口", "API", "协议", "报文", "通信", "HTTP", "TCP", "UDP"])
    quality_lines = _find_lines(text, ["性能", "可靠", "安全", "易用", "维护", "兼容", "效率"])
    constraint_lines = _find_lines(text, ["约束", "限制", "必须", "不得", "应当", "环境", "版本"])

    return {
        "project_name": name,
        "domain": domain_lines[0] if domain_lines else "",
        "test_object": object_lines[0] if object_lines else "",
        "main_functions": function_lines,
        "interfaces": interface_lines,
        "quality_attributes": quality_lines,
        "constraints": constraint_lines,
    }


def extract_project_profile(
    text: str,
    project_name_hint: str = "",
    ollama: Optional[OllamaClient] = None,
    use_ollama: bool = True,
) -> Dict[str, Any]:
    """Extract a project profile from project documents."""
    source = (text or "").strip()
    if use_ollama and ollama is not None and source:
        prompt = f"""请从以下项目资料中抽取项目画像，只输出合法 JSON。
字段必须包括：
project_name: 字符串
domain: 字符串
test_object: 字符串
main_functions: 字符串数组
interfaces: 字符串数组
quality_attributes: 字符串数组
constraints: 字符串数组

约束：
1. 只能依据资料内容抽取，不要编造资料中没有的性能指标或阈值。
2. 未明确的信息使用空字符串或空数组。
3. project_name 如果资料中没有明确名称，可使用这个提示：{project_name_hint}

项目资料：
{source[:18000]}
"""
        parsed = ollama.generate_json(prompt)
        if isinstance(parsed, dict):
            data = {key: parsed.get(key, "" if key in ("project_name", "domain", "test_object") else []) for key in PROFILE_KEYS}
            data["project_name"] = str(data.get("project_name") or project_name_hint or "").strip()
            data["domain"] = str(data.get("domain") or "").strip()
            data["test_object"] = str(data.get("test_object") or "").strip()
            for key in ("main_functions", "interfaces", "quality_attributes", "constraints"):
                data[key] = _as_list(data.get(key))
            return data

    return fallback_extract_profile(source, project_name_hint=project_name_hint)
