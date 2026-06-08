# -*- coding: utf-8 -*-
"""
后续可接入 Chroma / FAISS / Milvus 的向量检索接口预留。
当前返回空列表，不影响主流程。
"""
from typing import List, Optional


def vector_search_cases(
    query_text: str,
    top_k: int = 5,
    collection: Optional[str] = None,
) -> List[str]:
    """根据语义向量检索用例 ID 列表（预留）。"""
    return []
