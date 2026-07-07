from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlmodel import Session, select

from app.core.request_context import get_request_user_id
from app.database import engine
from app.models.system import SystemConfig
from app.models.token_usage import (
    DEFAULT_TOKEN_BALANCE,
    INPUT_PRICE_PER_MILLION,
    MIN_RECHARGE_AMOUNT,
    OUTPUT_PRICE_PER_MILLION,
    PRESET_RECHARGE_AMOUNTS,
    TokenTransaction,
    TokenTransactionType,
)
from app.models.user import User, UserRole

ADMIN_VIRTUAL_BALANCE = 10**18
SYSTEM_ADMIN_USER_ID = 1
USER_TOKEN_BALANCE_PREFIX = "user_token_balance_"
TOKEN_INPUT_PRICE_KEY = "token_input_price_per_million"
TOKEN_OUTPUT_PRICE_KEY = "token_output_price_per_million"
TOKEN_MIN_RECHARGE_KEY = "token_min_recharge_amount"
HERMES_TOKEN_COEFFICIENT_KEY = "hermes_token_estimation_coefficient"
HERMES_TOKEN_DEFAULT_COEFFICIENT = 1.2


def is_admin(user: User) -> bool:
    return user.role == UserRole.ADMIN


def _balance_config_key(user_id: int) -> str:
    return f"{USER_TOKEN_BALANCE_PREFIX}{user_id}"


def _get_float_config(session: Session, key: str, default: float, description: str) -> float:
    config = session.get(SystemConfig, key)
    if not config or config.value in (None, ""):
        return default

    try:
        return float(config.value)
    except (TypeError, ValueError):
        if config.description != description:
            config.description = description
            session.add(config)
            session.commit()
        return default


def _set_float_config(session: Session, key: str, value: float, description: str) -> float:
    normalized = round(float(value), 4)
    config = session.get(SystemConfig, key)
    if config:
        config.value = str(normalized)
        config.description = description
    else:
        config = SystemConfig(key=key, value=str(normalized), description=description)
    session.add(config)
    session.commit()
    return normalized


def get_input_price_per_million(session: Session) -> float:
    return _get_float_config(session, TOKEN_INPUT_PRICE_KEY, INPUT_PRICE_PER_MILLION, "AI Token 输入计费单价（元/百万）")


def get_output_price_per_million(session: Session) -> float:
    return _get_float_config(session, TOKEN_OUTPUT_PRICE_KEY, OUTPUT_PRICE_PER_MILLION, "AI Token 输出计费单价（元/百万）")


def get_min_recharge_amount(session: Session) -> float:
    return _get_float_config(session, TOKEN_MIN_RECHARGE_KEY, MIN_RECHARGE_AMOUNT, "AI Token 最低充值金额（元）")


def get_hermes_token_coefficient(session: Session) -> float:
    return _get_float_config(session, HERMES_TOKEN_COEFFICIENT_KEY, HERMES_TOKEN_DEFAULT_COEFFICIENT, "Hermes Token 估算系数")


def set_token_prices(session: Session, input_price: float, output_price: float) -> dict:
    if input_price <= 0 or output_price <= 0:
        raise HTTPException(status_code=400, detail="计费单价必须大于 0")

    stored_input = _set_float_config(session, TOKEN_INPUT_PRICE_KEY, input_price, "AI Token 输入计费单价（元/百万）")
    stored_output = _set_float_config(session, TOKEN_OUTPUT_PRICE_KEY, output_price, "AI Token 输出计费单价（元/百万）")
    return {
        "input_price_per_million": stored_input,
        "output_price_per_million": stored_output,
        "exchange_rate_hint": build_exchange_rate_hint(stored_input, stored_output),
    }


def get_stored_balance(user: User, session: Session) -> int:
    if is_admin(user):
        return ADMIN_VIRTUAL_BALANCE

    config = session.get(SystemConfig, _balance_config_key(user.id))
    if not config or not config.value:
        return DEFAULT_TOKEN_BALANCE

    try:
        return max(int(config.value), 0)
    except (TypeError, ValueError):
        return DEFAULT_TOKEN_BALANCE


def set_stored_balance(user: User, session: Session, balance: int) -> int:
    if is_admin(user):
        return ADMIN_VIRTUAL_BALANCE

    normalized_balance = max(int(balance), 0)
    config_key = _balance_config_key(user.id)
    config = session.get(SystemConfig, config_key)
    if config:
        config.value = str(normalized_balance)
        config.description = "用户 AI Token 余额"
    else:
        config = SystemConfig(
            key=config_key,
            value=str(normalized_balance),
            description="用户 AI Token 余额",
        )
    session.add(config)
    return normalized_balance


def ensure_user_token_balance(user: User, session: Session) -> Optional[int]:
    if is_admin(user):
        return None

    config_key = _balance_config_key(user.id)
    config = session.get(SystemConfig, config_key)
    if config is None:
        set_stored_balance(user, session, DEFAULT_TOKEN_BALANCE)
        session.commit()
        return DEFAULT_TOKEN_BALANCE
    return get_stored_balance(user, session)


def get_effective_balance(user: User, session: Session) -> Optional[int]:
    if is_admin(user):
        return None
    return get_stored_balance(user, session)


def tokens_from_recharge_amount(amount: float, session: Session) -> int:
    weighted_cost_per_million = get_input_price_per_million(session) + get_output_price_per_million(session)
    return int(amount / weighted_cost_per_million * 1_000_000)


def calculate_usage_cost(input_tokens: int, output_tokens: int, session: Session) -> float:
    input_cost = input_tokens / 1_000_000 * get_input_price_per_million(session)
    output_cost = output_tokens / 1_000_000 * get_output_price_per_million(session)
    return round(input_cost + output_cost, 4)


def build_exchange_rate_hint(input_price: float, output_price: float) -> str:
    return f"输入 {input_price:.2f} 元/百万，输出 {output_price:.2f} 元/百万"


def extract_usage_tokens(response: Any) -> Tuple[int, int]:
    usage = getattr(response, "usage", None)
    if usage is not None:
        input_tokens = getattr(usage, "prompt_tokens", 0) or 0
        output_tokens = getattr(usage, "completion_tokens", 0) or 0
        return max(int(input_tokens), 0), max(int(output_tokens), 0)

    if isinstance(response, dict):
        usage_dict = response.get("usage") or {}
        input_tokens = usage_dict.get("prompt_tokens", 0) or 0
        output_tokens = usage_dict.get("completion_tokens", 0) or 0
        return max(int(input_tokens), 0), max(int(output_tokens), 0)

    return 0, 0


def estimate_tokens(text: str) -> int:
    """Estimate token count from text.

    Uses a character-based heuristic suitable for mixed Chinese/English text.
    - CJK characters: ~0.65 tokens per character
    - Other visible characters: ~0.25 tokens per character
    Whitespace is excluded.  This is intentionally a slight underestimate.
    """
    if not text:
        return 0

    cjk_chars = 0
    other_chars = 0
    for ch in text:
        if "一" <= ch <= "鿿" or "㐀" <= ch <= "䶿":
            cjk_chars += 1
        elif not ch.isspace():
            other_chars += 1

    estimated = int(cjk_chars * 0.65 + other_chars * 0.25)
    return max(estimated, 1)


def record_estimated_token_usage(
    session: Optional[Session],
    user: Optional[User],
    prompt_text: str,
    response_text: str,
    description: str = "AI 调用 (Hermes)",
) -> None:
    """Record token usage estimated from prompt and response text lengths.

    Use this when actual token counts are not available (e.g., Hermes subprocess).
    """
    try:
        base_input = estimate_tokens(prompt_text)
        base_output = estimate_tokens(response_text)
        if session is not None:
            coeff = get_hermes_token_coefficient(session)
        else:
            with Session(engine) as cfg_s:
                coeff = get_hermes_token_coefficient(cfg_s)
        input_tokens = int(base_input * coeff)
        output_tokens = int(base_output * coeff)

        if input_tokens <= 0 and output_tokens <= 0:
            return

        if session is not None:
            resolved_user = _resolve_usage_user(session, user)
            if resolved_user is None:
                return
            record_token_usage(
                session=session,
                user=resolved_user,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                description=description,
            )
            return

        with Session(engine) as temp_session:
            resolved_user = _resolve_usage_user(temp_session, user)
            if resolved_user is None:
                return
            record_token_usage(
                session=temp_session,
                user=resolved_user,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                description=description,
            )
    except HTTPException as exc:
        print(f"Token usage record skipped (estimated): {exc.detail}")
    except Exception as exc:
        print(f"Token usage record failed (estimated): {exc}")


def try_record_token_usage(
    session: Optional[Session],
    user: Optional[User],
    response: Any,
    description: str = "AI 调用",
) -> None:
    try:
        input_tokens, output_tokens = extract_usage_tokens(response)
        if input_tokens <= 0 and output_tokens <= 0:
            return

        # If caller didn't pass a session/user, still record usage:
        # 1) try current request user, 2) fallback to administrator(id=1) for system usage.
        if session is not None:
            resolved_user = _resolve_usage_user(session, user)
            if resolved_user is None:
                return
            record_token_usage(
                session=session,
                user=resolved_user,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                description=description,
            )
            return

        with Session(engine) as temp_session:
            resolved_user = _resolve_usage_user(temp_session, user)
            if resolved_user is None:
                return
            record_token_usage(
                session=temp_session,
                user=resolved_user,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                description=description,
            )
    except HTTPException as exc:
        print(f"Token usage record skipped: {exc.detail}")
    except Exception as exc:
        print(f"Token usage record failed: {exc}")


def _resolve_usage_user(session: Session, user: Optional[User]) -> Optional[User]:
    if user is not None:
        return user

    request_user_id = get_request_user_id()
    if request_user_id:
        request_user = session.get(User, request_user_id)
        if request_user is not None:
            return request_user

    admin_user = session.get(User, SYSTEM_ADMIN_USER_ID)
    if admin_user is not None:
        return admin_user

    # Last fallback for environments where id=1 wasn't seeded.
    return session.exec(select(User).where(User.role == UserRole.ADMIN).order_by(User.id.asc())).first()


def record_token_usage(session, user, input_tokens, output_tokens, description="AI 调用"):
    total_tokens = max(input_tokens, 0) + max(output_tokens, 0)
    if total_tokens <= 0: return None

    # 1. 先记录交易（确保不丢失）
    transaction = TokenTransaction(
        user_id=user.id, transaction_type=TokenTransactionType.USAGE,
        input_tokens=max(input_tokens, 0), output_tokens=max(output_tokens, 0),
        total_tokens=total_tokens,
        amount=calculate_usage_cost(input_tokens, output_tokens, session),
        description=description,
    )
    session.add(transaction); session.commit(); session.refresh(transaction)

    # 2. 再扣余额（交易已保存，扣费失败不影响记录）
    try:
        ensure_user_token_balance(user, session)
        if not is_admin(user):
            current_balance = get_stored_balance(user, session)
            if current_balance >= total_tokens:
                updated_balance = current_balance - total_tokens
                set_stored_balance(user, session, updated_balance)
    except Exception: pass
    return transaction


def create_recharge(session: Session, user: User, amount: float) -> TokenTransaction:
    if is_admin(user):
        raise HTTPException(status_code=400, detail="管理员账号无需充值")

    normalized_amount = round(float(amount), 2)
    min_amount = get_min_recharge_amount(session)
    if normalized_amount < min_amount:
        raise HTTPException(status_code=400, detail=f"最少充值 {min_amount:.0f} 元")

    ensure_user_token_balance(user, session)
    added_tokens = tokens_from_recharge_amount(normalized_amount, session)
    updated_balance = get_stored_balance(user, session) + added_tokens
    set_stored_balance(user, session, updated_balance)

    transaction = TokenTransaction(
        user_id=user.id,
        transaction_type=TokenTransactionType.RECHARGE,
        total_tokens=added_tokens,
        amount=normalized_amount,
        description=f"模拟充值 {normalized_amount:.2f} 元，补充 {added_tokens} Token",
    )
    session.add(transaction)
    session.commit()
    session.refresh(transaction)
    return transaction


def admin_adjust_user_tokens(session: Session, admin_user: User, target_user_id: int, million_tokens: float, description: Optional[str] = None) -> TokenTransaction:
    if not is_admin(admin_user):
        raise HTTPException(status_code=403, detail="只有管理员可以调整用户 Token")

    target_user = session.get(User, target_user_id)
    if not target_user:
        raise HTTPException(status_code=404, detail="目标用户不存在")
    if is_admin(target_user):
        raise HTTPException(status_code=400, detail="管理员账号无需调整 Token")

    added_tokens = int(round(float(million_tokens) * 1_000_000))
    if added_tokens <= 0:
        raise HTTPException(status_code=400, detail="增加的 Token 数量必须大于 0")

    ensure_user_token_balance(target_user, session)
    updated_balance = get_stored_balance(target_user, session) + added_tokens
    set_stored_balance(target_user, session, updated_balance)

    transaction = TokenTransaction(
        user_id=target_user.id,
        transaction_type=TokenTransactionType.ADJUSTMENT,
        total_tokens=added_tokens,
        amount=0,
        description=description or f"管理员手动增加 {million_tokens:.2f} 百万 Token",
    )
    session.add(transaction)
    session.commit()
    session.refresh(transaction)
    return transaction


def _build_trends(usage_transactions: List[TokenTransaction]) -> Tuple[List[Dict], List[Dict]]:
    usage_by_day = defaultdict(lambda: {"input_tokens": 0, "output_tokens": 0, "cost": 0.0})
    for tx in usage_transactions:
        day_key = tx.created_at.strftime("%m-%d")
        usage_by_day[day_key]["input_tokens"] += tx.input_tokens
        usage_by_day[day_key]["output_tokens"] += tx.output_tokens
        usage_by_day[day_key]["cost"] += tx.amount

    if not usage_by_day:
        today_key = datetime.utcnow().strftime("%m-%d")
        usage_by_day[today_key] = {"input_tokens": 0, "output_tokens": 0, "cost": 0.0}

    sorted_usage_days = sorted(usage_by_day.items(), key=lambda item: item[0])
    usage_trend = [
        {
            "date": date_key,
            "input_tokens": values["input_tokens"],
            "output_tokens": values["output_tokens"],
            "total_tokens": values["input_tokens"] + values["output_tokens"],
        }
        for date_key, values in sorted_usage_days
    ]
    cost_trend = [
        {
            "date": date_key,
            "cost": round(values["cost"], 2),
        }
        for date_key, values in sorted_usage_days
    ]
    return usage_trend, cost_trend


def build_token_usage_summary(session: Session, user: User) -> dict:
    ensure_user_token_balance(user, session)
    transactions = session.exec(
        select(TokenTransaction)
        .where(TokenTransaction.user_id == user.id)
        .order_by(TokenTransaction.created_at.desc())
    ).all()

    usage_transactions = [t for t in transactions if t.transaction_type == TokenTransactionType.USAGE]
    recharge_transactions = [t for t in transactions if t.transaction_type == TokenTransactionType.RECHARGE]

    total_input = sum(t.input_tokens for t in usage_transactions)
    total_output = sum(t.output_tokens for t in usage_transactions)
    total_used = sum(t.total_tokens for t in usage_transactions)
    total_recharged = sum(t.total_tokens for t in recharge_transactions)
    total_spent_amount = round(sum(t.amount for t in usage_transactions), 2)
    total_recharge_amount = round(sum(t.amount for t in recharge_transactions), 2)

    usage_trend, cost_trend = _build_trends(usage_transactions)

    token_mix = [
        {"name": "输入 Token", "value": total_input},
        {"name": "输出 Token", "value": total_output},
    ]

    current_balance = get_effective_balance(user, session)
    if current_balance is None:
        quota_progress = 0.0
    else:
        quota_progress = min(total_used / DEFAULT_TOKEN_BALANCE * 100, 100) if DEFAULT_TOKEN_BALANCE else 0.0

    days_with_usage = max(len([item for item in usage_trend if item["total_tokens"] > 0]), 1)
    avg_daily_usage = total_used / days_with_usage if total_used > 0 else 0
    estimated_days_remaining = None if current_balance is None else (int(current_balance / avg_daily_usage) if avg_daily_usage > 0 else None)

    overview_cards = [
        {
            "title": "当前剩余 Token",
            "value": "无限" if current_balance is None else current_balance,
            "suffix": "Token",
            "highlight": "#1677ff",
        },
        {
            "title": "累计消耗 Token",
            "value": total_used,
            "suffix": "Token",
            "highlight": "#fa8c16",
        },
        {
            "title": "累计充值金额",
            "value": total_recharge_amount,
            "suffix": "元",
            "highlight": "#52c41a",
        },
        {
            "title": "当前预估成本",
            "value": total_spent_amount,
            "suffix": "元",
            "highlight": "#722ed1",
        },
    ]

    recent_transactions = [
        {
            "id": tx.id,
            "type": tx.transaction_type,
            "input_tokens": tx.input_tokens,
            "output_tokens": tx.output_tokens,
            "total_tokens": tx.total_tokens,
            "amount": round(tx.amount, 2),
            "description": tx.description,
            "created_at": tx.created_at.isoformat(),
        }
        for tx in transactions[:10]
    ]

    input_price = get_input_price_per_million(session)
    output_price = get_output_price_per_million(session)
    min_recharge_amount = get_min_recharge_amount(session)

    return {
        "user_id": user.id,
        "full_name": user.full_name,
        "role": user.role,
        "is_admin": is_admin(user),
        "input_price_per_million": input_price,
        "output_price_per_million": output_price,
        "default_balance": DEFAULT_TOKEN_BALANCE,
        "current_balance": current_balance,
        "total_input_tokens": total_input,
        "total_output_tokens": total_output,
        "total_used_tokens": total_used,
        "total_recharged_tokens": total_recharged,
        "total_spent_amount": total_spent_amount,
        "total_recharge_amount": total_recharge_amount,
        "available_recharge_options": PRESET_RECHARGE_AMOUNTS,
        "recent_transactions": recent_transactions,
        "usage_trend": usage_trend,
        "cost_trend": cost_trend,
        "token_mix": token_mix,
        "overview_cards": overview_cards,
        "monthly_quota_progress": round(quota_progress, 2),
        "estimated_days_remaining": estimated_days_remaining,
        "recharge_rules": {
            "min_amount": min_recharge_amount,
            "preset_amounts": PRESET_RECHARGE_AMOUNTS,
            "exchange_rate_hint": build_exchange_rate_hint(input_price, output_price),
        },
    }


def build_admin_token_dashboard(session: Session, admin_user: User) -> dict:
    if not is_admin(admin_user):
        raise HTTPException(status_code=403, detail="只有管理员可以查看系统流量统计")

    users = session.exec(select(User).order_by(User.id)).all()
    non_admin_users = [user for user in users if not is_admin(user)]
    transactions = session.exec(select(TokenTransaction).order_by(TokenTransaction.created_at.desc())).all()

    usage_transactions = [t for t in transactions if t.transaction_type == TokenTransactionType.USAGE]
    recharge_transactions = [t for t in transactions if t.transaction_type == TokenTransactionType.RECHARGE]
    adjustment_transactions = [t for t in transactions if t.transaction_type == TokenTransactionType.ADJUSTMENT]

    total_input = sum(t.input_tokens for t in usage_transactions)
    total_output = sum(t.output_tokens for t in usage_transactions)
    total_used = sum(t.total_tokens for t in usage_transactions)
    total_spent_amount = round(sum(t.amount for t in usage_transactions), 2)
    total_recharge_tokens = sum(t.total_tokens for t in recharge_transactions)
    total_recharge_amount = round(sum(t.amount for t in recharge_transactions), 2)
    total_adjusted_tokens = sum(t.total_tokens for t in adjustment_transactions)

    usage_trend, cost_trend = _build_trends(usage_transactions)

    token_mix = [
        {"name": "输入 Token", "value": total_input},
        {"name": "输出 Token", "value": total_output},
    ]

    user_transaction_map: dict[int, list[TokenTransaction]] = defaultdict(list)
    for tx in transactions:
        user_transaction_map[tx.user_id].append(tx)

    user_summaries = []
    for user in non_admin_users:
        ensure_user_token_balance(user, session)
        user_transactions = user_transaction_map.get(user.id, [])
        user_usage = [t for t in user_transactions if t.transaction_type == TokenTransactionType.USAGE]
        user_recharge = [t for t in user_transactions if t.transaction_type == TokenTransactionType.RECHARGE]
        user_adjustment = [t for t in user_transactions if t.transaction_type == TokenTransactionType.ADJUSTMENT]

        user_total_input = sum(t.input_tokens for t in user_usage)
        user_total_output = sum(t.output_tokens for t in user_usage)
        user_total_used = sum(t.total_tokens for t in user_usage)
        user_total_spent = round(sum(t.amount for t in user_usage), 2)
        user_total_recharge_amount = round(sum(t.amount for t in user_recharge), 2)
        user_total_recharge_tokens = sum(t.total_tokens for t in user_recharge)
        user_total_adjusted_tokens = sum(t.total_tokens for t in user_adjustment)
        current_balance = get_stored_balance(user, session)

        user_summaries.append(
            {
                "user_id": user.id,
                "username": user.username,
                "full_name": user.full_name,
                "role": user.role,
                "is_active": user.is_active,
                "current_balance": current_balance,
                "total_input_tokens": user_total_input,
                "total_output_tokens": user_total_output,
                "total_used_tokens": user_total_used,
                "total_spent_amount": user_total_spent,
                "total_recharge_amount": user_total_recharge_amount,
                "total_recharged_tokens": user_total_recharge_tokens,
                "total_adjusted_tokens": user_total_adjusted_tokens,
                "last_transaction_at": user_transactions[0].created_at.isoformat() if user_transactions else None,
            }
        )

    recharge_records = []
    for tx in recharge_transactions[:50]:
        user = next((item for item in users if item.id == tx.user_id), None)
        recharge_records.append(
            {
                "id": tx.id,
                "user_id": tx.user_id,
                "full_name": user.full_name if user else f"用户{tx.user_id}",
                "role": user.role if user else "未知",
                "amount": round(tx.amount, 2),
                "total_tokens": tx.total_tokens,
                "description": tx.description,
                "created_at": tx.created_at.isoformat(),
            }
        )

    recent_transactions = []
    for tx in transactions[:50]:
        user = next((item for item in users if item.id == tx.user_id), None)
        recent_transactions.append(
            {
                "id": tx.id,
                "user_id": tx.user_id,
                "full_name": user.full_name if user else f"用户{tx.user_id}",
                "role": user.role if user else "未知",
                "type": tx.transaction_type,
                "input_tokens": tx.input_tokens,
                "output_tokens": tx.output_tokens,
                "total_tokens": tx.total_tokens,
                "amount": round(tx.amount, 2),
                "description": tx.description,
                "created_at": tx.created_at.isoformat(),
            }
        )

    input_price = get_input_price_per_million(session)
    output_price = get_output_price_per_million(session)
    min_recharge_amount = get_min_recharge_amount(session)

    overview_cards = [
        {
            "title": "系统累计消耗",
            "value": total_used,
            "suffix": "Token",
            "highlight": "#1677ff",
        },
        {
            "title": "系统累计成本",
            "value": total_spent_amount,
            "suffix": "元",
            "highlight": "#722ed1",
        },
        {
            "title": "用户累计充值",
            "value": total_recharge_amount,
            "suffix": "元",
            "highlight": "#52c41a",
        },
        {
            "title": "手动补充总量",
            "value": total_adjusted_tokens,
            "suffix": "Token",
            "highlight": "#fa8c16",
        },
    ]

    return {
        "full_name": admin_user.full_name,
        "role": admin_user.role,
        "is_admin": True,
        "input_price_per_million": input_price,
        "output_price_per_million": output_price,
        "system_total_input_tokens": total_input,
        "system_total_output_tokens": total_output,
        "system_total_used_tokens": total_used,
        "system_total_spent_amount": total_spent_amount,
        "system_total_recharge_amount": total_recharge_amount,
        "system_total_recharged_tokens": total_recharge_tokens,
        "system_total_adjusted_tokens": total_adjusted_tokens,
        "managed_user_count": len(non_admin_users),
        "active_user_count": len([user for user in non_admin_users if user.is_active]),
        "overview_cards": overview_cards,
        "usage_trend": usage_trend,
        "cost_trend": cost_trend,
        "token_mix": token_mix,
        "user_summaries": user_summaries,
        "recharge_records": recharge_records,
        "recent_transactions": recent_transactions,
        "available_recharge_options": PRESET_RECHARGE_AMOUNTS,
        "recharge_rules": {
            "min_amount": min_recharge_amount,
            "preset_amounts": PRESET_RECHARGE_AMOUNTS,
            "exchange_rate_hint": build_exchange_rate_hint(input_price, output_price),
        },
        "pricing": {
            "input_price_per_million": input_price,
            "output_price_per_million": output_price,
            "exchange_rate_hint": build_exchange_rate_hint(input_price, output_price),
        },
        "recommended_actions": [
            "支持按用户查看 Token 累计消耗、余额、充值和手动补充情况",
            "支持管理员在线调整输入/输出单价，计费规则即时生效",
            "支持管理员按百万 Token 为指定用户补充额度，便于应急保障",
            "保留系统全局趋势、充值记录和最近流水，便于对账与运维审计",
        ],
    }
