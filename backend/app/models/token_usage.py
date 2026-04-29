from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional

from sqlmodel import Field, SQLModel


DEFAULT_TOKEN_BALANCE = 1_000_000
INPUT_PRICE_PER_MILLION = 5.0
OUTPUT_PRICE_PER_MILLION = 15.0
MIN_RECHARGE_AMOUNT = 10.0
PRESET_RECHARGE_AMOUNTS = [10.0, 20.0, 100.0]


class TokenTransactionType(str, Enum):
    USAGE = "usage"
    RECHARGE = "recharge"
    ADJUSTMENT = "adjustment"


class TokenTransaction(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True)
    transaction_type: TokenTransactionType = Field(index=True)
    input_tokens: int = Field(default=0)
    output_tokens: int = Field(default=0)
    total_tokens: int = Field(default=0)
    amount: float = Field(default=0.0)
    description: str = Field(default="")
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class TokenRechargeRequest(SQLModel):
    amount: float


class AdminTokenAdjustRequest(SQLModel):
    user_id: int
    million_tokens: float
    description: Optional[str] = None


class AdminTokenPriceUpdateRequest(SQLModel):
    input_price_per_million: float
    output_price_per_million: float


class TokenUsageSummary(SQLModel):
    user_id: int
    full_name: str
    role: str
    is_admin: bool
    input_price_per_million: float = INPUT_PRICE_PER_MILLION
    output_price_per_million: float = OUTPUT_PRICE_PER_MILLION
    default_balance: int = DEFAULT_TOKEN_BALANCE
    current_balance: Optional[int] = None
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_used_tokens: int = 0
    total_recharged_tokens: int = 0
    total_spent_amount: float = 0.0
    total_recharge_amount: float = 0.0
    available_recharge_options: List[float] = PRESET_RECHARGE_AMOUNTS
    recent_transactions: List[Dict] = []
    usage_trend: List[Dict] = []
    cost_trend: List[Dict] = []
    token_mix: List[Dict] = []
    overview_cards: List[Dict] = []
    monthly_quota_progress: float = 0.0
    estimated_days_remaining: Optional[int] = None
    recharge_rules: dict = {
        "min_amount": MIN_RECHARGE_AMOUNT,
        "preset_amounts": PRESET_RECHARGE_AMOUNTS,
        "exchange_rate_hint": f"输入 {INPUT_PRICE_PER_MILLION:.2f} 元/百万，输出 {OUTPUT_PRICE_PER_MILLION:.2f} 元/百万",
    }
