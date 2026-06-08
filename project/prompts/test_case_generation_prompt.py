# -*- coding: utf-8 -*-
"""测试用例生成提示词模板。"""


def build_test_case_generation_prompt(
    requirement_id: str,
    requirement_text: str,
    test_object: str,
    scenario_input: str = "",
    six_quality_attribute: str = "",
    test_method: str = "",
    similar_cases: str = "",
    project_overview: str = "",
    reference_standards: str = "GJB/Z 141、GJB 438C、GJB 5000B、GJB 9001C",
) -> str:
    """组装发给模型的用户提示词。"""
    return f"""你是一名军用软件与装备测试文档编制专家，也是一名测试开发工程师。
请根据需求点、场景条件、六性类别、推荐测试方法和相似历史测试用例，生成规范测试用例。
要求：
1. 输出必须是严格 JSON 对象（单个用例），不要 Markdown 代码块，不要额外说明；
2. 不得编造不存在的指标；
3. 不得虚构具体标准条款号；
4. 测试步骤必须可执行；
5. 通过准则必须可判定；
6. 测试结果必须是可填写模板；
7. 优先复用历史测试用例的结构和表达方式，但必须结合当前需求改写；
8. 只生成软件质量、通用质量特性、六性测试、性能测试、场景仿真测试和测试文档相关内容；
9. 如果需求没有给出具体阈值，不得自行编造阈值；通过准则可写为“满足需求规定值”或“按测试大纲规定判定”。

输入包括：
项目概述：{project_overview}
本项目的场景是：{scenario_input}
需求编号：{requirement_id}
需求文本：{requirement_text}
测试对象：{test_object}
六性类别：{six_quality_attribute}
推荐测试方法：{test_method}
相似历史用例：{similar_cases}
参考标准：{reference_standards}

请生成 JSON 字段（全部为字符串或字符串数组，其中 test_steps、expected_results、record_items、related_library_cases 为字符串数组）：
case_name
case_id
requirement_tracking
prerequisites
test_input
assumptions_and_constraints
test_steps
expected_results
actual_results
pass_status
issues_and_suggestions
evaluation_criteria
test_time
test_location
remarks
test_type
test_purpose
test_basis
test_method
test_condition
test_environment
pass_criteria
record_items
related_library_cases
suggestions
"""
