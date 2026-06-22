# AGENTS.md

## 项目目标

本项目要从“测试用例辅助生成工具”升级为“项目级测试文档智能生成系统”。

系统应支持：

1. 多项目管理
2. 项目文档上传
3. 文档解析与切分
4. 当前项目知识库检索
5. 项目画像自动抽取
6. 需求点自动抽取
7. 基于项目文档和历史用例的测试用例生成
8. 测试大纲、测试说明、测试记录、测试报告生成
9. Excel / Word 导出
10. 生成内容可追溯到原始文档来源

## 技术约束

1. 保留现有 Streamlit 前端。
2. 保留现有 SQLite 数据库。
3. 保留现有 Ollama 本地模型调用能力。
4. 不要删除现有六性分类、测试用例生成、Excel 导出能力。
5. 新功能应尽量模块化，不要把所有代码写进一个文件。
6. 不要一次性重构整个项目，必须分阶段、小步提交。
7. 优先使用 Python 标准库和项目已有依赖。
8. 如果必须新增依赖，先说明原因，并尽量选择轻量库。
9. 所有新增功能都要能在本地运行。
10. 不要硬编码某个项目名称，必须支持多个项目。

## 生成内容约束

1. 不能编造需求文档中没有的性能指标。
2. 如果文档没有给出阈值，生成结果应写“按需求文档规定值判定”或“需人工确认”。
3. 每条测试用例尽量保留来源字段，包括 source_document、source_chunk_id、requirement_id。
4. 历史测试用例只能作为格式和方法参考，不能覆盖当前项目文档。
5. 不同项目之间的知识库必须隔离。
6. 默认只检索当前项目知识库，除非用户显式选择使用全局历史用例库。

## 推荐目录结构

请优先采用以下新增结构：

```text
project/
core/
project_manager.py
document_ingestor.py
project_profile_extractor.py
requirement_extractor.py
project_kb.py
traceability.py

rag/
embedding_client.py
chunk_store.py
vector_search.py

database/
schema.py
migrations.py

exporters/
excel_exporter.py
word_exporter.py

ui/
project_center.py
document_upload_page.py
generation_page.py
```

## 数据库建议

至少支持以下表：

```text
projects
project_documents
project_chunks
project_profiles
project_requirements
generation_runs
generated_cases
trace_sources
```

## 开发方式

每次任务完成后，请输出：

1. 修改了哪些文件
2. 新增了哪些能力
3. 如何运行
4. 如何验证
5. 下一步建议

每次修改后尽量运行基础检查，确保没有语法错误。
