from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.api import deps
from app.database import get_session
from app.models.token_usage import (
    AdminTokenAdjustRequest,
    AdminTokenPriceUpdateRequest,
    TokenRechargeRequest,
)
from app.models.user import User
from app.services.token_usage_service import (
    admin_adjust_user_tokens,
    build_admin_token_dashboard,
    build_token_usage_summary,
    create_recharge,
    set_token_prices,
)

router = APIRouter(tags=["token-usage"])


@router.get("/me")
def get_my_token_usage(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    return build_token_usage_summary(session, current_user)


@router.get("/admin/dashboard")
def get_admin_token_dashboard(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    return build_admin_token_dashboard(session, current_user)


@router.post("/recharge")
def recharge_my_tokens(
    payload: TokenRechargeRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    transaction = create_recharge(session, current_user, payload.amount)
    summary = build_token_usage_summary(session, current_user)
    return {
        "message": "模拟充值成功",
        "transaction": {
            "id": transaction.id,
            "amount": round(transaction.amount, 2),
            "total_tokens": transaction.total_tokens,
            "description": transaction.description,
            "created_at": transaction.created_at.isoformat(),
        },
        "summary": summary,
    }


@router.post("/admin/adjust")
def adjust_user_tokens(
    payload: AdminTokenAdjustRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    transaction = admin_adjust_user_tokens(
        session=session,
        admin_user=current_user,
        target_user_id=payload.user_id,
        million_tokens=payload.million_tokens,
        description=payload.description,
    )
    return {
        "message": "用户 Token 已增加",
        "transaction": {
            "id": transaction.id,
            "user_id": transaction.user_id,
            "total_tokens": transaction.total_tokens,
            "description": transaction.description,
            "created_at": transaction.created_at.isoformat(),
        },
        "dashboard": build_admin_token_dashboard(session, current_user),
    }


@router.put("/admin/pricing")
def update_token_pricing(
    payload: AdminTokenPriceUpdateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user),
):
    pricing = set_token_prices(
        session,
        input_price=payload.input_price_per_million,
        output_price=payload.output_price_per_million,
    )
    return {
        "message": "Token 计费价格已更新",
        "pricing": pricing,
        "dashboard": build_admin_token_dashboard(session, current_user),
    }
