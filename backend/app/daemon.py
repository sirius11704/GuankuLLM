"""
guanku_daemon.py — 独立后台管理进程

管理所有后台任务（飞书Gateway + APScheduler），与 gunicorn Web 服务分离。
增删 Agent 只需通过 Web UI 修改 DB，daemon 每 30 秒自动检测变更并启停 worker。

Architecture:
  guanku_daemon.service (single process, no fork)
    ├─ manage_feishu_workers()  → spawns/restarts feishu_worker.py subprocesses
    └─ manage_schedulers()      → APScheduler (news + training + report)
"""
from __future__ import annotations

import logging
import os
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime

try:
    import fcntl
    _has_fcntl = True
except ImportError:
    _has_fcntl = False

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [daemon] %(levelname)s %(message)s",
)
logger = logging.getLogger("daemon")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

_stop_event = threading.Event()
signal.signal(signal.SIGTERM, lambda *_: _stop_event.set())
signal.signal(signal.SIGINT, lambda *_: _stop_event.set())

# ── 路径常量 ──
# daemon.py is at backend/app/daemon.py → project root = ../../
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_VENV_PYTHON = os.path.join(_PROJECT_ROOT, ".venv", "bin", "python3")
_WORKER_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "services", "feishu_worker.py")
_LOCK_PATH = os.path.join(_PROJECT_ROOT, ".guanku_daemon_lock")
# PID files must live in backend/ (not backend/app/) — matches feishu_gateway.py's _PID_DIR
_PID_ROOT = _PROJECT_ROOT


def _pid_file(app_id: str) -> str:
    return os.path.join(_PID_ROOT, ".feishu_pid_" + app_id.replace("/", "_"))


# ── 飞书 Worker 管理 ──

def manage_feishu_workers() -> None:
    """单 Bot 每进程模式：每个启用的 Bot spawn 一个独立 worker。

    关键：启动时清杀所有孤儿 worker（防 WebSocket 连接被旧进程抢断），
    之后用 PID 文件确保重复不启动。
    """
    from sqlmodel import Session, select
    from app.database import engine
    from app.models.feishu import FeishuBotConfig

    # ── 启动时清除所有孤儿 worker ──
    killed = 0
    try:
        for line in subprocess.check_output(["pgrep", "-f", "feishu_worker.py"], text=True).splitlines():
            pid = int(line.strip())
            try:
                os.kill(pid, signal.SIGKILL)
                killed += 1
            except OSError:
                pass
    except Exception:
        pass
    if killed:
        logger.info("Cleaned %d orphan feishu workers", killed)
        time.sleep(1.5)

    _procs: dict[str, subprocess.Popen] = {}
    last_seen: set[str] = set()

    while not _stop_event.is_set():
        try:
            with Session(engine) as s:
                bots = list(s.exec(
                    select(FeishuBotConfig).where(
                        FeishuBotConfig.is_enabled == True,
                        FeishuBotConfig.app_id != "",
                        FeishuBotConfig.app_secret != "",
                    )
                ).all())

            current: set[str] = set()
            for bot in bots:
                current.add(bot.app_id)

                # 如果已有存活 worker（PID 文件 + 进程存活），跳过
                try:
                    with open(_pid_file(bot.app_id)) as pf:
                        old_pid = int(pf.read().strip())
                    os.kill(old_pid, 0)  # 检查进程是否存在
                    continue  # 活着，跳过
                except Exception:
                    pass  # 不存在或已死，需要启动

                logger.info("Starting worker: %s (@%s)", bot.bot_name, bot.agent_key)
                p = subprocess.Popen(
                    [_VENV_PYTHON, _WORKER_SCRIPT, bot.app_id],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                with open(_pid_file(bot.app_id), "w") as pf:
                    pf.write(str(p.pid))

            # Stop removed bots (kill by PID file)
            for aid in last_seen - current:
                logger.info("Stopping worker: %s", aid[:14])
                try: os.remove(_pid_file(aid))
                except Exception: pass

            last_seen = current

        except Exception as e:
            logger.error("Feishu management error: %s", str(e)[:200])

        for _ in range(30):
            if _stop_event.is_set():
                break
            time.sleep(1)

    for aid, p in list(_procs.items()):
        if p and p.poll() is None:
            p.terminate()
            try: p.wait(timeout=3)
            except Exception: p.kill()


# ── 调度器管理 ──

def manage_schedulers() -> None:
    """管理所有 APScheduler 定时任务。"""
    from apscheduler.schedulers.background import BackgroundScheduler
    scheduler = BackgroundScheduler()

    try:
        from app.services.news_scheduler import fetch_construction_news
        scheduler.add_job(fetch_construction_news, "interval", hours=4, id="news_fetch", replace_existing=True)
        scheduler.add_job(fetch_construction_news, "date", run_date=datetime.now(), id="news_bootstrap", replace_existing=True)
        logger.info("News scheduler OK")
    except Exception as e:
        logger.warning("News scheduler: %s", e)

    try:
        from app.services.training_scheduler import start_training_scheduler
        start_training_scheduler()
        logger.info("Training scheduler OK")
    except Exception as e:
        logger.warning("Training scheduler: %s", e)

    try:
        from app.services.feishu_report_engine import FeishuReportEngine
        scheduler.add_job(FeishuReportEngine.tick, "interval", minutes=1, id="report_tick", replace_existing=True)
        logger.info("Report scheduler OK")
    except Exception as e:
        logger.warning("Report scheduler: %s", e)

    scheduler.start()

    while not _stop_event.is_set():
        time.sleep(1)

    try:
        scheduler.shutdown(wait=False)
    except Exception:
        pass


# ── 主入口 ──

def _acquire_lock() -> bool:
    if _has_fcntl:
        try:
            fd = open(_LOCK_PATH, "w")
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fd.write(str(os.getpid()))
            fd.flush()
            return True
        except (IOError, OSError):
            return False
    else:
        # Windows: exclusive create
        try:
            fd = open(_LOCK_PATH, "x")
            fd.write(str(os.getpid()))
            fd.close()
            return True
        except FileExistsError:
            return False


def main() -> None:
    if not _acquire_lock():
        logger.error("Another daemon instance is already running.")
        sys.exit(0)

    logger.info("=== Guanku Daemon starting ===")

    from app.database import create_db_and_tables, _enable_db_wal
    _enable_db_wal()
    create_db_and_tables()

    # 种子 Agent 占位符
    from sqlmodel import Session, select
    from app.database import engine
    from app.models.feishu import FeishuBotConfig
    _bot_names = {
        "project_planner": "项目助理", "resource_advisor": "资源顾问",
        "log_manager": "日志专员", "document_writer": "文档助手",
        "report_engine": "报告引擎", "cost_analyst": "投资测算",
        "visual_designer": "可视化", "knowledge_consultant": "知识顾问",
        "file_formatter": "文件格式师", "orchestrator": "协调中枢",
        "quality_checker": "质量验证", "general_consulting": "通用咨询",
        "admin": "管理员",
    }
    with Session(engine) as ses:
        ex = set(b.agent_key for b in ses.exec(select(FeishuBotConfig)).all())
        added = 0
        for ak, name in _bot_names.items():
            if ak not in ex:
                ses.add(FeishuBotConfig(agent_key=ak, bot_name=name, app_id="", app_secret="", is_enabled=False))
                added += 1
        if added:
            ses.commit()
            logger.info("Seeded %d new bot configs", added)

    # 启动两个管理线程
    t1 = threading.Thread(target=manage_feishu_workers, daemon=True, name="feishu-mgr")
    t2 = threading.Thread(target=manage_schedulers, daemon=True, name="sched-mgr")
    t1.start()
    t2.start()

    logger.info("Daemon running. Bots auto-managed /30s. Ctrl-C to stop.")
    try:
        while not _stop_event.is_set():
            time.sleep(1)
    except KeyboardInterrupt:
        pass

    logger.info("Shutting down...")
    _stop_event.set()
    t1.join(timeout=5)
    t2.join(timeout=5)
    logger.info("Daemon stopped.")


if __name__ == "__main__":
    main()
