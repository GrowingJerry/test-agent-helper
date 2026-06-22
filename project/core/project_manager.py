# -*- coding: utf-8 -*-
"""Project-level SQLite storage for documents, chunks, profiles, and requirements."""
from __future__ import annotations

from datetime import datetime
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from config.settings import OUTPUT_SQLITE_DIR, OUTPUTS_DIR


DEFAULT_PROJECT_DB = OUTPUT_SQLITE_DIR / "project_workspace.db"
PROJECT_OUTPUT_ROOT = OUTPUTS_DIR / "projects"


def now_iso() -> str:
    """Return a stable timestamp string for SQLite records."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def new_id(prefix: str) -> str:
    """Create a short unique id with a readable prefix."""
    return f"{prefix}-{uuid4().hex[:12]}"


class ProjectManager:
    """Small SQLite gateway for the MVP project workspace."""

    def __init__(self, db_path: Path = DEFAULT_PROJECT_DB):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        PROJECT_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        """Open a SQLite connection with dict-like rows."""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        """Create project-level tables without touching the existing case library."""
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    project_name TEXT NOT NULL,
                    description TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS project_documents (
                    document_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    file_type TEXT,
                    file_path TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS project_chunks (
                    chunk_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    document_id TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id),
                    FOREIGN KEY(document_id) REFERENCES project_documents(document_id)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS project_profiles (
                    project_id TEXT PRIMARY KEY,
                    project_name TEXT,
                    domain TEXT,
                    test_object TEXT,
                    main_functions TEXT,
                    interfaces TEXT,
                    quality_attributes TEXT,
                    constraints TEXT,
                    raw_json TEXT,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS project_requirements (
                    requirement_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    title TEXT,
                    description TEXT,
                    category TEXT,
                    source_document TEXT,
                    source_chunk_id TEXT,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(project_id, requirement_id),
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS generation_runs (
                    run_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    run_type TEXT,
                    status TEXT,
                    model_name TEXT,
                    prompt_snapshot TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS generated_cases (
                    case_id TEXT NOT NULL,
                    project_id TEXT NOT NULL,
                    requirement_id TEXT,
                    case_type TEXT,
                    source_chunk_ids TEXT,
                    generation_run_id TEXT,
                    case_json TEXT,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(project_id, case_id),
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS trace_sources (
                    trace_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    artifact_type TEXT,
                    artifact_id TEXT,
                    source_document TEXT,
                    source_chunk_id TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                )
                """
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_project_chunks_project ON project_chunks(project_id)"
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_project_requirements_project ON project_requirements(project_id)"
            )
            self._ensure_columns(
                cur,
                "generated_cases",
                {
                    "case_type": "TEXT",
                    "source_chunk_ids": "TEXT",
                    "generation_run_id": "TEXT",
                },
            )
            conn.commit()
        finally:
            conn.close()

    def _ensure_columns(self, cur: sqlite3.Cursor, table: str, columns: Dict[str, str]) -> None:
        """Add missing columns so old SQLite files keep working."""
        existing = {row[1] for row in cur.execute(f"PRAGMA table_info({table})").fetchall()}
        for name, ddl in columns.items():
            if name not in existing:
                cur.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")

    def project_dir(self, project_id: str) -> Path:
        """Return the output directory for a project."""
        path = PROJECT_OUTPUT_ROOT / project_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def uploads_dir(self, project_id: str) -> Path:
        """Return the upload directory for a project."""
        path = self.project_dir(project_id) / "uploads"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def create_project(self, project_name: str, description: str = "") -> Dict[str, Any]:
        """Create a project and return its row."""
        name = (project_name or "").strip()
        if not name:
            raise ValueError("project_name is required")
        project_id = new_id("PRJ")
        ts = now_iso()
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO projects(project_id, project_name, description, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (project_id, name, description or "", ts, ts),
            )
            conn.commit()
        finally:
            conn.close()
        self.project_dir(project_id)
        return self.get_project(project_id) or {}

    def list_projects(self) -> List[Dict[str, Any]]:
        """List projects from newest to oldest."""
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM projects ORDER BY updated_at DESC, created_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_project(self, project_id: str) -> Optional[Dict[str, Any]]:
        """Load one project by id."""
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def add_document(self, project_id: str, filename: str, file_type: str, file_path: Path) -> str:
        """Record uploaded document metadata."""
        document_id = new_id("DOC")
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO project_documents(
                    document_id, project_id, filename, file_type, file_path, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (document_id, project_id, filename, file_type, str(file_path), now_iso()),
            )
            conn.execute("UPDATE projects SET updated_at = ? WHERE project_id = ?", (now_iso(), project_id))
            conn.commit()
        finally:
            conn.close()
        return document_id

    def list_documents(self, project_id: str) -> List[Dict[str, Any]]:
        """List uploaded documents for one project."""
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT * FROM project_documents
                WHERE project_id = ?
                ORDER BY created_at DESC
                """,
                (project_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def replace_chunks(self, project_id: str, document_id: str, chunks: List[str]) -> List[str]:
        """Replace all chunks for a document and return chunk ids."""
        conn = self._connect()
        ids: List[str] = []
        try:
            conn.execute(
                "DELETE FROM project_chunks WHERE project_id = ? AND document_id = ?",
                (project_id, document_id),
            )
            for idx, content in enumerate(chunks, start=1):
                chunk_id = new_id("CHK")
                ids.append(chunk_id)
                conn.execute(
                    """
                    INSERT INTO project_chunks(
                        chunk_id, project_id, document_id, chunk_index, content, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (chunk_id, project_id, document_id, idx, content, now_iso()),
                )
            conn.commit()
        finally:
            conn.close()
        return ids

    def list_chunks(self, project_id: str, limit: int = 200) -> List[Dict[str, Any]]:
        """List chunks for a project."""
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT c.*, d.filename
                FROM project_chunks c
                JOIN project_documents d ON d.document_id = c.document_id
                WHERE c.project_id = ?
                ORDER BY d.created_at DESC, c.chunk_index ASC
                LIMIT ?
                """,
                (project_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def combined_project_text(self, project_id: str, max_chars: int = 24000) -> str:
        """Return concatenated chunk text for profile or requirement extraction."""
        parts = []
        for row in self.list_chunks(project_id, limit=1000):
            parts.append(f"[{row.get('filename')}#{row.get('chunk_index')}]\n{row.get('content')}")
            if sum(len(p) for p in parts) >= max_chars:
                break
        return "\n\n".join(parts)[:max_chars]

    def save_profile(self, project_id: str, profile: Dict[str, Any]) -> None:
        """Upsert a project profile."""
        payload = {
            "project_name": profile.get("project_name", ""),
            "domain": profile.get("domain", ""),
            "test_object": profile.get("test_object", ""),
            "main_functions": json.dumps(profile.get("main_functions", []), ensure_ascii=False),
            "interfaces": json.dumps(profile.get("interfaces", []), ensure_ascii=False),
            "quality_attributes": json.dumps(profile.get("quality_attributes", []), ensure_ascii=False),
            "constraints": json.dumps(profile.get("constraints", []), ensure_ascii=False),
            "raw_json": json.dumps(profile, ensure_ascii=False),
        }
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO project_profiles(
                    project_id, project_name, domain, test_object, main_functions,
                    interfaces, quality_attributes, constraints, raw_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    project_name=excluded.project_name,
                    domain=excluded.domain,
                    test_object=excluded.test_object,
                    main_functions=excluded.main_functions,
                    interfaces=excluded.interfaces,
                    quality_attributes=excluded.quality_attributes,
                    constraints=excluded.constraints,
                    raw_json=excluded.raw_json,
                    updated_at=excluded.updated_at
                """,
                (
                    project_id,
                    payload["project_name"],
                    payload["domain"],
                    payload["test_object"],
                    payload["main_functions"],
                    payload["interfaces"],
                    payload["quality_attributes"],
                    payload["constraints"],
                    payload["raw_json"],
                    now_iso(),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def get_profile(self, project_id: str) -> Optional[Dict[str, Any]]:
        """Return the latest project profile as a dict."""
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM project_profiles WHERE project_id = ?", (project_id,)
            ).fetchone()
            if not row:
                return None
            data = dict(row)
            for key in ("main_functions", "interfaces", "quality_attributes", "constraints"):
                try:
                    data[key] = json.loads(data.get(key) or "[]")
                except json.JSONDecodeError:
                    data[key] = []
            return data
        finally:
            conn.close()

    def replace_requirements(self, project_id: str, rows: List[Dict[str, Any]]) -> None:
        """Replace extracted requirements for one project."""
        conn = self._connect()
        try:
            conn.execute("DELETE FROM project_requirements WHERE project_id = ?", (project_id,))
            for row in rows:
                conn.execute(
                    """
                    INSERT INTO project_requirements(
                        requirement_id, project_id, title, description, category,
                        source_document, source_chunk_id, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row.get("requirement_id", ""),
                        project_id,
                        row.get("title", ""),
                        row.get("description", ""),
                        row.get("category", ""),
                        row.get("source_document", ""),
                        row.get("source_chunk_id", ""),
                        now_iso(),
                    ),
                )
            conn.commit()
        finally:
            conn.close()

    def list_requirements(self, project_id: str) -> List[Dict[str, Any]]:
        """List extracted requirements for a project."""
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT * FROM project_requirements
                WHERE project_id = ?
                ORDER BY requirement_id
                """,
                (project_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_requirement(self, project_id: str, requirement_id: str) -> Optional[Dict[str, Any]]:
        """Return one extracted requirement for a project."""
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT * FROM project_requirements
                WHERE project_id = ? AND requirement_id = ?
                """,
                (project_id, requirement_id),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def create_generation_run(
        self,
        project_id: str,
        run_type: str,
        model_name: str = "",
        prompt_snapshot: str = "",
        status: str = "created",
    ) -> str:
        """Create a generation run record and return its id."""
        run_id = new_id("RUN")
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO generation_runs(
                    run_id, project_id, run_type, status, model_name, prompt_snapshot, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, project_id, run_type, status, model_name, prompt_snapshot, now_iso()),
            )
            conn.commit()
        finally:
            conn.close()
        return run_id

    def save_generated_case(
        self,
        project_id: str,
        case_data: Dict[str, Any],
        generation_run_id: str = "",
        source_chunks: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        """Save a generated case and its source trace records."""
        case_id = str(case_data.get("case_id") or case_data.get("用例编号") or "").strip()
        if not case_id:
            case_id = new_id("TC")
            case_data["case_id"] = case_id
        requirement_id = str(case_data.get("requirement_id") or case_data.get("需求编号") or "").strip()
        case_type = str(case_data.get("case_type") or case_data.get("测试类别") or "").strip()
        source_chunk_ids = case_data.get("source_chunk_ids") or case_data.get("来源片段") or []
        if isinstance(source_chunk_ids, str):
            source_chunk_ids = [x.strip() for x in source_chunk_ids.split(",") if x.strip()]
        source_chunks = source_chunks or []
        if not source_chunk_ids and source_chunks:
            source_chunk_ids = [str(x.get("chunk_id") or "") for x in source_chunks if x.get("chunk_id")]
            case_data["source_chunk_ids"] = source_chunk_ids

        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO generated_cases(
                    case_id, project_id, requirement_id, case_type, source_chunk_ids,
                    generation_run_id, case_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id, case_id) DO UPDATE SET
                    requirement_id=excluded.requirement_id,
                    case_type=excluded.case_type,
                    source_chunk_ids=excluded.source_chunk_ids,
                    generation_run_id=excluded.generation_run_id,
                    case_json=excluded.case_json,
                    created_at=excluded.created_at
                """,
                (
                    case_id,
                    project_id,
                    requirement_id,
                    case_type,
                    json.dumps(source_chunk_ids, ensure_ascii=False),
                    generation_run_id,
                    json.dumps(case_data, ensure_ascii=False),
                    now_iso(),
                ),
            )
            conn.execute(
                "DELETE FROM trace_sources WHERE project_id = ? AND artifact_id = ?",
                (project_id, case_id),
            )
            for chunk in source_chunks:
                conn.execute(
                    """
                    INSERT INTO trace_sources(
                        trace_id, project_id, artifact_type, artifact_id,
                        source_document, source_chunk_id, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_id("TRC"),
                        project_id,
                        "generated_case",
                        case_id,
                        str(chunk.get("filename") or ""),
                        str(chunk.get("chunk_id") or ""),
                        now_iso(),
                    ),
                )
            conn.commit()
        finally:
            conn.close()

    def list_generated_cases(self, project_id: str) -> List[Dict[str, Any]]:
        """List generated cases for display."""
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT * FROM generated_cases
                WHERE project_id = ?
                ORDER BY created_at DESC
                """,
                (project_id,),
            ).fetchall()
            out = []
            for row in rows:
                item = dict(row)
                try:
                    item["case_json"] = json.loads(item.get("case_json") or "{}")
                except json.JSONDecodeError:
                    item["case_json"] = {}
                out.append(item)
            return out
        finally:
            conn.close()

    def list_trace_sources(self, project_id: str) -> List[Dict[str, Any]]:
        """List trace source rows for generated artifacts in a project."""
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT * FROM trace_sources
                WHERE project_id = ?
                ORDER BY artifact_id, created_at
                """,
                (project_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
