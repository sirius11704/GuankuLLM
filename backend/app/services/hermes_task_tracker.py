"""
Hermes 任务追踪器 — 跨 gunicorn worker 共享

gunicorn 多 worker 模式下每个 worker 有独立内存空间。
改用文件存储 + fcntl 跨进程锁，确保所有 worker 共享同一份追踪数据。

存储文件: /tmp/hermes_tracker.json（可通过 HERMES_TRACKER_FILE 环境变量覆盖）
"""
import json
import os
import subprocess
import threading
import uuid
from datetime import datetime
from typing import Optional

TRACKER_FILE = os.environ.get("HERMES_TRACKER_FILE", "/tmp/hermes_tracker.json")
MAX_HISTORY = 50


def _empty_state() -> dict:
    return {
        "hermes_version": "",
        "last_health_check": None,
        "running": None,
        "history": [],
        "stats": {
            "total_calls": 0,
            "total_timeouts": 0,
            "total_failures": 0,
            "total_ok": 0,
            "total_elapsed_ms": 0.0,
        },
        "worker_pid": os.getpid(),
    }


def _read_state() -> dict:
    """从文件读取状态，文件不存在或损坏时返回空状态"""
    try:
        with open(TRACKER_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, PermissionError):
        return _empty_state()


def _write_state(state: dict):
    """写入状态到文件（调用方需先获取锁）"""
    tmp = TRACKER_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, default=str)
        os.replace(tmp, TRACKER_FILE)  # 原子替换
    except Exception:
        pass  # 静默失败，监控不中断业务


# ── 跨进程文件锁 ──

def _file_lock():
    """返回一个锁文件描述符，用于跨进程同步"""
    lock_path = TRACKER_FILE + ".lock"
    # 确保锁文件存在
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
    except Exception:
        return None
    try:
        import fcntl
    except ImportError:
        return fd  # Windows: fcntl unavailable, return fd without lock
    try:
        fcntl.lockf(fd, fcntl.LOCK_EX)
        return fd
    except Exception:
        os.close(fd)
        return None


def _file_unlock(fd):
    """释放跨进程锁"""
    if fd is not None:
        try:
            import fcntl
            fcntl.lockf(fd, fcntl.LOCK_UN)
        except (ImportError, Exception):
            pass
        try:
            os.close(fd)
        except Exception:
            pass


class HermesTaskTracker:
    """跨进程任务追踪器 — 所有 gunicorn worker 共享同一状态文件"""

    def __init__(self):
        self._thread_lock = threading.Lock()  # 进程内线程安全

    # ── 任务生命周期 ──

    def start_task(self, prompt: str, timeout: int, caller: str = "", metadata: Optional[dict] = None) -> str:
        """注册一个即将开始的任务，返回 task_id"""
        task_id = uuid.uuid4().hex[:8]
        summary = prompt[:80].replace("\n", " ").strip()
        now = datetime.now().isoformat()
        task = {
            "task_id": task_id,
            "status": "running",
            "prompt_summary": summary,
            "timeout": timeout,
            "caller": caller,
            "started_at": now,
            "finished_at": None,
            "elapsed_ms": 0,
            "exit_code": None,
            "error_type": None,
            "output_len": 0,
            "worker_pid": os.getpid(),
        }
        if metadata:
            task.update({key: value for key, value in metadata.items() if value not in (None, "")})

        with self._thread_lock:
            fd = _file_lock()
            try:
                state = _read_state()
                state["running"] = task
                state["stats"]["total_calls"] += 1
                state["worker_pid"] = os.getpid()
                _write_state(state)
            finally:
                _file_unlock(fd)

        return task_id

    def finish_task(
        self,
        task_id: str,
        ok: bool,
        elapsed_ms: float,
        error_type: Optional[str] = None,
        exit_code: Optional[int] = None,
        output_len: int = 0,
    ):
        """标记任务完成/超时/失败"""
        now = datetime.now().isoformat()

        with self._thread_lock:
            fd = _file_lock()
            try:
                state = _read_state()
                running = state.get("running")
                if running and running.get("task_id") == task_id:
                    running["finished_at"] = now
                    running["elapsed_ms"] = int(elapsed_ms)
                    running["exit_code"] = exit_code
                    running["error_type"] = error_type
                    running["output_len"] = output_len

                    if ok:
                        running["status"] = "done"
                        state["stats"]["total_ok"] += 1
                    elif error_type == "timeout":
                        running["status"] = "timeout"
                        state["stats"]["total_timeouts"] += 1
                    else:
                        running["status"] = "failed"
                        state["stats"]["total_failures"] += 1

                    state["stats"]["total_elapsed_ms"] += elapsed_ms
                    state["history"].insert(0, running)
                    if len(state["history"]) > MAX_HISTORY:
                        state["history"] = state["history"][:MAX_HISTORY]
                    state["running"] = None
                    state["worker_pid"] = os.getpid()
                _write_state(state)
            finally:
                _file_unlock(fd)

    # ── 健康检查 ──

    def _ensure_health_lazy(self):
        """首次 snapshot 时自动检测 Hermes 版本"""
        # 快速检查：已有版本则跳过
        fd = _file_lock()
        try:
            state = _read_state()
            if state.get("hermes_version"):
                return
        finally:
            _file_unlock(fd)

        # 无锁检测（耗时操作）
        try:
            from app.core.config import settings
            hermes_bin = settings.HERMES_BIN
        except Exception:
            hermes_bin = os.environ.get("HERMES_BIN", "/usr/local/bin/hermes")
        version = ""
        health = None
        if not os.path.isfile(hermes_bin):
            health = {"ok": False, "error": f"二进制不存在: {hermes_bin}", "response_ms": 0, "checked_at": datetime.now().isoformat()}
        else:
            try:
                r = subprocess.run(
                    [hermes_bin, "--version"],
                    capture_output=True, text=True, timeout=15,
                    encoding="utf-8", errors="replace",
                )
                version = (r.stdout or r.stderr or "unknown").strip()
                health = {"ok": True, "version": version, "response_ms": 0,
                          "checked_at": datetime.now().isoformat()}
            except subprocess.TimeoutExpired:
                health = {"ok": False, "error": "--version 超时", "response_ms": 15000, "checked_at": datetime.now().isoformat()}
            except FileNotFoundError:
                health = {"ok": False, "error": f"二进制不存在: {hermes_bin}", "response_ms": 0, "checked_at": datetime.now().isoformat()}
            except Exception as e:
                health = {"ok": False, "error": str(e)[:200], "response_ms": 0, "checked_at": datetime.now().isoformat()}

        # 写回
        fd = _file_lock()
        try:
            state = _read_state()
            if not state.get("hermes_version"):  # 避免覆盖其他 worker 已写入的结果
                state["hermes_version"] = version
                state["last_health_check"] = health
            _write_state(state)
        finally:
            _file_unlock(fd)

    def update_health(self, version: str, health: dict):
        """更新 Hermes 版本和健康状态"""
        with self._thread_lock:
            fd = _file_lock()
            try:
                state = _read_state()
                state["hermes_version"] = version
                health["checked_at"] = datetime.now().isoformat()
                state["last_health_check"] = health
                state["worker_pid"] = os.getpid()
                _write_state(state)
            finally:
                _file_unlock(fd)

    # ── 快照 ──

    def snapshot(self) -> dict:
        """返回完整监控快照（从共享文件读取）"""
        self._ensure_health_lazy()

        fd = _file_lock()
        try:
            state = _read_state()
        finally:
            _file_unlock(fd)

        stats = state.get("stats", {})
        if stats.get("total_calls", 0) > 0:
            stats["avg_elapsed_ms"] = stats["total_elapsed_ms"] / stats["total_calls"]
        else:
            stats["avg_elapsed_ms"] = 0.0

        health = state.get("last_health_check")
        version = state.get("hermes_version", "")

        return {
            "hermes_version": version or "unknown",
            "worker_pid": state.get("worker_pid", 0),
            "health": health,
            "running": state.get("running"),
            "history": (state.get("history") or [])[:20],
            "stats": stats,
            "is_busy": state.get("running") is not None,
            "is_healthy": bool(version) or (health is not None and health.get("ok", False)),
        }

    def active_tasks(self) -> list[dict]:
        """Compatibility view consumed by the administrator operations API."""
        snapshot = self.snapshot()
        running = snapshot.get("running")
        if not running:
            return []
        started_at = running.get("started_at")
        elapsed_sec = 0.0
        if started_at:
            try:
                elapsed_sec = max((datetime.now() - datetime.fromisoformat(started_at)).total_seconds(), 0.0)
            except (TypeError, ValueError):
                pass
        return [{
            **running,
            "id": running.get("task_id", ""),
            "prompt": running.get("prompt_summary", ""),
            "elapsed_sec": elapsed_sec,
        }]


# 全局单例
_tracker: Optional[HermesTaskTracker] = None
_tracker_lock = threading.Lock()


def get_tracker() -> HermesTaskTracker:
    global _tracker
    if _tracker is None:
        with _tracker_lock:
            if _tracker is None:
                _tracker = HermesTaskTracker()
    return _tracker
