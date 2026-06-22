# -*- coding: utf-8 -*-
"""
基于 Ollama 与本地测试用例库的六性测试用例与文档数据生成系统 — Streamlit 前端。
运行方式：在 project 目录下执行  streamlit run app.py
"""
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import settings
from config.settings import (
    DEFAULT_CASE_LIBRARY_DB,
    ENABLE_CASE_LIBRARY as ENV_ENABLE_LIB,
    ENABLE_OLLAMA as ENV_ENABLE_OLLAMA,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    TOP_K_CASES,
    UPLOADS_DIR,
)
from core.case_library import CaseLibraryManager
from core.excel_exporter import (
    export_coverage_matrix_only,
    export_full_workbook,
    export_placeholders_only,
    export_test_cases_only,
    export_trace_matrix_only,
)
from core.requirement_parser import (
    parse_plain_text,
)
from core.document_parser import parse_requirement_file
from core.scenario_parser import (
    bind_scenario_to_requirement,
    parse_scenarios_excel,
    scenario_from_form,
    scenario_to_requirement_like,
)
from core.six_quality_classifier import RULE_KEYWORDS, classify_requirement
from core.standard_kb import STANDARD_DOCX, standard_full_reference
from core.test_case_generator import TestCaseGenerator
from core.test_case_reviewer import apply_review_to_case, review_test_case
from core.test_method_matcher import match_test_methods
from models.schemas import RequirementItem, ReviewResult, ScenarioItem, TestCaseItem
from core.ollama_client import OllamaClient
from core.project_manager import ProjectManager
from ui.project_pages import (
    ensure_current_project,
    render_document_upload_page,
    render_kb_search_page,
    render_project_case_generation_page,
    render_project_document_export_page,
    render_profile_page,
    render_project_center,
    render_project_selector,
    render_requirements_page,
)


def _req_from_state(d: Dict[str, Any]) -> RequirementItem:
    """从 session 字典恢复 RequirementItem。"""
    return RequirementItem(**d)


def _req_to_state(r: RequirementItem) -> Dict[str, Any]:
    """RequirementItem 转为可放入 session 的字典。"""
    return r.model_dump()


def get_library_manager(db_path: Path) -> CaseLibraryManager:
    """获取或创建用例库管理器。"""
    return CaseLibraryManager(db_path)


def main() -> None:
    """Streamlit 主界面。"""
    st.set_page_config(page_title="测试用例与文档数据生成", layout="wide")
    st.title("基于 Ollama 与本地测试用例库的测试用例与文档数据生成系统")


    # session 初始化
    project_mgr = ProjectManager()

    if "requirements" not in st.session_state:
        st.session_state.requirements = []  # type: List[Dict]
    if "scenarios" not in st.session_state:
        st.session_state.scenarios = []  # type: List[Dict]
    if "six_map" not in st.session_state:
        st.session_state.six_map = {}  # type: Dict[str, List[str]]
    if "test_cases" not in st.session_state:
        st.session_state.test_cases = []  # type: List[Dict]
    if "reviews" not in st.session_state:
        st.session_state.reviews = []  # type: List[Dict]
    if "ollama_error" not in st.session_state:
        st.session_state.ollama_error = ""
    if "current_project_id" not in st.session_state:
        st.session_state.current_project_id = ""
        ensure_current_project(project_mgr)

    with st.sidebar:
        st.header("系统设置")
        ollama_url = st.text_input("Ollama 地址", value=OLLAMA_BASE_URL)
        use_ollama = st.checkbox("启用 Ollama", value=ENV_ENABLE_OLLAMA)
        
        client: Optional[OllamaClient] = None
        model_options = []
        if use_ollama:
            client = OllamaClient(base_url=ollama_url, model=OLLAMA_MODEL)
            if client.check_connection():
                model_options = client.list_models()
                st.success("Ollama 服务可达")
                st.session_state.ollama_error = ""
            else:
                st.warning("无法连接 Ollama，将使用规则模板生成用例")
                st.session_state.ollama_error = "无法连接 Ollama，请检查服务是否启动。"
        
        if model_options:
            default_model = OLLAMA_MODEL if OLLAMA_MODEL in model_options else model_options[0]
            ollama_model = st.selectbox("选择模型", model_options, index=model_options.index(default_model))
        else:
            ollama_model = st.text_input("Ollama 模型", value=OLLAMA_MODEL)
        
        use_library = st.checkbox("启用本地测试用例库", value=ENV_ENABLE_LIB)
        top_k = st.number_input("Top-K 相似用例", min_value=1, max_value=20, value=TOP_K_CASES)
        db_path = st.text_input("用例库 SQLite 路径", value=str(DEFAULT_CASE_LIBRARY_DB))
        use_ollama_review = st.checkbox("审查时启用 Ollama（可选）", value=False)

        st.divider()
        st.markdown("**路径** 输出目录：`outputs/`")

    with st.sidebar:
        st.divider()
        st.header("项目级知识库")
        render_project_selector(project_mgr)

    current_project_id = st.session_state.get("current_project_id") or None

    lib_mgr: Optional[CaseLibraryManager] = None
    if use_library:
        try:
            lib_mgr = get_library_manager(Path(db_path))
            st.sidebar.info("用例库记录数：{}".format(lib_mgr.count_cases()))
        except Exception as e:
            st.sidebar.error("用例库初始化失败：{}".format(e))
            lib_mgr = None

    tabs = st.tabs(
        [
            "项目中心",
            "上传项目文档",
            "项目画像",
            "需求点列表",
            "项目知识库检索测试",
            "项目用例生成",
            "导出测试文档",
            "需求输入",
            "用例库管理",
            "六性与测试方法",
            "用例生成",
            "合规审查",
            "Excel 导出",
        ]
    )

    with tabs[0]:
        render_project_center(project_mgr)

    with tabs[1]:
        render_document_upload_page(project_mgr, current_project_id)

    with tabs[2]:
        profile_ollama = OllamaClient(base_url=ollama_url, model=ollama_model) if use_ollama else None
        render_profile_page(project_mgr, current_project_id, profile_ollama, use_ollama=use_ollama)

    with tabs[3]:
        render_requirements_page(project_mgr, current_project_id)

    with tabs[4]:
        render_kb_search_page(project_mgr, current_project_id)

    with tabs[5]:
        case_ollama = OllamaClient(base_url=ollama_url, model=ollama_model) if use_ollama else None
        render_project_case_generation_page(
            project_mgr,
            current_project_id,
            case_ollama,
            lib_mgr if use_library else None,
            use_ollama=use_ollama,
        )

    with tabs[6]:
        render_project_document_export_page(project_mgr, current_project_id)

    # —— 需求输入 ——
    with tabs[7]:
        st.subheader("需求输入")
        col1, col2 = st.columns(2)
        with col1:
            raw_text = st.text_area("粘贴多条需求（每行一条）", height=200)
            test_object_default = st.text_input("默认测试对象（可选）", value="被测系统")
        with col2:
            f = st.file_uploader("上传需求文档 txt / xlsx / docx / doc", type=["txt", "xlsx", "docx", "doc"])
            with st.expander("当前测试用例书写标准来源", expanded=False):
                standard_text = standard_full_reference()
                st.caption("来源：{}；已加载 {} 字。生成与审查将按该标准全文/相关章节作为依据。".format(STANDARD_DOCX, len(standard_text)))
                st.text(standard_text[:4000])
            if st.button("从文本解析需求"):
                items = parse_plain_text(raw_text, test_object=test_object_default)
                st.session_state.requirements = [_req_to_state(x) for x in items]
                st.success("已解析 {} 条".format(len(items)))
            if f is not None:
                save_dir = UPLOADS_DIR
                save_dir.mkdir(parents=True, exist_ok=True)
                p = save_dir / f.name
                p.write_bytes(f.getvalue())
                items = parse_requirement_file(p, test_object=test_object_default)
                if st.button("从上传文件导入需求"):
                    st.session_state.requirements = [_req_to_state(x) for x in items]
                    st.success("已导入 {} 条".format(len(items)))

        st.divider()
        st.subheader("场景输入（应用于所有需求）")
        scenario_input = st.text_area(
            "场景描述",
            height=150,
            placeholder="请输入项目场景描述，例如：正常数据导入场景；内网环境；系统已启动；用户点击导入按钮",
            help="此场景描述将应用于所有需求的测试用例生成"
        )
        if scenario_input:
            st.session_state.scenario_input = scenario_input
        else:
            st.session_state.scenario_input = ""

        if st.session_state.requirements:
            df = pd.DataFrame(st.session_state.requirements)
            st.dataframe(df, use_container_width=True)

    # —— 用例库 ——
    with tabs[8]:
        st.subheader("本地测试用例库")
        if not use_library or lib_mgr is None:
            st.info("请在侧栏启用用例库并确保初始化成功")
        else:
            uf = st.file_uploader("上传用例库 Excel / CSV / JSON", type=["xlsx", "csv", "json"])
            if uf:
                up = UPLOADS_DIR / uf.name
                UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
                up.write_bytes(uf.getvalue())
                if st.button("导入到 SQLite"):
                    n = 0
                    name = uf.name.lower()
                    if name.endswith(".xlsx"):
                        n = lib_mgr.import_excel(up)
                    elif name.endswith(".csv"):
                        n = lib_mgr.import_csv(up)
                    else:
                        n = lib_mgr.import_json(up)
                    st.success("导入完成，条数：{}，当前总数：{}".format(n, lib_mgr.count_cases()))

            kw = st.text_input("检索关键词")
            six_f = st.selectbox("六性过滤（可选）", [""] + list(RULE_KEYWORDS.keys()))
            if st.button("检索 Top-K"):
                items = lib_mgr.search_similar_cases(
                    query_text=kw,
                    six_filter=six_f or None,
                    method_filter=None,
                    scenario_keywords="",
                    top_k=int(top_k),
                )
                rows = []
                for it, sc, rs in items:
                    rows.append(
                        {
                            "case_id": it.case_id,
                            "case_name": it.case_name,
                            "score": sc,
                            "reason": rs,
                            "test_method": it.test_method,
                        }
                    )
                st.dataframe(pd.DataFrame(rows), use_container_width=True)

    # —— 六性与测试方法 ——
    with tabs[9]:
        st.subheader("六性分类与测试方法匹配")
        if not st.session_state.requirements:
            st.info("请先在“需求输入”中添加需求")
        else:
            if st.button("执行自动分类（规则 + 可选 Ollama）"):
                ollama_client = OllamaClient(base_url=ollama_url, model=ollama_model) if use_ollama else None
                sm = {}
                for d in st.session_state.requirements:
                    r = _req_from_state(d)
                    cats = classify_requirement(r, use_ollama=use_ollama, client=ollama_client)
                    sm[r.requirement_id] = cats
                st.session_state.six_map = sm
                st.success("分类完成")

            rows = []
            for d in st.session_state.requirements:
                r = _req_from_state(d)
                auto = st.session_state.six_map.get(r.requirement_id) or classify_requirement(
                    r, use_ollama=False, client=None
                )
                cur = st.session_state.six_map.get(r.requirement_id, auto)
                methods = match_test_methods(r, cur)
                rows.append(
                    {
                        "requirement_id": r.requirement_id,
                        "requirement_text": (r.requirement_text or "")[:80]
                        + ("..." if len(r.requirement_text or "") > 80 else ""),
                        "six_quality": "、".join(cur),
                        "test_methods": "、".join(methods),
                    }
                )
            edited = st.data_editor(
                pd.DataFrame(rows),
                column_config={"requirement_text": st.column_config.TextColumn(width="large")},
                num_rows="dynamic",
                key="six_editor",
            )
            if st.button("保存手动修改的六性分类"):
                for _, row in edited.iterrows():
                    rid = row["requirement_id"]
                    six_str = row.get("six_quality") or ""
                    parsed = [x.strip() for x in re.split(r"[,，、]", six_str) if x.strip()]
                    if parsed:
                        st.session_state.six_map[rid] = parsed
                st.success("已保存")

    # —— 用例生成 ——
    with tabs[10]:
        st.subheader("测试用例生成")
        gen = TestCaseGenerator(ollama=OllamaClient(base_url=ollama_url, model=ollama_model) if use_ollama else None)
        colg1, colg2 = st.columns(2)
        with colg1:
            if st.button("批量生成（全部需求）"):
                cases_out: List[TestCaseItem] = []
                seq = 1
                global_scenario = st.session_state.get("scenario_input", "")
                for d in st.session_state.requirements:
                    r = _req_from_state(d)
                    six = st.session_state.six_map.get(r.requirement_id) or classify_requirement(r, False, None)
                    tc = gen.generate(
                        r,
                        six_categories=six,
                        library=lib_mgr if use_library else None,
                        top_k=int(top_k),
                        use_ollama=use_ollama and gen.ollama is not None,
                        case_seq=seq,
                        global_scenario=global_scenario,
                    )
                    cases_out.append(tc)
                    seq += 1
                st.session_state.test_cases = [c.model_dump() for c in cases_out]
                outp = settings.OUTPUT_JSON_DIR / "generated_test_cases.json"
                outp.write_text(json.dumps(st.session_state.test_cases, ensure_ascii=False, indent=2), encoding="utf-8")
                st.success("已生成 {} 条，JSON 已写入 {}".format(len(cases_out), outp))
        with colg2:
            one_id = st.text_input("单条需求编号", placeholder="REQ-001")
            if st.button("仅生成该条"):
                target = None
                for d in st.session_state.requirements:
                    if d.get("requirement_id") == one_id.strip():
                        target = _req_from_state(d)
                        break
                if not target:
                    st.error("未找到该需求")
                else:
                    global_scenario = st.session_state.get("scenario_input", "")
                    six = st.session_state.six_map.get(target.requirement_id) or classify_requirement(
                        target, False, None
                    )
                    tc = gen.generate(
                        target,
                        six_categories=six,
                        library=lib_mgr if use_library else None,
                        top_k=int(top_k),
                        use_ollama=use_ollama and gen.ollama is not None,
                        case_seq=1,
                        global_scenario=global_scenario,
                    )
                    others = [TestCaseItem(**x) for x in st.session_state.test_cases if x.get("case_id") != tc.case_id]
                    others.append(tc)
                    st.session_state.test_cases = [c.model_dump() for c in others]
                    st.success("已更新用例 {}".format(tc.case_id))

        if st.session_state.test_cases:
            st.json(st.session_state.test_cases[:2] if len(st.session_state.test_cases) > 2 else st.session_state.test_cases)
            st.dataframe(pd.DataFrame(st.session_state.test_cases), use_container_width=True)

    # —— 审查 ——
    with tabs[11]:
        st.subheader("合规审查")
        ollama_rev = OllamaClient(base_url=ollama_url, model=ollama_model) if use_ollama_review else None
        if st.button("审查全部用例"):
            revs: List[ReviewResult] = []
            new_cases: List[TestCaseItem] = []
            for d in st.session_state.test_cases:
                tc = TestCaseItem(**d)
                rr = review_test_case(tc, use_ollama=use_ollama_review, client=ollama_rev)
                revs.append(rr)
                new_cases.append(apply_review_to_case(tc, rr))
            st.session_state.reviews = [r.model_dump() for r in revs]
            st.session_state.test_cases = [c.model_dump() for c in new_cases]
            st.success("审查完成")
        if st.session_state.reviews:
            st.dataframe(pd.DataFrame(st.session_state.reviews), use_container_width=True)

    # —— Excel 导出 ——
    with tabs[12]:
        st.subheader("Excel 导出")
        reqs = [_req_from_state(x) for x in st.session_state.requirements]
        tcs = [TestCaseItem(**x) for x in st.session_state.test_cases]
        revs = [ReviewResult(**x) for x in st.session_state.reviews]
        scenarios = [ScenarioItem(**x) for x in st.session_state.scenarios]

        if st.button("导出 test_document_data.xlsx（完整工作簿）"):
            path = export_full_workbook(
                reqs, tcs, revs, scenarios=scenarios if scenarios else None, library=lib_mgr
            )
            st.success("已写入：{}".format(path))
            st.session_state["_full_xlsx_bytes"] = path.read_bytes()
            st.session_state["_full_xlsx_name"] = path.name
        if st.session_state.get("_full_xlsx_bytes"):
            st.download_button(
                "下载完整工作簿",
                st.session_state["_full_xlsx_bytes"],
                file_name=st.session_state.get("_full_xlsx_name", "test_document_data.xlsx"),
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="dl_full_wb",
            )

        c1, c2 = st.columns(2)
        with c1:
            if st.button("导出 test_cases.xlsx"):
                p = export_test_cases_only(tcs)
                st.caption(str(p))
        with c2:
            if st.button("导出 document_placeholders.xlsx"):
                p = export_placeholders_only(tcs)
                st.caption(str(p))
        if st.button("导出 requirement_trace_matrix.xlsx"):
            p = export_trace_matrix_only(reqs, tcs)
            st.caption(str(p))
        if st.button("导出 six_quality_coverage_matrix.xlsx"):
            p = export_coverage_matrix_only(reqs, tcs)
            st.caption(str(p))

    if st.session_state.ollama_error:
        st.error(st.session_state.ollama_error)


if __name__ == "__main__":
    main()
