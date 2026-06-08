# 基于 Ollama 与本地测试用例库的六性测试用例与文档数据生成系统

本专案为**本地化**测试文档数据生成工具：以**标准化 Excel** 为中间产物，便于后续透过 Word 占位符模板批量生成测试大纲、测试说明、测试记录与测试报告。系统可接入本地 **Ollama** 大模型，并结合 **SQLite** 测试用例库（关键词 + **FTS5** 检索）辅助生成六性／性能相关测试用例。

**用途声明**：仅用于软件质量、装备通用质量特性、六性测试、性能测试、测试文档编制、测试用例设计与合规性审查；不生成作战使用、打击效果等敏感内容。

---

## 1. 项目介绍

主要能力：

- 接入本地 Ollama（`/api/chat`），支援严格 JSON 输出与容错解析。
- 需求／场景输入、规则 + 可选模型辅助的**六性／性能**分类。
- 依需求与类别**匹配推荐测试方法**。
- 从本地库（Excel／CSV／JSON）导入用例，**检索相似用例**并作为生成参考。
- **规则审查**与可选 **Ollama 审查**；输出多 Sheet **Excel**（含 `document_placeholders` 供 Word 联动）。
- 预留 RAG、向量检索、docx 批量渲染等扩展接口（见 `rag/`）。

---

## 2. 环境安装

建议使用 **Python 3.8** 与独立虚拟环境（避免与 Anaconda 全域包冲突）：

```bash
conda create -n sixqa python=3.8
conda activate sixqa
cd project
pip install -r requirements.txt
```

依赖：`streamlit`、`numpy`（钉选 `<2` 以利与现有科学计算栈相容）、`pandas`、`openpyxl`、`pydantic` v2、`requests`、`python-dotenv`。

---

## 3. Ollama 安装与启动

1. 安装 [Ollama](https://ollama.com/) 并启动服务（预设 `http://localhost:11434`）。
2. 拉取模型（示例）：

```bash
ollama pull qwen3:8b
ollama pull nomic-embed-text
```

3. 确认服务：`curl http://localhost:11434/api/tags` 或在浏览器访问 Ollama 文档页。

---

## 4. 配置 `.env`

复制 `project/.env.example` 为 `project/.env`，按需修改：

| 变量 | 说明 |
|------|------|
| `OLLAMA_BASE_URL` | 默认 `http://localhost:11434` |
| `OLLAMA_MODEL` | 默认 `qwen3:8b` |
| `OLLAMA_EMBED_MODEL` | 预留向量，`nomic-embed-text` |
| `OLLAMA_TIMEOUT` | 秒，默认 120 |
| `ENABLE_OLLAMA` | 是否启用模型生成 |
| `ENABLE_CASE_LIBRARY` | 是否启用用例库 |
| `TOP_K_CASES` | 相似用例条数，默认 5 |

---

## 5. 运行 Streamlit

在 **`project` 目录**下执行：

```bash
streamlit run app.py
```

若 Ollama 未启动或未勾选启用，系统会自动**回退到规则模板**生成基础用例，不会崩溃。

---

## 6. 导入本地测试用例库

1. 准备 Excel／CSV／JSON，列名尽量接近统一字段（系统会尝试别名映射），统一字段包括：`case_id`、`case_name`、`requirement_text`、`six_quality_attribute`、`test_object`、`test_type`、`test_method`、`test_condition`、`test_environment`、`test_steps`、`expected_result`、`pass_criteria`、`record_items`、`test_result_template`、`source_file`、`tags`。
2. 在界面“测试用例库管理”上传并点“导入到 SQLite”，或用示例 `data/sample_case_library.xlsx`。
3. 数据库默认路径：`outputs/sqlite/case_library.db`（可在侧栏修改）。

---

## 7. 生成测试用例

1. 在“需求输入”粘贴多行文本或上传 txt／xlsx。
2. 可选：在“场景输入”填写场景并合并到需求。
3. 在“六性与测试方法”执行自动分类，必要时在表格中手动修改六性后保存。
4. 在“测试用例生成”中批量或单条生成；可查看 JSON 与表格。
5. 在“合规审查”执行规则打分（可选 Ollama 审查建议）。

---

## 8. 导出 Excel

“Excel 导出”页可导出：

- `outputs/excel/test_document_data.xlsx`（完整 11 个 Sheet）
- `test_cases.xlsx`、`document_placeholders.xlsx`、`requirement_trace_matrix.xlsx`、`six_quality_coverage_matrix.xlsx`

---

## 9. Excel 各 Sheet 说明

| Sheet | 说明 |
|--------|------|
| `requirements` | 需求清单与六性、优先级等 |
| `scenarios` | 场景条件 |
| `generated_test_cases` | 生成用例主表 |
| `test_steps` | 用例步骤拆行 |
| `record_items` | 记录项拆行 |
| `retrieved_library_cases` | 与历史库关联 |
| `review_results` | 审查分数与问题 |
| `requirement_trace_matrix` | 需求—用例追踪 |
| `six_quality_coverage_matrix` | 六性覆盖统计 |
| `document_placeholders` | **Word 占位符键值**（`doc_id`、`case_id`、`placeholder_name`、`placeholder_value` 等） |
| `doc_generation_tasks` | 后续批量生成 Word 任务列表 |

---

## 10. 对接后续 Word 占位符批量生成

1. 读取 `document_placeholders`：每一行对应一个占位符名与值；同一 `doc_id`／`case_id` 下多行构成一份文档所需键值表。
2. `test_steps`、`record_items` 在表中已合并为**带编号多行文本**，便于 `docxtpl` 单字段渲染。
3. 可参考预留模块 `rag/docx_renderer.py`（第一版为空实现）扩展为读取该 Sheet 后调用 `docxtpl`／`python-docx` 批量出档。

---

## 11. 示例数据与规则表

- `data/sample_requirements.txt`：示例需求行。
- `data/sample_case_library.xlsx`、`data/sample_scenarios.xlsx`：可执行 `python scripts/create_sample_assets.py` 重新生成。
- `rules/six_quality_rules.xlsx`、`rules/test_method_rules.xlsx`：示例规则表（可扩展）。

---

## 12. 常见问题排查

| 现象 | 处理建议 |
|------|-----------|
| 无法连接 Ollama | 确认服务已启动、防火墙放行、`.env` 中 `OLLAMA_BASE_URL` 正确；可关闭“启用 Ollama”使用规则模板。 |
| `pandas`／`numexpr` 与 NumPy 版本报错 | 使用本专案 `requirements.txt` 中的 `numpy<2`；新建干净 conda 环境后再安装。若仍见 `_ARRAY_API` 错误，可执行：`pip install -U "numexpr>=2.8.4" "bottleneck>=1.3.6"` 与当前 NumPy 对齐。 |
| FTS 检索无结果 | 确认已导入用例；尝试缩短关键词或清空六性过滤。 |
| 导入 Excel 列未识别 | 调整列名为中英对照别名（见 `core/case_library.py` 中 `COLUMN_ALIASES`）。 |

---

## 13. 目录结构（摘要）

```
project/
├── app.py
├── requirements.txt
├── README.md
├── .env.example
├── config/settings.py
├── core/          # Ollama、用例库、生成、审查、Excel 等
├── models/schemas.py
├── prompts/
├── data/
├── outputs/
├── rules/
├── rag/           # 扩展预留
└── scripts/create_sample_assets.py
```

---

## 14. 后续扩展

见 `rag/README.md`：`standard_kb`、向量检索、`docx_renderer`、`report_generator`、`scenario_generator` 等预留说明。

---

## 许可与责任

请在符合单位保密与质量管理要求的前提下使用本工具；生成内容须经人工审核后方可作为正式测试文档。
