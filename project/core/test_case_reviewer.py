# -*- coding: utf-8 -*-
"""测试用例合规审查：规则评分 + 可选 Ollama。"""
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from core.ollama_client import OllamaClient
from core.standard_kb import standard_reference_for_prompt
from models.schemas import ReviewResult, TestCaseItem
from prompts.review_prompt import build_review_prompt


def rule_review_score(tc: TestCaseItem) -> Tuple[float, List[str]]:
    """规则评分，满分 100。"""
    issues: List[str] = []
    score = 0.0

    if tc.case_id:
        score += 5
        if not re.fullmatch(r"TC-[A-Z0-9]{2,6}-\d{4}", tc.case_id):
            issues.append("case_id 建议符合 TC-[模块缩写]-[四位数字序号] 格式，或说明组织编号规则")
    else:
        issues.append("缺少 case_id")

    if tc.case_name:
        score += 5
        if len(tc.case_name.split("-")) < 4:
            issues.append("case_name 应采用 [被测模块]-[功能点]-[测试场景类型]-[序号] 三段式/四要素命名")
    else:
        issues.append("缺少 case_name")

    if tc.requirement_id:
        score += 10
    else:
        issues.append("缺少 requirement_id")

    if tc.requirement_text and len(tc.requirement_text.strip()) > 3:
        score += 10
    else:
        issues.append("需求文本过短或缺失")

    if tc.six_quality_attribute:
        score += 10
    else:
        issues.append("缺少六性类别")

    if tc.test_method and len(tc.test_method.strip()) > 1:
        score += 10
    else:
        issues.append("缺少测试方法")

    if tc.test_purpose and len(tc.test_purpose.strip()) > 5:
        score += 5
    else:
        issues.append("测试目的不明确")

    if tc.requirement_tracking:
        score += 5
    else:
        issues.append("缺少 requirement_tracking，无法体现需求双向追溯")

    if tc.prerequisites:
        score += 5
    else:
        issues.append("缺少 prerequisites，标准要求写明执行前实际达到的环境和数据状态")

    if tc.test_input:
        score += 5
        vague_words = ("有效输入", "正常输入", "合法值", "按需输入", "若干")
        if any(w in tc.test_input for w in vague_words):
            issues.append("test_input 存在模糊描述，标准要求写入具体数值或明确数据")
    else:
        issues.append("缺少 test_input")

    steps = tc.test_steps or []
    if len(steps) >= 3:
        score += 10
    else:
        issues.append("测试步骤应不少于 3 步")
    if steps and any(("并" in step and len(step) > 24) for step in steps):
        issues.append("部分测试步骤可能合并了多个动作，标准要求一步一动作")

    if tc.expected_results and len(tc.expected_results) == len(steps):
        score += 10
    elif tc.expected_results:
        issues.append("expected_results 数量应与 test_steps 逐条对应")
    elif tc.expected_result and len(tc.expected_result.strip()) > 5:
        score += 5
        issues.append("建议使用 expected_results 与 test_steps 逐条对应")
    else:
        issues.append("预期结果缺失或不可验证")

    if tc.pass_criteria and len(tc.pass_criteria.strip()) > 5:
        score += 15
    else:
        issues.append("通过准则缺失或不可判定")

    if tc.test_result_template and len(tc.test_result_template.strip()) > 5:
        score += 5
    else:
        issues.append("缺少测试结果填写模板")

    return min(score, 100.0), issues


def status_from_score(score: float) -> str:
    """根据分数给出审查结论。"""
    if score >= 90:
        return "通过"
    if score >= 80:
        return "基本通过"
    return "需修改"


def review_test_case(
    tc: TestCaseItem,
    use_ollama: bool = False,
    client: Optional[OllamaClient] = None,
) -> ReviewResult:
    """审查单条用例，写回 review_score / review_status 建议字段。"""
    score, issues = rule_review_score(tc)
    suggestions: List[str] = []

    if use_ollama and client and client.check_connection():
        try:
            text = json.dumps(tc.model_dump(), ensure_ascii=False)
            raw = client.generate_json(
                build_review_prompt(text + "\n\n测试用例书写标准全文参考：\n" + standard_reference_for_prompt(text)),
                system_prompt="只输出 JSON，不要其它文字。",
            )
            if isinstance(raw, dict):
                issues.extend([str(x) for x in raw.get("review_issues") or []])
                suggestions.extend([str(x) for x in raw.get("review_suggestions") or []])
        except Exception:
            suggestions.append("模型审查暂不可用，已采用规则审查结果。")

    if not suggestions:
        suggestions = ["可按审查问题补充步骤、准则与记录项。"]

    status = status_from_score(score)
    return ReviewResult(
        case_id=tc.case_id,
        review_score=round(score, 1),
        review_status=status,
        review_issues=issues,
        review_suggestions=suggestions,
    )


def apply_review_to_case(tc: TestCaseItem, rr: ReviewResult) -> TestCaseItem:
    """将审查结果写入用例对象。"""
    data = tc.model_dump()
    data["review_score"] = rr.review_score
    data["review_status"] = rr.review_status
    sug = ";".join(rr.review_suggestions[:10])
    data["suggestions"] = (tc.suggestions + "；" + sug) if tc.suggestions else sug
    return TestCaseItem(**data)
