"""任务生命周期基础设施（PRD Phase 8，D-15）。

-   cancel 事件注册表：进程内协作式取消（三管线统一入口）；
-   并发信号量：模型任务/CPU 任务分开限流；
-   孤儿 run 回收：进程重启后 queued/running 的 run 标 failed，可 retry。

本地单机语义（D-06 无持久化队列）：进程重启 = 未完成任务作废并标记，
不尝试分布式恢复。
"""

import logging
import threading
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from app.config import get_settings

logger = logging.getLogger("cinematic.tasks")

run_id_var: ContextVar[str | None] = ContextVar("run_id", default=None)

_cancel_events: dict[UUID, threading.Event] = {}
_cancel_lock = threading.Lock()

_model_semaphore: threading.Semaphore | None = None
_cpu_semaphore: threading.Semaphore | None = None
_sem_lock = threading.Lock()


def _sems() -> tuple[threading.Semaphore, threading.Semaphore]:
    global _model_semaphore, _cpu_semaphore
    with _sem_lock:
        if _model_semaphore is None:
            s = get_settings()
            _model_semaphore = threading.Semaphore(s.max_concurrent_model_tasks)
            _cpu_semaphore = threading.Semaphore(s.max_concurrent_cpu_tasks)
        return _model_semaphore, _cpu_semaphore


def reset_semaphores() -> None:
    """测试用：重建信号量（改 Settings 后生效）。"""
    global _model_semaphore, _cpu_semaphore
    with _sem_lock:
        _model_semaphore = None
        _cpu_semaphore = None


def acquire(kind: str = "model") -> threading.Semaphore:
    sem, cpu = _sems()
    target = sem if kind == "model" else cpu
    target.acquire()
    return target


def release(sem: threading.Semaphore) -> None:
    sem.release()


def get_cancel_event(task_id: UUID, create: bool = True) -> threading.Event | None:
    with _cancel_lock:
        ev = _cancel_events.get(task_id)
        if ev is None and create:
            ev = threading.Event()
            _cancel_events[task_id] = ev
        return ev


def request_cancel(task_id: UUID) -> bool:
    """置位取消事件。返回事件是否存在（有无在跑任务）。"""
    ev = get_cancel_event(task_id, create=True)
    ev.set()
    logger.info("cancel requested", extra={"run_id": str(task_id)})
    return True


def is_cancelled(task_id: UUID) -> bool:
    with _cancel_lock:
        ev = _cancel_events.get(task_id)
    return bool(ev and ev.is_set())


def discard_cancel_event(task_id: UUID) -> None:
    with _cancel_lock:
        _cancel_events.pop(task_id, None)


def mark_orphan_runs(run_repo: Any) -> int:
    """进程启动时回收孤儿任务：queued/running → failed（可 retry）。"""
    from app.domain.timeline import RunStatus

    recovered = 0
    for run in getattr(run_repo, "list_by_statuses", lambda *_: [])(
        ("queued", "running")
    ):
        run.status = RunStatus.failed
        run.error_json = {
            "stage": "lifecycle",
            "error": "process restarted while task was in flight",
        }
        run_repo.save(run)
        recovered += 1
    if recovered:
        logger.warning("marked %s orphan runs as failed", recovered)
    return recovered


def set_stage(
    run: Any,
    name: str,
    status: str,
    *,
    cache_key: str | None = None,
    error: str | None = None,
) -> None:
    """记录阶段状态到 run.config_json['stages']（零迁移，D-15）。"""
    stages = run.config_json.setdefault("stages", {})
    entry = stages.setdefault(name, {})
    entry["status"] = status
    if status == "queued":
        # A new invocation must not display the previous run's progress.
        entry.pop("progress", None)
        entry.pop("error", None)
    if cache_key is not None:
        entry["cache_key"] = cache_key
    if error is not None:
        entry["error"] = error


def report_stage_progress(
    run: Any,
    name: str,
    *,
    phase: str,
    completed: int,
    total: int,
) -> None:
    """Store durable, pollable progress under config_json['stages'][name]['progress'].

    The caller persists+commits the run. `percent` is progress within the current
    phase; phases such as shot profile loops may have many expensive steps.
    """
    total = max(0, int(total))
    completed = max(0, min(int(completed), total)) if total else 0
    entry = run.config_json.setdefault("stages", {}).setdefault(name, {})
    entry["progress"] = {
        "phase": phase,
        "completed": completed,
        "total": total,
        "percent": round(completed * 100.0 / total, 1) if total else 0.0,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def get_stage(run: Any, name: str) -> dict:
    return dict(run.config_json.get("stages", {}).get(name, {}))


def stage_done(run: Any, name: str, cache_key: str | None = None) -> bool:
    """阶段是否已成功完成且输入未变（缓存命中判定）。"""
    entry = get_stage(run, name)
    if entry.get("status") != "succeeded":
        return False
    if cache_key is None:
        return True
    return entry.get("cache_key") == cache_key


def compute_cache_key(*parts: Any) -> str:
    """阶段缓存 key：sha256(各输入部分的稳定序列化)。"""
    import hashlib
    import json

    payload = json.dumps(parts, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
