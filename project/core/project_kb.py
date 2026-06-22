# -*- coding: utf-8 -*-
"""Keyword-based project knowledge-base search with a replaceable interface."""
from __future__ import annotations

import re
from typing import Dict, List

from core.project_manager import ProjectManager


def tokenize_query(query: str) -> List[str]:
    """Tokenize Chinese and ASCII query text for simple matching."""
    return [t.lower() for t in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9_]+", query or "")]


def score_chunk(content: str, tokens: List[str]) -> float:
    """Score one chunk by token hit count and rough density."""
    lower = (content or "").lower()
    score = 0.0
    for token in tokens:
        hits = lower.count(token)
        if hits:
            score += 10 + hits * 2
    if tokens and all(t in lower for t in tokens[:3]):
        score += 8
    return score


def search_project_chunks(
    manager: ProjectManager,
    project_id: str,
    query: str,
    top_k: int = 5,
) -> List[Dict[str, object]]:
    """Search only the current project's chunks; later this can call embeddings."""
    tokens = tokenize_query(query)
    if not tokens:
        return []

    results = []
    for row in manager.list_chunks(project_id, limit=2000):
        content = str(row.get("content") or "")
        score = score_chunk(content, tokens)
        if score <= 0:
            continue
        snippet = content[:360] + ("..." if len(content) > 360 else "")
        item = dict(row)
        item["score"] = score
        item["snippet"] = snippet
        results.append(item)
    results.sort(key=lambda x: float(x.get("score") or 0), reverse=True)
    return results[:top_k]
