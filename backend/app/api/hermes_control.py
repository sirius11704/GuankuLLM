"""
Hermes 控制面板 API
管理员可视化操作 Hermes: 健康检查、诊断、修复、任务管理、用量统计
"""
import subprocess
from datetime import datetime, date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.api import deps
from app.api.deps import get_session, get_current_user
from app.models.user import User, UserRole
from app.models.system import SystemConfig
from app.services.hermes_client import HermesClient

router = APIRouter(prefix="/hermes-control", tags=["hermes-control"])
_hermes = HermesClient()


class KillTaskRequest(BaseModel):
    task_id: str


# ── 健康检查 ──

@router.get("/health")
def hermes_health(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    h = _hermes.health_check()
    return {"ok": h["ok"], "version": h.get("version", ""),
            "response_ms": h.get("response_ms", 0), "error": h.get("error")}


# ── 系统状态 ──

@router.get("/system-status")
def system_status(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    cfgs = session.exec(select(SystemConfig)).all()
    cfg = {c.key: c.value for c in cfgs}
    from app.models.wecom import WeComBinding as _WB, WeComMessageLog as _WML
    ts = datetime.combine(date.today(), datetime.min.time())
    bindings = session.exec(select(_WB).where(_WB.is_active == True)).all()
    today_msgs = len(session.exec(select(_WML).where(_WML.created_at >= ts)).all())
    h = _hermes.health_check()
    return {
        "active_model": cfg.get("active_model", "?"),
        "deepseek_model": cfg.get("deepseek_model", "?"),
        "hermes_online": h["ok"],
        "binding_count": len(bindings),
        "today_messages": today_msgs,
    }


# ── 活跃任务 ──

@router.get("/tasks")
def active_tasks(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    try:
        from app.services.hermes_task_tracker import get_tracker
        active = get_tracker().active_tasks()
        tasks = []
        for t in active:
            p = t.get("prompt", "")
            tasks.append({
                "id": t.get("id", "?")[:20],
                "caller": t.get("caller", "?"),
                "elapsed_sec": round(t.get("elapsed_sec", 0), 1),
                "prompt_preview": p[:80] + ("..." if len(p) > 80 else ""),
            })
        return {"active_count": len(tasks), "tasks": tasks}
    except Exception as e:
        return {"active_count": 0, "tasks": [], "error": str(e)}


# ── 终止任务 ──

@router.post("/tasks/kill")
def kill_task(
    req: KillTaskRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    try:
        from app.services.hermes_task_tracker import get_tracker
        tracker = get_tracker()
        matched = [t for t in tracker.active_tasks() if req.task_id in t.get("id", "")]
        if not matched:
            raise HTTPException(status_code=404, detail=f"未找到匹配任务: {req.task_id}")
        for t in matched:
            tracker.cancel_task(t["id"])
        return {"message": f"已终止 {len(matched)} 个任务", "killed": len(matched)}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── 自诊断 ──

@router.post("/diagnose")
def hermes_diagnose(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    import os as _os
    checks = []
    bin_ok = _os.path.isfile(_hermes.bin)
    checks.append({"name": "二进制文件", "ok": bin_ok,
                   "detail": _hermes.bin if bin_ok else f"文件不存在: {_hermes.bin}"})
    if bin_ok:
        try:
            r = subprocess.run([_hermes.bin, "--version"], capture_output=True,
                             text=True, timeout=10)
            ver = (r.stdout or r.stderr or "?").strip()
            checks.append({"name": "版本检查", "ok": r.returncode == 0, "detail": ver[:100]})
        except subprocess.TimeoutExpired:
            checks.append({"name": "版本检查", "ok": False, "detail": "命令超时(10s)"})
        except Exception as e:
            checks.append({"name": "版本检查", "ok": False, "detail": str(e)[:100]})
    else:
        checks.append({"name": "版本检查", "ok": False, "detail": "二进制不存在"})

    h = _hermes.health_check()
    checks.append({"name": "快速响应", "ok": h["ok"],
                   "detail": f"{h.get('response_ms',0)}ms" if h["ok"] else h.get("error","?")})

    try:
        from app.services.hermes_task_tracker import get_tracker
        n = len(get_tracker().active_tasks())
        checks.append({"name": "活跃任务", "ok": n < 10, "detail": f"{n} 个"})
    except Exception:
        checks.append({"name": "活跃任务", "ok": False, "detail": "获取失败"})

    try:
        from app.database import _sqlite_db_path
        import sqlite3
        conn = sqlite3.connect(_sqlite_db_path())
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        conn.close()
        checks.append({"name": "DB WAL", "ok": mode.lower() == "wal", "detail": mode})
    except Exception as e:
        checks.append({"name": "DB WAL", "ok": False, "detail": str(e)[:100]})

    all_ok = all(c["ok"] for c in checks)
    rec = ["所有检查通过，Hermes 运行正常"] if all_ok else \
          [f"「{c['name']}」未通过" for c in checks if not c["ok"]]
    return {"ok": all_ok, "checks": checks, "recommendation": "; ".join(rec)}


# ── 自修复 ──

@router.post("/repair")
def hermes_repair(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    import os as _os
    results = []
    if not _os.path.isfile(_hermes.bin):
        return {"ok": False, "message": "Hermes 二进制文件不存在",
                "results": [{"step": "二进制检查", "ok": False, "detail": _hermes.bin}]}
    results.append({"step": "二进制检查", "ok": True, "detail": _hermes.bin})

    try:
        r = subprocess.run([_hermes.bin, "--version"], capture_output=True,
                         text=True, timeout=15)
        if r.returncode == 0:
            ver = (r.stdout or r.stderr or "?").strip()
            results.append({"step": "进程响应", "ok": True, "detail": ver[:100]})
        else:
            results.append({"step": "进程响应", "ok": False,
                          "detail": f"退出码{r.returncode}: {(r.stderr or '')[:100]}"})
    except subprocess.TimeoutExpired:
        return {"ok": False, "message": "Hermes进程无响应，建议执行: pkill -f hermes",
                "results": results, "recovery_cmd": "pkill -f hermes"}

    h = _hermes.health_check()
    results.append({"step": "健康检查", "ok": h["ok"],
                    "detail": f"{h.get('response_ms',0)}ms" if h["ok"] else h.get("error","?")})

    try:
        from app.database import _sqlite_db_path
        import sqlite3
        conn = sqlite3.connect(_sqlite_db_path())
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        conn.close()
        results.append({"step": "数据库检查", "ok": True, "detail": f"WAL={mode}"})
    except Exception as e:
        results.append({"step": "数据库检查", "ok": False, "detail": str(e)[:100]})

    all_ok = all(r["ok"] for r in results)
    return {"ok": all_ok,
            "message": "所有检查通过，Hermes 运行正常" if all_ok else "部分检查未通过",
            "results": results}


# ── 今日用量 ──

@router.get("/daily-usage")
def daily_usage(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    from app.models.feishu import FeishuUserBinding
    from app.models.token_usage import TokenTransaction, TokenTransactionType
    td = date.today()
    ts = datetime.combine(td, datetime.min.time())
    bindings = session.exec(select(FeishuUserBinding).where(FeishuUserBinding.is_active == True)).all()
    bd = []
    for binding in bindings:
        if not binding.system_user_id:
            continue
        user = session.get(User, binding.system_user_id)
        bd.append({"name": (user.full_name if user else "") or binding.feishu_name or binding.feishu_union_id[-8:],
                   "feishu_name": binding.feishu_name, "messages_today": 0,
                   "daily_limit": 0, "priority": "normal"})
    txs = session.exec(select(TokenTransaction).where(
        TokenTransaction.transaction_type == TokenTransactionType.USAGE,
        TokenTransaction.created_at >= ts)).all()
    total_tokens = sum(t.total_tokens for t in txs)
    total_cost = round(sum(t.amount for t in txs), 4)
    by_user = {}
    for t in txs:
        uid = str(t.user_id)
        if uid not in by_user:
            u = session.get(User, t.user_id)
            by_user[uid] = {"name": (u.full_name or u.username) if u else uid, "tokens": 0, "count": 0}
        by_user[uid]["tokens"] += t.total_tokens
        by_user[uid]["count"] += 1
    tu = sorted(by_user.values(), key=lambda x: -x["tokens"])[:10]
    return {"date": td.isoformat(), "total_messages": len(bindings),
            "total_tokens": total_tokens, "total_cost": total_cost,
            "bindings": bd, "token_users": tu}


@router.get("/operations-dashboard")
def operations_dashboard(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """Single source of truth for the administrator Hermes operations console."""
    from app.models.feishu import FeishuBotConfig, FeishuUserBinding
    from app.models.token_usage import TokenTransaction, TokenTransactionType
    from app.services.feishu_gateway import get_feishu_status
    from app.services.hermes_task_tracker import get_tracker

    snapshot = get_tracker().snapshot()
    active_tasks = get_tracker().active_tasks()
    today_start = datetime.combine(date.today(), datetime.min.time())
    transactions = session.exec(select(TokenTransaction).where(
        TokenTransaction.transaction_type == TokenTransactionType.USAGE,
        TokenTransaction.created_at >= today_start,
    )).all()
    token_by_user = {}
    for tx in transactions:
        user = session.get(User, tx.user_id)
        name = (user.full_name or user.username) if user else str(tx.user_id)
        row = token_by_user.setdefault(name, {"name": name, "tokens": 0, "calls": 0})
        row["tokens"] += tx.total_tokens
        row["calls"] += 1

    gateway = get_feishu_status()
    enabled_bots = session.exec(select(FeishuBotConfig).where(FeishuBotConfig.is_enabled == True)).all()
    bound_users = session.exec(select(FeishuUserBinding).where(
        FeishuUserBinding.is_active == True,
        FeishuUserBinding.system_user_id != None,
    )).all()
    alerts = []
    for task in active_tasks:
        if task.get("elapsed_sec", 0) >= max(int(task.get("timeout", 90)), 90):
            alerts.append({"level": "critical", "type": "任务超时", "task": task})
        elif task.get("elapsed_sec", 0) >= 60:
            alerts.append({"level": "warning", "type": "任务耗时过长", "task": task})
    for task in snapshot.get("history", [])[:20]:
        if task.get("status") in ("failed", "timeout"):
            alerts.append({"level": "warning", "type": "近期任务异常", "task": task})

    return {
        "generated_at": datetime.now().isoformat(),
        "health": {"hermes": snapshot.get("is_healthy", False), "detail": snapshot.get("health") or {}},
        "feishu": {
            "enabled_bots": len(enabled_bots),
            "connected_bots": sum(1 for bot in enabled_bots if gateway.get("bots", {}).get(bot.app_id, {}).get("is_connected")),
            "bound_users": len(bound_users),
        },
        "summary": {
            "active_tasks": len(active_tasks),
            "total_calls": snapshot.get("stats", {}).get("total_calls", 0),
            "success_count": snapshot.get("stats", {}).get("total_ok", 0),
            "failure_count": snapshot.get("stats", {}).get("total_failures", 0) + snapshot.get("stats", {}).get("total_timeouts", 0),
            "average_elapsed_ms": snapshot.get("stats", {}).get("avg_elapsed_ms", 0),
            "today_tokens": sum(tx.total_tokens for tx in transactions),
        },
        "active_tasks": active_tasks,
        "history": snapshot.get("history", []),
        "alerts": alerts[:20],
        "token_users": sorted(token_by_user.values(), key=lambda row: -row["tokens"])[:10],
    }


# ── KB统计 ──

@router.get("/kb-stats")
def kb_stats(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    from app.models.knowledge import KnowledgeItem
    items = session.exec(select(KnowledgeItem)).all()
    by_cat = {}
    for item in items:
        cat = item.category or "未分类"
        by_cat[cat] = by_cat.get(cat, 0) + 1
    return {"total": len(items),
            "by_category": [{"category": k, "count": v}
                          for k, v in sorted(by_cat.items(), key=lambda x: -x[1])]}


# ── 记忆管理 API ──

class MemoryUpdateRequest(BaseModel):
    key: str = ""
    value: str = ""
    confidence: float = 0.0
    category: str = ""


@router.get("/memory/{user_id}")
def get_user_memories(
    user_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """获取某个用户的所有记忆。"""
    from app.models.hermes_memory import HermesMemory as _HM
    mems = session.exec(
        select(_HM).where(_HM.user_id == user_id).order_by(_HM.confidence.desc())
    ).all()
    u = session.get(User, user_id)
    return {
        "user_id": user_id,
        "username": u.username if u else "?",
        "full_name": u.full_name if u else "?",
        "count": len(mems),
        "memories": [
            {
                "id": m.id, "key": m.key, "value": m.value,
                "confidence": m.confidence, "category": m.category or "preference",
                "source": getattr(m, "source", "inferred") or "inferred",
                "created_at": m.created_at.isoformat() if m.created_at else "",
                "updated_at": m.updated_at.isoformat() if m.updated_at else "",
            }
            for m in mems
        ],
    }


@router.put("/memory/{memory_id}")
def update_memory(
    memory_id: int, req: MemoryUpdateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员编辑一条记忆。"""
    from app.models.hermes_memory import HermesMemory as _HM
    mem = session.get(_HM, memory_id)
    if not mem:
        raise HTTPException(status_code=404, detail="记忆不存在")
    if req.key:
        mem.key = req.key
    if req.value:
        mem.value = req.value
    if req.confidence > 0:
        mem.confidence = min(1.0, req.confidence)
    if req.category:
        mem.category = req.category
    mem.source = "admin"
    mem.updated_at = datetime.now()
    session.add(mem)
    session.commit()
    return {"message": "记忆已更新", "id": mem.id}


@router.delete("/memory/{memory_id}")
def delete_memory(
    memory_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """管理员删除一条记忆。"""
    from app.models.hermes_memory import HermesMemory as _HM
    mem = session.get(_HM, memory_id)
    if not mem:
        raise HTTPException(status_code=404, detail="记忆不存在")
    session.delete(mem)
    session.commit()
    return {"message": "记忆已删除", "id": memory_id}


@router.get("/memory-stats")
def memory_stats(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """记忆演化统计概览。"""
    from app.models.hermes_memory import HermesMemory as _HM
    all_mems = session.exec(select(_HM)).all()
    users_with_memory = len(set(m.user_id for m in all_mems))
    by_source = {}
    for m in all_mems:
        src = getattr(m, "source", "inferred") or "inferred"
        by_source[src] = by_source.get(src, 0) + 1
    by_category = {}
    for m in all_mems:
        cat = m.category or "preference"
        by_category[cat] = by_category.get(cat, 0) + 1
    high_conf = sum(1 for m in all_mems if m.confidence >= 0.7)
    return {
        "total_memories": len(all_mems),
        "users_with_memory": users_with_memory,
        "high_confidence": high_conf,
        "by_source": by_source,
        "by_category": by_category,
    }


# ── Hermes 项目文件读写（管理员编辑 soul.md / agents.md / mcp.json） ──

ALLOWED_PROJECT_FILES = {"soul.md", "agents.md", "mcp.json", "memory.md"}


class ProjectFileUpdate(BaseModel):
    content: str


@router.get("/project-files/{filename}")
def get_project_file(
    filename: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """读取 Hermes 项目文件内容。"""
    import os as _os
    from app.services.hermes_client import HERMES_PROJECT_DIR

    if filename not in ALLOWED_PROJECT_FILES:
        raise HTTPException(status_code=400, detail="不支持的文件名: {}".format(filename))

    fp = _os.path.join(HERMES_PROJECT_DIR, filename)
    if not _os.path.isfile(fp):
        raise HTTPException(status_code=404, detail="文件不存在: {}".format(filename))

    try:
        with open(fp, "r", encoding="utf-8") as f:
            content = f.read()
        st = _os.stat(fp)
        return {
            "filename": filename,
            "content": content,
            "size_bytes": st.st_size,
            "last_modified": datetime.fromtimestamp(st.st_mtime).isoformat(),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail="读取文件失败: {}".format(str(e)[:200]))


@router.put("/project-files/{filename}")
def save_project_file(
    filename: str,
    body: ProjectFileUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """保存 Hermes 项目文件内容。自动备份 + 原子写入。"""
    import os as _os
    from app.services.hermes_client import HERMES_PROJECT_DIR

    if filename not in ALLOWED_PROJECT_FILES:
        raise HTTPException(status_code=400, detail="不支持的文件名: {}".format(filename))

    content = (body.content or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="文件内容不能为空")

    # JSON 合法性校验
    if filename.endswith(".json"):
        import json as _json
        try:
            _json.loads(content)
        except _json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail="JSON 格式错误: {}".format(str(e)[:200]))

    fp = _os.path.join(HERMES_PROJECT_DIR, filename)

    # 备份
    backups_dir = _os.path.join(HERMES_PROJECT_DIR, ".backups")
    _os.makedirs(backups_dir, exist_ok=True)
    if _os.path.isfile(fp):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = "{}.{}.bak".format(filename, ts)
        backup_path = _os.path.join(backups_dir, backup_name)
        try:
            with open(fp, "r", encoding="utf-8") as src:
                with open(backup_path, "w", encoding="utf-8") as dst:
                    dst.write(src.read())
            # 只保留最近 10 个备份
            all_baks = sorted([
                f for f in _os.listdir(backups_dir) if f.startswith(filename + ".")
            ], reverse=True)
            for old in all_baks[10:]:
                try:
                    _os.remove(_os.path.join(backups_dir, old))
                except OSError:
                    pass
        except Exception as e:
            logger.warning("Hermes file backup failed: %s", str(e)[:200])

    # 原子写入
    try:
        tmp = fp + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(content)
        _os.replace(tmp, fp)
    except Exception as e:
        if _os.path.exists(tmp):
            try:
                _os.remove(tmp)
            except OSError:
                pass
        raise HTTPException(status_code=500, detail="写入文件失败: {}".format(str(e)[:200]))

    logger.info(
        "Hermes project file saved | user=%s filename=%s len=%d",
        current_user.username, filename, len(content),
    )

    return {
        "message": "文件已保存，Hermes 下次调用时自动生效",
        "filename": filename,
        "size_bytes": len(content.encode("utf-8")),
    }
