from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select
from app.database import get_session
from app.models.system import SystemConfig, AccessLog
from app.models.user import User
from app.api import deps
from pydantic import BaseModel
from datetime import datetime
from app.services.api_key_service import get_api_key, set_api_key, get_key_status, mask_key

router = APIRouter()

class ConfigUpdate(BaseModel):
    active_model: str
    deepseek_api_key: str = ""
    deepseek_base_url: str = ""
    deepseek_model: str = ""
    deepseek_thinking_enabled: str = ""
    deepseek_reasoning_effort: str = ""
    qwen_api_key: str = ""
    qwen_base_url: str = ""
    gpt_api_key: str = ""
    gpt_base_url: str = ""
    gemini_api_key: str = ""
    gemini_base_url: str = ""
    # 企业微信
    wecom_webhook_key: str = ""
    wecom_bot_id: str = ""
    wecom_bot_secret: str = ""
    wecom_corp_id: str = ""
    wecom_enabled: str = "false"


class ApiKeyUpdateRequest(BaseModel):
    api_key: str


class ApiKeyStatusResponse(BaseModel):
    provider: str
    configured: bool
    masked_key: str

class AccessLogRead(BaseModel):
    id: int
    timestamp: datetime
    ip_address: str
    method: str
    path: str
    status_code: int
    process_time: float
    username: str = "Anonymous"
    is_registered: bool

@router.get("/config", response_model=Dict[str, str])
def get_system_config(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user)
):
    configs = session.exec(select(SystemConfig)).all()
    config_dict = {c.key: c.value for c in configs}
    
    # Defaults if missing
    defaults = {
        "active_model": "deepseek",
        "deepseek_api_key": "******", # Masked
        "deepseek_base_url": "https://api.deepseek.com",
        "deepseek_model": "deepseek-v4-pro",
        "deepseek_thinking_enabled": "true",
        "deepseek_reasoning_effort": "high",
        "qwen_api_key": "******", # Masked
        "qwen_base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "gpt_api_key": "",
        "gpt_base_url": "https://api.openai.com/v1",
        "gemini_api_key": "",
        "gemini_base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        # 企业微信
        "wecom_webhook_key": "",
        "wecom_bot_id": "",
        "wecom_bot_secret": "",
        "wecom_corp_id": "",
        "wecom_last_migration": "",
        "wecom_last_migrated_at": "",
        "wecom_ws_connected": "false",
        "wecom_enabled": "false",
    }
    
    for k, v in defaults.items():
        if k not in config_dict:
            config_dict[k] = v
    
    # Force mask API keys for security
    config_dict["deepseek_api_key"] = mask_key(get_api_key(session, "deepseek"))
    config_dict["qwen_api_key"] = mask_key(get_api_key(session, "qwen"))
    config_dict["gpt_api_key"] = mask_key(get_api_key(session, "gpt"))
    config_dict["gemini_api_key"] = mask_key(get_api_key(session, "gemini"))
            
    return config_dict

@router.post("/config")
def update_system_config(
    config: ConfigUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user)
):
    # Only allow updating active_model and base_urls, ignore API keys
    data = config.dict()
    allowed_keys = [
        "active_model", "deepseek_base_url", "qwen_base_url", "gpt_base_url", "gemini_base_url",
        "deepseek_model", "deepseek_thinking_enabled", "deepseek_reasoning_effort",
        "wecom_webhook_key", "wecom_bot_id", "wecom_bot_secret", "wecom_corp_id", "wecom_enabled",
    ]

    wecom_keys = ["wecom_webhook_key", "wecom_bot_id", "wecom_bot_secret", "wecom_corp_id", "wecom_enabled"]
    needs_ws_restart = False

    # 检测企业微信账号变更（bot_id 或 corp_id 变化）
    old_bot_id = (session.get(SystemConfig, "wecom_bot_id") or SystemConfig(key="wecom_bot_id", value="")).value
    old_corp_id = (session.get(SystemConfig, "wecom_corp_id") or SystemConfig(key="wecom_corp_id", value="")).value
    new_bot_id = data.get("wecom_bot_id", old_bot_id)
    new_corp_id = data.get("wecom_corp_id", old_corp_id)
    corp_changed = (
        (new_bot_id and new_bot_id != old_bot_id) or
        (new_corp_id and new_corp_id != old_corp_id)
    )

    for key, value in data.items():
        if key not in allowed_keys:
            continue

        db_config = session.get(SystemConfig, key)
        if not db_config:
            db_config = SystemConfig(key=key, value=value)
            session.add(db_config)
        else:
            db_config.value = value
            session.add(db_config)

        if key in wecom_keys:
            needs_ws_restart = True

    session.commit()

    # 企业微信账号变更 → 归档旧绑定的所有用户
    migration_result = None
    if corp_changed:
        from app.models.wecom import WeComBinding
        from datetime import datetime as dt

        active = session.exec(select(WeComBinding).where(WeComBinding.is_active == True)).all()
        archived_count = 0
        for b in active:
            b.is_active = False
            b.wecom_corp_id = old_corp_id or old_bot_id  # 记录旧企微标识
            session.add(b)
            archived_count += 1

        # 记录迁移事件
        now = dt.now().isoformat()
        migration_note = (
            f"BotID: {old_bot_id or '(none)'} → {new_bot_id or '(none)'} | "
            f"CorpID: {old_corp_id or '(none)'} → {new_corp_id or '(none)'} | "
            f"已归档 {archived_count} 个活跃绑定"
        )
        for mk, mv in [("wecom_last_migration", migration_note), ("wecom_last_migrated_at", now)]:
            existing = session.get(SystemConfig, mk)
            if existing:
                existing.value = mv
            else:
                session.add(SystemConfig(key=mk, value=mv))
        session.commit()
        migration_result = {"archived_bindings": archived_count, "message": migration_note}

    # 如果 WeCom 配置变更，重启 WebSocket 客户端
    if needs_ws_restart:
        try:
            from app.services.wecom_websocket_service import stop_websocket_client, start_websocket_client
            stop_websocket_client()
            start_websocket_client()
        except Exception:
            pass

    result = {"message": "Configuration updated"}
    if migration_result:
        result["corp_migration"] = migration_result
    return result


@router.get("/api-keys", response_model=List[ApiKeyStatusResponse])
def get_api_key_status(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    status = get_key_status(session)
    providers = ["deepseek", "qwen", "gpt", "gemini"]
    return [
        ApiKeyStatusResponse(
            provider=provider,
            configured=status.get(provider, False),
            masked_key=mask_key(get_api_key(session, provider)),
        )
        for provider in providers
    ]


@router.put("/api-keys/{provider}")
def rotate_provider_api_key(
    provider: str,
    payload: ApiKeyUpdateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    set_api_key(session, provider, payload.api_key)
    return {
        "message": f"{provider} API Key updated",
        "provider": provider,
        "configured": True,
    }

@router.get("/update-log")
def get_update_log(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user)
):
    try:
        with open("UPDATE_LOG.md", "r", encoding="utf-8") as f:
            content = f.read()
        
        # Parse markdown to separate versions
        import re
        lines = content.split('\n')
        logs = []
        current_log = {}
        buffer = []
        
        # Regex to match version headers like "## v0.3.3 (2026-01-12)"
        version_pattern = re.compile(r"^## (v[\d\.]+) \(([\d-]+)\)")
        
        for line in lines:
            match = version_pattern.match(line)
            if match:
                # Save previous log if exists
                if current_log:
                    current_log["content"] = "\n".join(buffer).strip()
                    logs.append(current_log)
                
                # Start new log
                current_log = {
                    "version": match.group(1),
                    "date": match.group(2),
                    "title": line.strip() # Keep full title for display
                }
                buffer = [] # Reset buffer, don't include header in content if we want separate header
                # Actually, user wants to see the log. Let's include the header in content or render separately.
                # Let's keep the header in content for ReactMarkdown to render nicely, 
                # OR we render header manually and content separately.
                # Let's put header in content so it looks like the original file but chunked.
                buffer.append(line)
            else:
                if current_log: # Only add lines if we are inside a version block
                    buffer.append(line)
        
        # Add the last log
        if current_log:
            current_log["content"] = "\n".join(buffer).strip()
            logs.append(current_log)
            
        return {"logs": logs}
    except Exception as e:
        print(f"Error parsing update log: {e}")
        return {"logs": []}

@router.get("/hermes/health")
def hermes_health_check(
    current_user: User = Depends(deps.get_current_admin_user),
):
    """检查 Hermes 是否在线 + 响应时间"""
    from app.services.hermes_client import HermesClient
    client = HermesClient()
    return client.health_check()


@router.get("/hermes/monitor")
def hermes_monitor(
    current_user: User = Depends(deps.get_current_admin_user),
):
    """Hermes 完整监控面板

    返回：运行中任务、历史记录、健康状态、统计信息
    """
    from app.services.hermes_task_tracker import get_tracker
    return get_tracker().snapshot()


@router.get("/logs", response_model=List[AccessLogRead])
def get_access_logs(
    limit: int = 100,
    offset: int = 0,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user)
):
    logs = session.exec(select(AccessLog).order_by(AccessLog.timestamp.desc()).offset(offset).limit(limit)).all()
    
    results = []
    for log in logs:
        results.append(AccessLogRead(
            id=log.id,
            timestamp=log.timestamp,
            ip_address=log.ip_address,
            method=log.method,
            path=log.path,
            status_code=log.status_code,
            process_time=log.process_time,
            username=log.username or "Anonymous",
            is_registered=log.is_registered
        ))
    return results



# ─── Token 计费价格管理 ───

@router.get("/token/pricing")
def get_token_pricing(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """获取当前 Token 计费价格和 Hermes 估算系数"""
    from app.services.token_usage_service import get_input_price_per_million, get_output_price_per_million, get_hermes_token_coefficient, build_exchange_rate_hint
    input_price = get_input_price_per_million(session)
    output_price = get_output_price_per_million(session)
    coeff = get_hermes_token_coefficient(session)
    return {
        "input_price_per_million": input_price,
        "output_price_per_million": output_price,
        "hermes_token_coefficient": coeff,
        "exchange_rate_hint": build_exchange_rate_hint(input_price, output_price),
    }


@router.put("/token/pricing")
def update_token_pricing(
    input_price_per_million: float = Query(..., gt=0, description="输入Token单价（元/百万）"),
    output_price_per_million: float = Query(..., gt=0, description="输出Token单价（元/百万）"),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    """更新 Token 计费价格（仅管理员）"""
    from app.services.token_usage_service import set_token_prices
    result = set_token_prices(session, input_price_per_million, output_price_per_million)
    return {"message": "Token 计费价格已更新", "pricing": result}

# ─── Hermes Token 估算系数管理 ───

@router.get("/token/hermes-coefficient")
def get_hermes_coefficient(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    from app.services.token_usage_service import get_hermes_token_coefficient
    coeff = get_hermes_token_coefficient(session)
    return {"coefficient": coeff, "note": "Hermes token 估算 = 基础估算 x 系数（默认1.2）"}


@router.put("/token/hermes-coefficient")
def set_hermes_coefficient(
    coefficient: float = Query(..., ge=1.0, le=3.0),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    from app.services.token_usage_service import _set_float_config, HERMES_TOKEN_COEFFICIENT_KEY
    coeff = round(float(coefficient), 2)
    if coeff < 1.0 or coeff > 3.0:
        raise HTTPException(400, detail="系数范围 1.0 ~ 3.0")
    _set_float_config(session, HERMES_TOKEN_COEFFICIENT_KEY, coeff, "Hermes Token 估算系数")
    return {"message": f"Hermes Token 估算系数已更新为 {coeff}", "coefficient": coeff}

