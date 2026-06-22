# -*- coding: utf-8 -*-
"""Upload, parse, and chunk project documents for the project knowledge base."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Tuple

from core.document_parser import read_docx_text
from core.project_manager import ProjectManager


SUPPORTED_TYPES = {".txt", ".md", ".docx", ".pdf"}


def safe_filename(filename: str) -> str:
    """Keep an uploaded filename local and filesystem friendly."""
    name = Path(filename or "uploaded.txt").name
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip() or "uploaded.txt"


def read_project_document_text(path: Path) -> Tuple[str, str]:
    """Read supported project document text with graceful PDF fallback."""
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8", errors="replace"), ""
    if suffix == ".docx":
        return read_docx_text(path), ""
    if suffix == ".pdf":
        return "", "PDF 解析需安装依赖，当前版本仅记录文件元数据。"
    raise ValueError(f"Unsupported project document type: {suffix}")


def chunk_text(text: str, chunk_size: int = 1200, overlap: int = 120) -> List[str]:
    """Split text into overlapping chunks while preserving paragraph boundaries."""
    cleaned = re.sub(r"\r\n?", "\n", text or "")
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|(?<=。)\s*\n", cleaned) if p.strip()]
    chunks: List[str] = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) + 2 <= chunk_size:
            current = f"{current}\n\n{para}".strip()
            continue
        if current:
            chunks.append(current)
        if len(para) <= chunk_size:
            current = para
        else:
            start = 0
            while start < len(para):
                chunks.append(para[start : start + chunk_size].strip())
                start += max(chunk_size - overlap, 1)
            current = ""
    if current:
        chunks.append(current)

    compact = []
    for chunk in chunks:
        s = re.sub(r"\n{3,}", "\n\n", chunk).strip()
        if s:
            compact.append(s)
    return compact


def save_and_ingest_document(
    manager: ProjectManager,
    project_id: str,
    filename: str,
    content: bytes,
) -> Dict[str, object]:
    """Save an uploaded file, parse text, write chunks, and return ingestion stats."""
    clean_name = safe_filename(filename)
    suffix = Path(clean_name).suffix.lower()
    if suffix not in SUPPORTED_TYPES:
        raise ValueError("仅支持 txt、md、docx、pdf 文件")

    upload_dir = manager.uploads_dir(project_id)
    target = upload_dir / clean_name
    if target.exists():
        target = upload_dir / f"{target.stem}_{len(list(upload_dir.glob(target.stem + '*'))) + 1}{target.suffix}"
    target.write_bytes(content)

    document_id = manager.add_document(
        project_id=project_id,
        filename=target.name,
        file_type=suffix.lstrip("."),
        file_path=target,
    )
    text, warning = read_project_document_text(target)
    chunks = chunk_text(text) if text.strip() else []
    chunk_ids = manager.replace_chunks(project_id, document_id, chunks)
    return {
        "document_id": document_id,
        "filename": target.name,
        "file_path": str(target),
        "text_chars": len(text or ""),
        "chunk_count": len(chunk_ids),
        "warning": warning,
    }
