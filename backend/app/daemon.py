"""
guanku_daemon.py — 独立后台管理进程

管理所有后台任务（飞书Gateway + APScheduler），与 gunicorn Web 服务分离。
增删 Agent 通过 Web UI 修改 DB，daemon 每 60 秒自动检测变更并重启 gateway。

Architecture:
  guanku_daemon.service (single process, no fork)
    ├─ manage_feishu_gateway()  → 委托给 feishu_gateway.py（单例文件锁保护）
    └─ manage_schedulers()      → APScheduler (news + training + report)
"""
from __future__ import annotations

import logging
import os
import signal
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
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LOCK_PATH = os.path.join(_PROJECT_ROOT, ".guanku_daemon_lock")


# ── 飞书 Gateway 管理（统一委托给 feishu_gateway.py）──

def manage_feishu_gateway() -> None:
    """统一管理飞书 Worker 生命周期。

    所有 worker 管理委托给 feishu_gateway.py 的 start_feishu_gateway()，
    它通过文件锁确保只有一个实例管理 worker。
    每 60 秒检测 Agent 配置变更（新增/删除 Bot），自动重启 gateway 应用更改。
    """
    from app.services.feishu_gateway import (
        start_feishu_gateway, restart_feishu_gateway,
        stop_feishu_gateway, get_feishu_status,
    )
    from app.database import engine
    from sqlmodel import Session, select
    from app.models.feishu import FeishuBotConfig

    # 首次启动
    start_feishu_gateway()
    logger.info("Feishu gateway initialized")

    def _get_bot_snapshot() -> frozenset:
        try:
            with Session(engine) as s:
                bots = s.exec(
                    select(FeishuBotConfig).where(
                        FeishuBotConfig.is_enabled == True,
                        FeishuBotConfig.app_id != "",
                        FeishuBotConfig.app_secret != "",
                    )
                ).all()
                return frozenset(
                    (b.app_id, b.agent_key, b.bot_name) for b in bots
                )
        except Exception:
            return frozenset()

    last_snapshot = _get_bot_snapshot()
    check_count = 0

    while not _stop_event.is_set():
        time.sleep(10)
        check_count += 1

        # 每 60 秒检查一次
        if check_count % 6 != 0:
            continue

        try:
            current = _get_bot_snapshot()
            if current != last_snapshot:
                added = current - last_snapshot
                removed = last_snapshot - current
                if added:
                    logger.info(
                        "Bot config changed: +%d bots → %s",
                        len(added),
                        ", ".join(f"{name}(@{key})" for _, key, name in added),
                    )
                if removed:
                    logger.info(
                        "Bot config changed: -%d bots → %s",
                        len(removed),
                        ", ".join(f"{name}(@{key})" for _, key, name in removed),
                    )
                logger.info("Restarting feishu gateway to apply changes...")
                restart_feishu_gateway()
                last_snapshot = current
            else:
                # 定期健康检查：gateway 报告的 connected 数为 0 但应有 bot → 重启
                status = get_feishu_status()
                if status["configured_bots"] > 0 and status["connected_bots"] == 0:
                    logger.warning(
                        "All %d workers disconnected — restarting gateway",
                        status["configured_bots"],
                    )
                    restart_feishu_gateway()
        except Exception as e:
            logger.error("Gateway health check error: %s", str(e)[:200])

    stop_feishu_gateway()
    logger.info("Feishu gateway stopped")


# ── 调度器管理 ──

def manage_schedulers() -> None:
    """管理所有 APScheduler 定时任务。"""
    from apscheduler.schedulers.background import BackgroundScheduler
    scheduler = BackgroundScheduler()

    try:
        from app.services.news_scheduler import fetch_construction_news
        scheduler.add_job(
            fetch_construction_news, "interval", hours=4,
            id="news_fetch", replace_existing=True,
        )
        scheduler.add_job(
            fetch_construction_news, "date", run_date=datetime.now(),
            id="news_bootstrap", replace_existing=True,
        )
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
        scheduler.add_job(
            FeishuReportEngine.tick, "interval", minutes=1,
            id="report_tick", replace_existing=True,
        )
        logger.info("Report scheduler OK")
    except Exception as e:
        logger.warning("Report scheduler: %s", e)

    try:
        from app.services.feishu_push_engine import FeishuPushEngine
        scheduler.add_job(
            FeishuPushEngine.tick, "interval", minutes=1,
            id="push_tick", replace_existing=True,
        )
        logger.info("Push scheduler OK")
    except Exception as e:
        logger.warning("Push scheduler: %s", e)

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

    # 种子 Agent 占位符（11 个标准 Agent）
    from sqlmodel import Session, select
    from app.database import engine
    from app.models.feishu import FeishuBotConfig
    _bot_names = {
        "knowledge_consultant": "知识顾问",
        "executive_secretary": "执行秘书",
        "project_assistant": "项目助理",
        "market_advisor": "市场顾问",
        "consulting_engineer": "咨询工程师",
        "cost_analyst": "造价分析师",
        "social_media_manager": "新媒体运营师",
        "orchestrator": "协调中枢",
        "admin": "系统管理员",
        "risk_analyst": "风险分析师",
        "quality_checker": "质量审核师",
    }
    with Session(engine) as ses:
        ex = set(b.agent_key for b in ses.exec(select(FeishuBotConfig)).all())
        added = 0
        for ak, name in _bot_names.items():
            if ak not in ex:
                ses.add(FeishuBotConfig(
                    agent_key=ak, bot_name=name,
                    app_id="", app_secret="", is_enabled=False,
                ))
                added += 1
        if added:
            ses.commit()
            logger.info("Seeded %d new bot configs", added)

    # 启动两个管理线程
    t1 = threading.Thread(target=manage_feishu_gateway, daemon=True, name="feishu-mgr")
    t2 = threading.Thread(target=manage_schedulers, daemon=True, name="sched-mgr")
    t1.start()
    t2.start()

    logger.info("Daemon running. Bots auto-managed /60s. Ctrl-C to stop.")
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
