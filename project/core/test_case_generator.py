# -*- coding: utf-8 -*-
"""测试用例生成：Ollama + 规则回退。"""
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from core.case_library import CaseLibraryManager
from core.ollama_client import OllamaClient
from core.standard_kb import standard_reference_for_prompt
from core.test_method_matcher import format_methods_for_prompt, match_test_methods
from models.schemas import LibraryCaseItem, RequirementItem, TestCaseItem
from prompts.test_case_generation_prompt import build_test_case_generation_prompt


def _extract_threshold_hints(text: str) -> str:
    """从需求文本中提取与阈值相关的片段，供规则模板保留。"""
    if not text:
        return ""
    parts = []
    for m in re.finditer(r"\d+\s*秒|\d+\s*%|不低于|不高于|不少于|不晚于|不低于|不高于", text):
        parts.append(m.group(0))
    return "；".join(parts[:8])


def _infer_case_type(text: str) -> str:
    """Infer normal/boundary/exception scenario label from requirement text."""
    s = text or ""
    if any(k in s for k in ("边界", "上限", "下限", "最大", "最小", "范围")):
        return "边界_需求边界"
    if any(k in s for k in ("异常", "无效", "错误", "失败", "非法", "超时", "为空", "不得")):
        return "异常_约束违反"
    return "正常_需求符合"


def _compact_module_name(req: RequirementItem) -> str:
    """Pick a readable module name for case_name."""
    source = req.test_object or req.scenario_name or "被测系统"
    return re.split(r"[，,、\s/]+", source.strip())[0] or "被测系统"


def _module_code(req: RequirementItem) -> str:
    """Return a stable ASCII module code for case_id."""
    source = req.test_object or req.scenario_name or "SYS"
    letters = "".join(re.findall(r"[A-Za-z]", source)).upper()
    return (letters[:6] or "SYS")


def _rule_based_test_case(
    req: RequirementItem,
    six_categories: List[str],
    methods: List[str],
    similar: List[Tuple[LibraryCaseItem, float, str]],
    case_seq: int,
) -> TestCaseItem:
    """Ollama 不可用时的规则模板用例。"""
    rid = req.requirement_id or "REQ-000"
    module_name = _compact_module_name(req)
    module_code = _module_code(req)
    case_type = _infer_case_type(req.requirement_text)
    cid = f"TC-{module_code}-{case_seq:04d}"
    case_name = f"{module_name}-需求验证-{case_type}-{case_seq:03d}"
    meth_str = "、".join(methods) if methods else "功能验证测试"
    six_str = "、".join(six_categories) if six_categories else "可靠性"
    lib_ids = [s[0].case_id for s in similar[:5]]

    steps = [
        "确认被测软件已部署至约定测试环境，测试数据已按先决条件初始化。",
        "在被测系统对应功能入口配置本用例测试输入，并触发与需求相关的功能操作。",
        "记录界面显示、日志、接口返回或监测数据等可观察证据。",
        "将实测证据与本用例预期结果、通过准则逐项比对并填写测试结果。",
    ]
    expected_results = [
        "测试环境、软件版本、测试数据和记录表单均处于可执行状态。",
        "系统进入需求对应的处理流程，未出现无关异常中断。",
        "形成可追溯的截图、日志、接口返回或监测数据记录。",
        "测试结论可根据通过准则判定为通过或不通过。",
    ]

    thresh = _extract_threshold_hints(req.requirement_text)
    pass_criteria = (
        "满足需求中明确给出的指标与阈值（如：{}）。".format(thresh)
        if thresh
        else "满足需求规定值；无明确定量指标时按测试大纲规定判定。"
    )

    record_items = [
        "测试时间、地点、执行人",
        "环境参数与初始状态确认记录",
        "关键步骤截图或日志摘录",
        "监测数据与异常说明",
    ]

    result_template = "\n".join(
        [
            "【测试结果】□通过 □不通过",
            "【实测数据摘要】______________________________",
            "【与预期差异说明】____________________________",
            "【审核签字】__________ 日期：__________",
        ]
    )

    return TestCaseItem(
        case_id=cid,
        case_name=case_name,
        requirement_id=rid,
        requirement_text=req.requirement_text,
        requirement_tracking=rid,
        prerequisites=(
            "测试环境已按测试大纲完成校验；被测软件版本、测试账号/数据、"
            "配套工具和记录表单已准备完成。"
        ),
        test_input=(
            "按需求文档提供的输入数据执行；若需求未给出具体取值，"
            "需在正式执行前由测试大纲或需求澄清记录确定。"
        ),
        assumptions_and_constraints=(
            "假设：测试环境和外部接口处于可用状态。约束：不编造需求未给出的阈值、"
            "字段长度或业务取值，缺失信息需经需求澄清后补充。"
        ),
        test_object=req.test_object or "被测系统",
        scenario_name=req.scenario_name,
        scenario_environment=req.scenario_environment,
        initial_condition=req.initial_condition,
        trigger_event=req.trigger_event,
        six_quality_attribute=six_categories,
        test_type="功能与通用质量特性验证",
        test_purpose="验证需求“{}”在约定场景与环境下的符合性。".format(
            (req.requirement_text or "")[:80]
        ),
        test_basis="GJB/Z 141、GJB 438C、GJB 5000B、GJB 9001C（原则性引用，不虚构条款号）",
        test_method=meth_str,
        test_condition=req.initial_condition or "按测试大纲规定的正常/约定条件",
        test_environment=req.scenario_environment or "实验室或现场约定环境",
        test_steps=steps,
        expected_results=expected_results,
        expected_result="系统行为与需求描述一致，可观测证据完整，无未处理的异常状态。",
        pass_criteria=pass_criteria,
        record_items=record_items,
        test_result_template=result_template,
        related_library_cases=lib_ids,
        suggestions="建议结合项目测试大纲细化步骤与记录表单字段。",
    )


def _parse_list(val: Any) -> List[str]:
    """解析字符串或列表为字符串列表。"""
    if val is None:
        return []
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    s = str(val).strip()
    if not s:
        return []
    if "\n" in s:
        return [line.strip() for line in s.splitlines() if line.strip()]
    return [s]


def _dict_to_test_case(data: Dict[str, Any], fallback_req: RequirementItem) -> TestCaseItem:
    """将模型或解析得到的字典转为 TestCaseItem。"""
    six = data.get("six_quality_attribute")
    if isinstance(six, str):
        six_list = [x.strip() for x in re.split(r"[、,，]", six) if x.strip()]
    elif isinstance(six, list):
        six_list = [str(x).strip() for x in six]
    else:
        six_list = fallback_req.six_quality_attribute or []

    return TestCaseItem(
        case_id=str(data.get("case_id") or "").strip(),
        case_name=str(data.get("case_name") or "").strip(),
        requirement_id=str(data.get("requirement_id") or fallback_req.requirement_id),
        requirement_text=str(data.get("requirement_text") or fallback_req.requirement_text),
        requirement_tracking=str(data.get("requirement_tracking") or ""),
        prerequisites=str(data.get("prerequisites") or ""),
        test_input=str(data.get("test_input") or ""),
        assumptions_and_constraints=str(data.get("assumptions_and_constraints") or ""),
        test_object=str(data.get("test_object") or fallback_req.test_object or ""),
        scenario_name=str(data.get("scenario_name") or fallback_req.scenario_name or ""),
        scenario_environment=str(data.get("scenario_environment") or fallback_req.scenario_environment or ""),
        initial_condition=str(data.get("initial_condition") or fallback_req.initial_condition or ""),
        trigger_event=str(data.get("trigger_event") or fallback_req.trigger_event or ""),
        six_quality_attribute=six_list,
        test_type=str(data.get("test_type") or ""),
        test_purpose=str(data.get("test_purpose") or ""),
        test_basis=str(data.get("test_basis") or ""),
        test_method=str(data.get("test_method") or ""),
        test_condition=str(data.get("test_condition") or ""),
        test_environment=str(data.get("test_environment") or ""),
        test_steps=_parse_list(data.get("test_steps")),
        expected_results=_parse_list(data.get("expected_results")),
        expected_result=str(data.get("expected_result") or ""),
        actual_results=str(data.get("actual_results") or ""),
        pass_status=str(data.get("pass_status") or ""),
        issues_and_suggestions=str(data.get("issues_and_suggestions") or ""),
        evaluation_criteria=str(data.get("evaluation_criteria") or ""),
        pass_criteria=str(data.get("pass_criteria") or ""),
        record_items=_parse_list(data.get("record_items")),
        test_result_template=str(data.get("test_result_template") or ""),
        related_library_cases=_parse_list(data.get("related_library_cases")),
        test_time=str(data.get("test_time") or ""),
        test_location=str(data.get("test_location") or ""),
        remarks=str(data.get("remarks") or ""),
        suggestions=str(data.get("suggestions") or ""),
    )


def format_similar_cases_for_prompt(similar: List[Tuple[LibraryCaseItem, float, str]]) -> str:
    """将相似用例格式化为提示词片段。"""
    blocks = []
    for item, score, reason in similar:
        blocks.append(
            json.dumps(
                {
                    "library_case_id": item.case_id,
                    "case_name": item.case_name,
                    "requirement_text": item.requirement_text,
                    "six_quality_attribute": item.six_quality_attribute,
                    "test_method": item.test_method,
                    "test_steps": item.test_steps,
                    "expected_result": item.expected_result,
                    "pass_criteria": item.pass_criteria,
                    "similarity_hint": reason,
                },
                ensure_ascii=False,
            )
        )
    return "\n".join(blocks) if blocks else "（无相似历史用例）"


class TestCaseGenerator:
    """测试用例生成器。"""

    def __init__(self, ollama: Optional[OllamaClient] = None):
        self.ollama = ollama

    def generate(
        self,
        req: RequirementItem,
        six_categories: List[str],
        library: Optional[CaseLibraryManager],
        top_k: int,
        use_ollama: bool,
        case_seq: int = 1,
        reference_standards: str = "GJB/Z 141、GJB 438C、GJB 5000B、GJB 9001C",
        template_type: str = "测试用例",
        global_scenario: str = "",
        writing_standard: str = "",
    ) -> TestCaseItem:
        """
        生成单条测试用例。
        template_type 预留：测试用例|测试说明|测试记录|测试报告
        global_scenario: 全局场景输入，应用于所有需求
        """
        methods = match_test_methods(req, six_categories)
        similar: List[Tuple[LibraryCaseItem, float, str]] = []
        if library:
            q = " ".join(
                [
                    req.requirement_text or "",
                    req.evaluation_metrics or "",
                    req.scenario_environment or "",
                ]
            )
            six_f = six_categories[0] if len(six_categories) == 1 else ""
            similar = library.search_similar_cases(
                query_text=q,
                six_filter=six_f or None,
                method_filter=None,
                scenario_keywords=req.scenario_environment or "",
                top_k=top_k,
            )

        similar_text = format_similar_cases_for_prompt(similar)
        six_str = "、".join(six_categories)
        standard_text = writing_standard or standard_reference_for_prompt(
            " ".join([req.requirement_text or "", req.test_object or "", six_str, "测试用例 名称 编号 步骤 预期结果"])
        )

        if use_ollama and self.ollama and self.ollama.check_connection():
            if global_scenario:
                scenario_input = global_scenario
            else:
                scenario_input = "; ".join(filter(None, [
                    req.scenario_name,
                    req.scenario_environment,
                    req.initial_condition,
                    req.trigger_event,
                ]))
            user_p = build_test_case_generation_prompt(
                requirement_id=req.requirement_id,
                requirement_text=req.requirement_text,
                test_object=req.test_object,
                scenario_input=scenario_input,
                six_quality_attribute=six_str,
                test_method=format_methods_for_prompt(methods),
                similar_cases=similar_text,
                reference_standards=reference_standards,
                writing_standard=standard_text,
            )
            print(user_p)
            sys_p = "你只输出合法 JSON 对象，键名必须与用户要求一致。"
            parsed = self.ollama.generate_json(user_p, system_prompt=sys_p)
            print(parsed)
            if isinstance(parsed, dict) and parsed:
                tc = _dict_to_test_case(parsed, req)
                if not tc.case_id:
                    tc.case_id = f"TC-{_module_code(req)}-{case_seq:04d}"
                if not tc.case_name:
                    tc.case_name = f"{_compact_module_name(req)}-需求验证-{_infer_case_type(req.requirement_text)}-{case_seq:03d}"
                if not tc.requirement_tracking:
                    tc.requirement_tracking = req.requirement_id
                if not tc.related_library_cases:
                    tc.related_library_cases = [s[0].case_id for s in similar[:5]]
                return tc

        return _rule_based_test_case(req, six_categories, methods, similar, case_seq)
