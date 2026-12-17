"""SQLite-backed project/task metadata with atomic JSON writes."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from app.config import projects_root
from app.errors import InvalidRequest, StorageError


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class ProjectStorage:
    def __init__(self, root: Path | None = None):
        self.root = (root or projects_root()).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "filmsens.db"
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_db(self) -> None:
        conn = self._connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    video_path TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'created'
                );
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    stage TEXT NOT NULL DEFAULT '',
                    progress REAL NOT NULL DEFAULT 0,
                    done INTEGER NOT NULL DEFAULT 0,
                    total INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id)
                );
                CREATE TABLE IF NOT EXISTS revisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    shot_id TEXT NOT NULL,
                    field TEXT NOT NULL,
                    old_value TEXT,
                    new_value TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id);
                CREATE INDEX IF NOT EXISTS idx_revisions_shot ON revisions(project_id, shot_id);
                """
            )
            conn.commit()
        finally:
            conn.close()

    def project_dir(self, project_id: str) -> Path:
        if not SAFE_ID.fullmatch(project_id):
            raise InvalidRequest(f"invalid project_id: {project_id!r}")
        path = (self.root / project_id).resolve()
        if path.parent != self.root:
            raise InvalidRequest(f"project_id escapes project root: {project_id!r}")
        return path

    def require_project(self, project_id: str) -> Path:
        path = self.project_dir(project_id)
        if not path.is_dir():
            raise InvalidRequest(f"project not found: {project_id}")
        return path

    def create_project(self, video_path: str, info: Dict[str, Any]) -> Dict[str, Any]:
        project_id = f"film_{uuid.uuid4().hex[:8]}"
        meta = {
            "project_id": project_id,
            "video_path": str(Path(video_path).resolve()),
            "created_at": _now(),
            "info": info,
        }
        project_dir = self.project_dir(project_id)
        project_dir.mkdir(parents=True, exist_ok=False)
        self.save_json(project_dir / "meta.json", meta)
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO projects (id, video_path, created_at, status) VALUES (?, ?, ?, ?)",
                (project_id, meta["video_path"], meta["created_at"], "created"),
            )
            conn.commit()
        finally:
            conn.close()
        return meta

    def get_project(self, project_id: str) -> Dict[str, Any]:
        path = self.require_project(project_id)
        meta = self.load_json(path / "meta.json", None)
        if not meta:
            raise StorageError(f"meta.json missing for project {project_id}")
        return meta

    def set_project_status(self, project_id: str, status: str) -> None:
        conn = self._connect()
        try:
            conn.execute("UPDATE projects SET status = ? WHERE id = ?", (status, project_id))
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def save_json(path: Path, data: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            # Windows refuses os.replace while another thread/process is reading
            # the destination JSON (e.g. browser polling /shots during detection).
            # Retry the atomic rename instead of aborting the analysis task.
            for attempt in range(50):
                try:
                    os.replace(temp, path)
                    break
                except PermissionError:
                    if attempt == 49:
                        raise
                    time.sleep(min(0.005 * (attempt + 1), 0.1))
        finally:
            if temp.exists():
                temp.unlink()

    @staticmethod
    def load_json(path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise StorageError(f"corrupted JSON file {path}: {exc}") from exc

    def list_projects(self) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT p.id, p.video_path, p.created_at, p.status, "
                "(SELECT t.status FROM tasks t WHERE t.project_id = p.id "
                " ORDER BY t.created_at DESC LIMIT 1) AS last_task_status "
                "FROM projects p ORDER BY p.created_at DESC LIMIT 50"
            ).fetchall()
        finally:
            conn.close()

        projects = []
        for row in rows:
            project_dir = self.project_dir(row["id"])
            meta = self.load_json(project_dir / "meta.json", {})
            info = meta.get("info", {}) if isinstance(meta, dict) else {}
            shots = self.load_json(project_dir / "shots.json", [])
            projects.append(
                {
                    "project_id": row["id"],
                    "video_path": row["video_path"],
                    "created_at": row["created_at"],
                    "status": row["status"],
                    "last_task_status": row["last_task_status"],
                    "name": info.get("name"),
                    "duration": info.get("duration"),
                    "shot_count": len(shots) if isinstance(shots, list) else 0,
                }
            )
        return projects

    def create_task(self, project_id: str, kind: str) -> Dict[str, Any]:
        self.require_project(project_id)
        task_id = f"task_{uuid.uuid4().hex[:12]}"
        now = _now()
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO tasks (id, project_id, kind, status, created_at, updated_at) "
                "VALUES (?, ?, ?, 'queued', ?, ?)",
                (task_id, project_id, kind, now, now),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_task(task_id)

    def update_task(self, task_id: str, **fields: Any) -> None:
        allowed = {"status", "stage", "progress", "done", "total", "error"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        updates["updated_at"] = _now()
        if not updates:
            return
        conn = self._connect()
        try:
            assignments = ", ".join(f"{key} = ?" for key in updates)
            conn.execute(
                f"UPDATE tasks SET {assignments} WHERE id = ?",
                (*updates.values(), task_id),
            )
            conn.commit()
        finally:
            conn.close()

    def get_task(self, task_id: str) -> Dict[str, Any]:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        finally:
            conn.close()
        if not row:
            raise InvalidRequest(f"task not found: {task_id}")
        return dict(row)

    def list_tasks(self, project_id: str) -> List[Dict[str, Any]]:
        self.require_project(project_id)
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE project_id = ? ORDER BY created_at DESC LIMIT 50",
                (project_id,),
            ).fetchall()
        finally:
            conn.close()
        return [dict(row) for row in rows]

    def fail_interrupted_tasks(self, message: str) -> int:
        """Mark tasks left queued/running by a previous process; completed shots stay reusable."""
        conn = self._connect()
        try:
            cursor = conn.execute(
                "UPDATE tasks SET status = 'failed', error = ?, updated_at = ? "
                "WHERE status IN ('queued', 'running')",
                (message, _now()),
            )
            count = cursor.rowcount
            conn.commit()
            return count
        finally:
            conn.close()

    def record_revision(
        self, project_id: str, shot_id: str, field: str, old_value: Any, new_value: Any
    ) -> None:
        conn = self._connect()
        try:
            conn.execute(
                "INSERT INTO revisions (project_id, shot_id, field, old_value, new_value, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    project_id,
                    shot_id,
                    field,
                    json.dumps(old_value, ensure_ascii=False),
                    json.dumps(new_value, ensure_ascii=False),
                    _now(),
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def list_revisions(self, project_id: str, shot_id: str | None = None) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            if shot_id:
                rows = conn.execute(
                    "SELECT * FROM revisions WHERE project_id = ? AND shot_id = ? ORDER BY id",
                    (project_id, shot_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM revisions WHERE project_id = ? ORDER BY id", (project_id,)
                ).fetchall()
        finally:
            conn.close()
        return [dict(row) for row in rows]


STORAGE = ProjectStorage()
