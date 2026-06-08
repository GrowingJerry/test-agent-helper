# -*- coding: utf-8 -*-
"""Pydantic 资料模型：需求、场景、用例、审查、占位符等。"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class RequirementItem(BaseModel):
    """统一需求／输入项。"""

    model_config = ConfigDict(extra="ignore")

    requirement_id: str = ""
    requirement_text: str = ""
    test_object: str = ""
    scenario_name: str = ""
    scenario_environment: str = ""
    initial_condition: str = ""
    trigger_event: str = ""
    expected_behavior: str = ""
    evaluation_metrics: str = ""
    six_quality_attribute: List[str] = Field(default_factory=list)
    priority: str = "中"
    source_type: str = "requirement"  # requirement | scenario | mixed


class ScenarioItem(BaseModel):
    """场景条件，可绑定需求。"""

    model_config = ConfigDict(extra="ignore")

    scenario_id: str = ""
    requirement_id: str = ""
    scenario_name: str = ""
    scenario_environment: str = ""
    initial_condition: str = ""
    trigger_event: str = ""
    expected_behavior: str = ""
    evaluation_metrics: str = ""
    test_object: str = ""
    six_quality_attribute: List[str] = Field(default_factory=list)


class TestCaseItem(BaseModel):
    """生成的测试用例。"""

    model_config = ConfigDict(arbitrary_types_allowed=True, extra="ignore")

    case_id: str = ""
    case_name: str = ""
    requirement_id: str = ""
    requirement_text: str = ""
    requirement_tracking: str = ""
    prerequisites: str = ""
    test_input: str = ""
    assumptions_and_constraints: str = ""
    test_object: str = ""
    scenario_name: str = ""
    scenario_environment: str = ""
    initial_condition: str = ""
    trigger_event: str = ""
    six_quality_attribute: List[str] = Field(default_factory=list)
    test_type: str = ""
    test_purpose: str = ""
    test_basis: str = ""
    test_method: str = ""
    test_condition: str = ""
    test_environment: str = ""
    test_steps: List[str] = Field(default_factory=list)
    expected_results: List[str] = Field(default_factory=list)
    expected_result: str = ""
    actual_results: str = ""
    pass_status: str = ""
    issues_and_suggestions: str = ""
    evaluation_criteria: str = ""
    pass_criteria: str = ""
    record_items: List[str] = Field(default_factory=list)
    test_result_template: str = ""
    related_library_cases: List[str] = Field(default_factory=list)
    test_time: str = ""
    test_location: str = ""
    remarks: str = ""
    review_score: Optional[float] = None
    review_status: str = ""
    suggestions: str = ""


class ReviewResult(BaseModel):
    """单条用例审查结果。"""

    model_config = ConfigDict(extra="ignore")

    case_id: str = ""
    review_score: float = 0.0
    review_status: str = ""
    review_issues: List[str] = Field(default_factory=list)
    review_suggestions: List[str] = Field(default_factory=list)


class LibraryCaseItem(BaseModel):
    """本地库标准化用例。"""

    model_config = ConfigDict(extra="ignore")

    case_id: str = ""
    case_name: str = ""
    requirement_text: str = ""
    six_quality_attribute: str = ""
    test_object: str = ""
    test_type: str = ""
    test_method: str = ""
    test_condition: str = ""
    test_environment: str = ""
    test_steps: str = ""
    expected_result: str = ""
    pass_criteria: str = ""
    record_items: str = ""
    test_result_template: str = ""
    source_file: str = ""
    tags: str = ""


class PlaceholderRow(BaseModel):
    """Word 占位符联动行。"""

    model_config = ConfigDict(extra="ignore")

    doc_id: str = ""
    case_id: str = ""
    requirement_id: str = ""
    placeholder_name: str = ""
    placeholder_value: str = ""
    value_type: str = "text"
    source_sheet: str = "generated_test_cases"


class DocGenerationTask(BaseModel):
    """后续批量生成 Word 任务。"""

    model_config = ConfigDict(extra="ignore")

    doc_id: str = ""
    case_id: str = ""
    requirement_id: str = ""
    template_type: str = ""
    template_file: str = ""
    output_file: str = ""
    status: str = "pending"


class RetrievedLibraryCaseRow(BaseModel):
    """检索到的库用例与需求关联。"""

    model_config = ConfigDict(extra="ignore")

    requirement_id: str = ""
    case_id: str = ""
    library_case_id: str = ""
    library_case_name: str = ""
    similarity_score: float = 0.0
    source_file: str = ""
    matched_reason: str = ""


def requirement_to_dict(r: RequirementItem) -> Dict[str, Any]:
    """需求转为可序列化字典。"""
    d = r.model_dump()
    d["six_quality_attribute"] = ",".join(r.six_quality_attribute)
    return d


def test_case_to_dict(tc: TestCaseItem) -> Dict[str, Any]:
    """测试用例转字典（Excel 友好）。"""
    d = tc.model_dump()
    d["six_quality_attribute"] = "、".join(tc.six_quality_attribute) if tc.six_quality_attribute else ""
    d["test_steps"] = "\n".join(tc.test_steps) if isinstance(tc.test_steps, list) else str(tc.test_steps)
    d["expected_results"] = "\n".join(tc.expected_results) if isinstance(tc.expected_results, list) else str(tc.expected_results)
    d["record_items"] = "\n".join(tc.record_items) if isinstance(tc.record_items, list) else str(tc.record_items)
    d["related_library_cases"] = "、".join(tc.related_library_cases) if tc.related_library_cases else ""
    return d
