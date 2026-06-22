# -*- coding: utf-8 -*-
"""Streamlit pages for project management and project knowledge-base MVP."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st

from core.document_ingestor import save_and_ingest_document
from core.ollama_client import OllamaClient
from core.project_case_generator import ProjectCaseGenerator
from core.project_document_exporter import export_project_excel, export_project_word
from core.project_kb import search_project_chunks
from core.project_manager import ProjectManager
from core.project_profile_extractor import extract_project_profile
from core.requirement_extractor import extract_requirements_from_chunks


def ensure_current_project(manager: ProjectManager) -> Optional[str]:
    """Keep a valid current project id in Streamlit session state."""
    projects = manager.list_projects()
    current = st.session_state.get("current_project_id", "")
    if current and any(p["project_id"] == current for p in projects):
        return current
    if projects:
        st.session_state.current_project_id = projects[0]["project_id"]
        return projects[0]["project_id"]
    st.session_state.current_project_id = ""
    return None


def render_project_selector(manager: ProjectManager) -> Optional[str]:
    """Render the sidebar project selector and return the selected project id."""
    projects = manager.list_projects()
    if not projects:
        st.info("尚未创建项目，请先在“项目中心”中新建项目。")
        return None

    current = ensure_current_project(manager)
    labels = {f"{p['project_name']} ({p['project_id']})": p["project_id"] for p in projects}
    label_list = list(labels.keys())
    default_index = 0
    for idx, label in enumerate(label_list):
        if labels[label] == current:
            default_index = idx
            break
    selected_label = st.selectbox(
        "当前项目",
        label_list,
        index=default_index,
        key="project_sidebar_current_project",
    )
    selected = labels[selected_label]
    st.session_state.current_project_id = selected
    return selected


def render_project_center(manager: ProjectManager) -> None:
    """Create, select, and inspect projects."""
    st.subheader("项目中心")
    with st.form("create_project_form"):
        name = st.text_input("项目名称", key="project_center_name")
        description = st.text_area("项目说明", height=80, key="project_center_description")
        submitted = st.form_submit_button("新建项目")
        if submitted:
            try:
                row = manager.create_project(name, description)
                st.session_state.current_project_id = row["project_id"]
                st.success(f"已创建项目：{row['project_name']} ({row['project_id']})")
                st.rerun()
            except Exception as exc:
                st.error(f"创建项目失败：{exc}")

    projects = manager.list_projects()
    if projects:
        st.dataframe(pd.DataFrame(projects), use_container_width=True)
    else:
        st.info("当前没有项目。")


def render_document_upload_page(manager: ProjectManager, project_id: Optional[str]) -> None:
    """Upload project documents and write parsed chunks."""
    st.subheader("上传项目文档")
    if not project_id:
        st.info("请先创建并选择项目。")
        return

    uploaded = st.file_uploader(
        "上传 txt / md / docx / pdf",
        type=["txt", "md", "docx", "pdf"],
        accept_multiple_files=True,
        key=f"project_doc_upload_{project_id}",
    )
    if uploaded and st.button("保存并解析文档", key=f"project_doc_ingest_{project_id}"):
        for item in uploaded:
            try:
                result = save_and_ingest_document(
                    manager,
                    project_id=project_id,
                    filename=item.name,
                    content=item.getvalue(),
                )
                if result.get("warning"):
                    st.warning(f"{result['filename']}：{result['warning']}")
                st.success(
                    f"{result['filename']} 已入库，文本 {result['text_chars']} 字，"
                    f"chunks {result['chunk_count']} 个。"
                )
            except Exception as exc:
                st.error(f"{item.name} 处理失败：{exc}")

    docs = manager.list_documents(project_id)
    if docs:
        st.dataframe(pd.DataFrame(docs), use_container_width=True)
    else:
        st.info("当前项目尚未上传文档。")


def render_profile_page(
    manager: ProjectManager,
    project_id: Optional[str],
    ollama: Optional[OllamaClient],
    use_ollama: bool,
) -> None:
    """Extract and display the current project profile."""
    st.subheader("项目画像")
    if not project_id:
        st.info("请先创建并选择项目。")
        return

    project = manager.get_project(project_id) or {}
    if st.button("抽取 / 更新项目画像", key=f"project_profile_extract_{project_id}"):
        text = manager.combined_project_text(project_id)
        if not text.strip():
            st.warning("当前项目没有可解析文本，请先上传 txt、md 或 docx 文档。")
        else:
            profile = extract_project_profile(
                text,
                project_name_hint=project.get("project_name", ""),
                ollama=ollama,
                use_ollama=use_ollama,
            )
            manager.save_profile(project_id, profile)
            st.success("项目画像已更新。")

    profile = manager.get_profile(project_id)
    if profile:
        st.json(
            {
                "project_name": profile.get("project_name"),
                "domain": profile.get("domain"),
                "test_object": profile.get("test_object"),
                "main_functions": profile.get("main_functions"),
                "interfaces": profile.get("interfaces"),
                "quality_attributes": profile.get("quality_attributes"),
                "constraints": profile.get("constraints"),
            }
        )
    else:
        st.info("当前项目尚未生成画像。")


def render_requirements_page(manager: ProjectManager, project_id: Optional[str]) -> None:
    """Extract and display project requirements with source links."""
    st.subheader("需求点列表")
    if not project_id:
        st.info("请先创建并选择项目。")
        return

    if st.button("从项目文档抽取需求点", key=f"project_requirement_extract_{project_id}"):
        chunks = manager.list_chunks(project_id, limit=2000)
        if not chunks:
            st.warning("当前项目没有 chunks，请先上传并解析文档。")
        else:
            rows = extract_requirements_from_chunks(chunks)
            manager.replace_requirements(project_id, rows)
            st.success(f"已抽取 {len(rows)} 条需求点。")

    rows = manager.list_requirements(project_id)
    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True)
    else:
        st.info("当前项目尚未抽取需求点。")


def render_kb_search_page(manager: ProjectManager, project_id: Optional[str]) -> None:
    """Test keyword search against the current project's chunks."""
    st.subheader("项目知识库检索测试")
    if not project_id:
        st.info("请先创建并选择项目。")
        return

    query = st.text_input("检索关键词", key=f"project_kb_query_{project_id}")
    top_k = st.number_input("Top-K", min_value=1, max_value=20, value=5, key="project_kb_top_k")
    if st.button("检索当前项目知识库", key=f"project_kb_search_{project_id}"):
        results = search_project_chunks(manager, project_id, query, top_k=int(top_k))
        if not results:
            st.info("未检索到匹配片段。")
            return
        rows = [
            {
                "score": r.get("score"),
                "filename": r.get("filename"),
                "chunk_id": r.get("chunk_id"),
                "chunk_index": r.get("chunk_index"),
                "snippet": r.get("snippet"),
            }
            for r in results
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True)


def render_project_case_generation_page(
    manager: ProjectManager,
    project_id: Optional[str],
    ollama: Optional[OllamaClient],
    case_library: Optional[object],
    use_ollama: bool,
) -> None:
    """Generate and save test cases from the current project knowledge base."""
    st.subheader("项目用例生成")
    if not project_id:
        st.info("请先创建并选择项目。")
        return

    profile = manager.get_profile(project_id)
    if not profile:
        st.warning("当前项目尚未生成画像。建议先在“项目画像”页抽取画像。")

    requirements = manager.list_requirements(project_id)
    if not requirements:
        st.info("当前项目尚未抽取需求点，请先在“需求点列表”页抽取。")
        return

    req_labels = {
        f"{r['requirement_id']} - {str(r.get('title') or r.get('description') or '')[:60]}": r[
            "requirement_id"
        ]
        for r in requirements
    }
    selected_label = st.selectbox(
        "选择需求点",
        list(req_labels.keys()),
        key=f"project_case_req_{project_id}",
    )
    case_type = st.selectbox(
        "选择生成类型",
        ["功能测试", "性能测试", "六性测试"],
        key=f"project_case_type_{project_id}",
    )
    top_k_chunks = st.number_input(
        "项目文档片段 Top-K",
        min_value=1,
        max_value=10,
        value=5,
        key=f"project_case_top_chunks_{project_id}",
    )
    top_k_history = st.number_input(
        "历史相似用例 Top-K",
        min_value=0,
        max_value=10,
        value=5,
        key=f"project_case_top_history_{project_id}",
    )

    if st.button("生成项目测试用例", key=f"project_case_generate_{project_id}"):
        generator = ProjectCaseGenerator(
            manager=manager,
            ollama=ollama,
            case_library=case_library,
        )
        try:
            case_data = generator.generate(
                project_id=project_id,
                requirement_id=req_labels[selected_label],
                case_type=case_type,
                top_k_chunks=int(top_k_chunks),
                top_k_history=int(top_k_history),
                use_ollama=use_ollama,
            )
            st.session_state[f"project_generated_case_{project_id}"] = case_data
            st.success("测试用例已生成。")
        except Exception as exc:
            st.error(f"生成失败：{exc}")

    case_data = st.session_state.get(f"project_generated_case_{project_id}")
    if case_data:
        visible = {k: v for k, v in case_data.items() if k != "_source_chunks"}
        st.json(visible)
        if st.button("保存生成结果", key=f"project_case_save_{project_id}"):
            manager.save_generated_case(
                project_id=project_id,
                case_data=visible,
                generation_run_id=str(visible.get("generation_run_id") or ""),
                source_chunks=case_data.get("_source_chunks") or [],
            )
            st.success("已保存到 generated_cases，并写入 trace_sources。")

    saved = manager.list_generated_cases(project_id)
    if saved:
        rows = []
        for item in saved:
            case_json = item.get("case_json") or {}
            rows.append(
                {
                    "case_id": item.get("case_id"),
                    "requirement_id": item.get("requirement_id"),
                    "case_type": item.get("case_type"),
                    "generation_run_id": item.get("generation_run_id"),
                    "source_chunk_ids": item.get("source_chunk_ids"),
                    "case_name": case_json.get("case_name") or case_json.get("用例名称"),
                    "created_at": item.get("created_at"),
                }
            )
        st.dataframe(pd.DataFrame(rows), use_container_width=True)


def render_project_document_export_page(manager: ProjectManager, project_id: Optional[str]) -> None:
    """Export project-level Excel and Word testing documents."""
    st.subheader("导出测试文档")
    if not project_id:
        st.info("请先创建并选择项目。")
        return

    profile = manager.get_profile(project_id)
    requirements = manager.list_requirements(project_id)
    cases = manager.list_generated_cases(project_id)
    st.caption(
        "当前项目数据：画像 {}；需求 {} 条；已保存测试用例 {} 条。".format(
            "已生成" if profile else "未生成",
            len(requirements),
            len(cases),
        )
    )

    col1, col2 = st.columns(2)
    with col1:
        if st.button("导出项目 Excel", key=f"project_export_excel_{project_id}"):
            try:
                path = export_project_excel(manager, project_id)
                st.session_state[f"project_export_excel_path_{project_id}"] = str(path)
                st.success(f"Excel 已导出：{path}")
            except Exception as exc:
                st.error(f"Excel 导出失败：{exc}")
        excel_path = st.session_state.get(f"project_export_excel_path_{project_id}")
        if excel_path:
            path_obj = Path(excel_path)
            if path_obj.exists():
                st.download_button(
                    "下载项目 Excel",
                    path_obj.read_bytes(),
                    file_name=path_obj.name,
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"project_download_excel_{project_id}",
                )

    with col2:
        if st.button("导出 Word 初稿", key=f"project_export_word_{project_id}"):
            try:
                path = export_project_word(manager, project_id)
                st.session_state[f"project_export_word_path_{project_id}"] = str(path)
                st.success(f"Word 已导出：{path}")
            except ImportError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(f"Word 导出失败：{exc}")
        word_path = st.session_state.get(f"project_export_word_path_{project_id}")
        if word_path:
            path_obj = Path(word_path)
            if path_obj.exists():
                st.download_button(
                    "下载 Word 初稿",
                    path_obj.read_bytes(),
                    file_name=path_obj.name,
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    key=f"project_download_word_{project_id}",
                )
