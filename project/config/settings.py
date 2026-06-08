# -*- coding: utf-8 -*-
"""应用程序设定：从环境变数载入，供各模组使用。"""
from pathlib import Path
import os

from dotenv import load_dotenv

# 专案根目录（config 的上一层）
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 载入 .env（若存在）
load_dotenv(PROJECT_ROOT / ".env")


def _get_bool(key: str, default: bool) -> bool:
    """从环境变数解析布林值。"""
    val = os.getenv(key)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _get_int(key: str, default: int) -> int:
    """从环境变数解析整数。"""
    val = os.getenv(key)
    if val is None or not str(val).strip():
        return default
    try:
        return int(val.strip())
    except ValueError:
        return default


# Ollama
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:8b")
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
OLLAMA_TIMEOUT = _get_int("OLLAMA_TIMEOUT", 120)

ENABLE_OLLAMA = _get_bool("ENABLE_OLLAMA", True)
ENABLE_CASE_LIBRARY = _get_bool("ENABLE_CASE_LIBRARY", True)
TOP_K_CASES = _get_int("TOP_K_CASES", 5)

# 输出与资料目录
DATA_DIR = PROJECT_ROOT / "data"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
OUTPUT_EXCEL_DIR = OUTPUTS_DIR / "excel"
OUTPUT_JSON_DIR = OUTPUTS_DIR / "json"
OUTPUT_SQLITE_DIR = OUTPUTS_DIR / "sqlite"
UPLOADS_DIR = OUTPUTS_DIR / "uploads"
RULES_DIR = PROJECT_ROOT / "rules"
RAG_DIR = PROJECT_ROOT / "rag"

# 预设用例库 SQLite 路径
DEFAULT_CASE_LIBRARY_DB = OUTPUT_SQLITE_DIR / "case_library.db"

# 确保目录存在
for _d in (
    OUTPUT_EXCEL_DIR,
    OUTPUT_JSON_DIR,
    OUTPUT_SQLITE_DIR,
    UPLOADS_DIR,
    RAG_DIR,
):
    _d.mkdir(parents=True, exist_ok=True)
