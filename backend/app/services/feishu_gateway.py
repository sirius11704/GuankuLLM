"""
feishu_gateway.py - Multi-bot WebSocket gateway for Feishu.

Each bot runs as an independent subprocess (feishu_worker.py).
Kills stale workers by process name — works correctly across all gunicorn workers.

Key design:
- start_feishu_gateway(): ensure ALL enabled bots have a running worker.
  Check via PID file + /proc. No lock can prevent a missing worker from starting.
- stop_feishu_gateway(): kill ALL feishu_worker.py processes by name (pgrep).
  Works regardless of which gunicorn worker handles the request.
"""
import json as _json
import logging
import os as _os
import signal
import subprocess
import threading
import time
from datetime import datetime

from sqlmodel import Session, select

from app.database import engine
from app.models.feishu import FeishuBotConfig
from app.models.onboarding import FeishuOnboardingConfig
from app.models.system import SystemConfig

logger = logging.getLogger("feishu.gateway")

_stop = threading.Event()
_bot_connections = {}
_bot_lock = threading.Lock()
_gateway_lock_fd = None  # 文件锁句柄，进程存活期间持有

_WORKER_SCRIPT = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "feishu_worker.py")
_ONBOARDING_WORKER_SCRIPT = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "feishu_onboarding_worker.py")
_PID_DIR = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "..")
_GATEWAY_LOCK = _os.path.join(_PID_DIR, ".feishu_gateway_mutex")
_VENV_PYTHON = _os.path.join(
    _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))),
    ".venv", "bin", "python3",
)


def _pid_file(app_id):
    return _os.path.join(_PID_DIR, ".feishu_pid_" + app_id.replace("/", "_"))


def _is_worker_alive(app_id):
    """Check if worker for app_id is alive via PID file + /proc."""
    try:
        with open(_pid_file(app_id), "r") as pf:
            pid = int(pf.read().strip())
        _os.kill(pid, 0)
        return True
    except (IOError, ValueError, OSError):
        return False


def _kill_all_workers():
    """Kill all feishu_worker.py processes belonging to this project only.
    Cross-worker safe — validates each PID's cmdline to avoid killing
    unrelated processes that happen to have the same script name."""
    killed = 0
    try:
        r = subprocess.run(
            ["pgrep", "-f", "feishu_worker.py"],
            capture_output=True, text=True, timeout=5,
        )
        pids = [int(p.strip()) for p in r.stdout.split("\n") if p.strip()]
        for pid in pids:
            # Validate this PID belongs to our project
            try:
                with open(f"/proc/{pid}/cmdline", "r") as cf:
                    cmdline = cf.read()
                if _PID_DIR not in cmdline and _WORKER_SCRIPT not in cmdline:
                    logger.info(
                        "Skip foreign feishu_worker pid=%d (not in project)", pid,
                    )
                    continue
            except (IOError, OSError):
                pass  # Process already gone or can't read

            try:
                _os.kill(pid, signal.SIGTERM)
                killed += 1
            except OSError:
                pass
        if killed:
            time.sleep(1.5)
            for pid in pids:
                try:
                    _os.kill(pid, 0)
                    _os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
    except FileNotFoundError:
        for app_id in _get_all_known_app_ids():
            try:
                with open(_pid_file(app_id), "r") as f:
                    pid = int(f.read().strip())
                _os.kill(pid, signal.SIGTERM)
                killed += 1
            except (IOError, ValueError, OSError):
                pass
    except Exception as e:
        logger.warning("Kill workers failed: %s", str(e)[:100])

    for app_id in _get_all_known_app_ids():
        try:
            _os.remove(_pid_file(app_id))
        except OSError:
            pass

    logger.info("Killed %d feishu workers", killed)


def _get_all_known_app_ids():
    ids = set()
    with _bot_lock:
        ids.update(_bot_connections.keys())
    try:
        with Session(engine) as s:
            bots = s.exec(
                select(FeishuBotConfig).where(FeishuBotConfig.is_enabled == True)
            ).all()
            ids.update(b.app_id for b in bots)
            onboarding = s.exec(select(FeishuOnboardingConfig).where(FeishuOnboardingConfig.enabled == True)).first()
            if onboarding:
                ids.add("onboarding")
    except Exception:
        pass
    return ids


def _get_bot_configs(session):
    return session.exec(
        select(FeishuBotConfig).where(FeishuBotConfig.is_enabled == True)
    ).all()


def _bot_main(app_id):
    """Spawn and monitor a feishu_worker subprocess. Auto-restart on crash
    with exponential backoff (3s → 6s → 12s → ... → max 300s).
    Reset backoff after a successful connection lasting > 60s."""
    crash_count = 0
    consec_success = 0

    while not _stop.is_set():
        try:
            logger.info("Feishu worker spawn | app=%s attempt=%d", app_id[:14], crash_count + 1)
            proc = subprocess.Popen(
                [_VENV_PYTHON, _WORKER_SCRIPT, app_id],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )
            with open(_pid_file(app_id), "w") as pf:
                pf.write(str(proc.pid))

            with _bot_lock:
                _bot_connections[app_id] = {
                    "proc": proc, "app_id": app_id,
                    "connected_at": datetime.now(),
                }

            t_start = time.time()
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                logger.info("Feishu worker[%s]: %s", app_id[:14], line)

            proc.wait()
            elapsed = time.time() - t_start
            if elapsed > 60:
                crash_count = 0
                consec_success += 1
            logger.warning(
                "Feishu worker exited | app=%s code=%d elapsed=%.0fs successes=%d",
                app_id[:14], proc.returncode, elapsed, consec_success,
            )

        except Exception as e:
            logger.error("Feishu worker err | app=%s err=%s", app_id[:14], str(e)[:200])

        with _bot_lock:
            _bot_connections.pop(app_id, None)

        if _stop.is_set():
            break

        crash_count += 1
        delay = min(3 * (2 ** (crash_count - 1)), 300)
        logger.info(
            "Feishu worker backoff | app=%s delay=%ds crash_count=%d",
            app_id[:14], delay, crash_count,
        )
        time.sleep(delay)


def _onboarding_main():
    """Keep the dedicated new-member event listener alive."""
    while not _stop.is_set():
        try:
            proc = subprocess.Popen([_VENV_PYTHON, _ONBOARDING_WORKER_SCRIPT], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            with open(_pid_file("onboarding"), "w") as pid_file:
                pid_file.write(str(proc.pid))
            for line in proc.stdout:
                if line.strip():
                    logger.info("Onboarding worker: %s", line.strip())
        except Exception as exc:
            logger.error("Onboarding worker error: %s", str(exc)[:200])
        if not _stop.is_set():
            time.sleep(5)


def _ensure_system_config(session):
    defaults = {"feishu_enabled": "true", "feishu_ws_connected": "false"}
    for key, val in defaults.items():
        if not session.get(SystemConfig, key):
            session.add(SystemConfig(key=key, value=val))
    session.commit()


def _try_acquire_lock(lock_path: str):
    """Try acquiring an exclusive advisory lock. Returns fd or None.

    Uses fcntl on Linux, portable file-based fallback on Windows.
    """
    try:
        import fcntl
        fd = open(lock_path, "w")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except (ImportError, ModuleNotFoundError):
        # Windows fallback: use a pid-file approach
        try:
            fd = open(lock_path, "x")  # exclusive create
            fd.write(str(_os.getpid()))
            fd.flush()
            return fd
        except FileExistsError:
            return None
    except (IOError, OSError):
        return None


def _release_lock(fd) -> None:
    """Release a previously acquired lock."""
    if fd is None:
        return
    try:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_UN)
    except (ImportError, ModuleNotFoundError, AttributeError):
        pass
    try:
        fd.close()
    except Exception:
        pass


def start_feishu_gateway():
    """启动飞书网关（文件锁单例：仅一个 worker 持有）。

    解决多 gunicorn worker 同时 spawn feishu_worker 子进程导致 OOM 的根本问题。
    """
    global _gateway_lock_fd

    _gateway_lock_fd = _try_acquire_lock(_GATEWAY_LOCK)
    if _gateway_lock_fd is None:
        logger.info("Feishu gateway: another worker manages, skipping")
        return

    _stop.clear()

    with Session(engine) as s:
        _ensure_system_config(s)
        bots = _get_bot_configs(s)
        onboarding = s.exec(select(FeishuOnboardingConfig).where(FeishuOnboardingConfig.enabled == True)).first()

    if not bots:
        logger.info("Feishu gateway: no enabled bots")
        return

    started = 0
    for bot in bots:
        if not bot.app_id or not bot.app_secret:
            logger.warning("Feishu bot '%s' no credentials", bot.bot_name)
            continue
        if _is_worker_alive(bot.app_id):
            logger.info("Feishu worker already alive for %s, skip", bot.bot_name)
            continue
        t = threading.Thread(
            target=_bot_main, args=(bot.app_id,),
            daemon=True, name="feishu-bot-" + bot.agent_key,
        )
        t.start()
        started += 1

    if onboarding and onboarding.app_id and onboarding.app_secret and not _is_worker_alive("onboarding"):
        threading.Thread(target=_onboarding_main, daemon=True, name="feishu-onboarding").start()
        started += 1

    if started:
        logger.info("Feishu gateway SINGLETON: started %d workers (total %d bots)", started, len(bots))
    else:
        logger.info("Feishu gateway SINGLETON: all %d workers already alive", len(bots))


def stop_feishu_gateway():
    """Kill all feishu_worker processes + release gateway lock."""
    global _gateway_lock_fd
    _stop.set()
    _kill_all_workers()
    with _bot_lock:
        _bot_connections.clear()
    _release_lock(_gateway_lock_fd)
    _gateway_lock_fd = None
    logger.info("Feishu gateway stopped")


def restart_feishu_gateway():
    """Full restart: kill all workers, then respawn for every enabled bot."""
    stop_feishu_gateway()
    time.sleep(0.5)
    start_feishu_gateway()


def get_feishu_status():
    """Return connection status for all enabled bots."""
    try:
        with Session(engine) as s:
            db_bots = s.exec(
                select(FeishuBotConfig).where(FeishuBotConfig.is_enabled == True)
            ).all()
    except Exception:
        db_bots = []

    configured = len(db_bots)
    connected = 0
    bots_status = {}

    for b in db_bots:
        alive = _is_worker_alive(b.app_id)
        if alive:
            connected += 1
        bots_status[b.app_id] = {
            "bot_name": b.bot_name,
            "agent_key": b.agent_key,
            "is_connected": alive,
            "connected_since": "",
        }

    return {
        "configured_bots": configured,
        "connected_bots": connected,
        "bots": bots_status,
    }
