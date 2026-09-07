from __future__ import annotations
from enum import Enum
from datetime import datetime
from decimal import Decimal
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from app.schemas.market import MarketType
from app.schemas.market_data import Timeframe


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


class ExecutionMode(str, Enum):
    NEXT_BAR_OPEN = "NEXT_BAR_OPEN"  # Signals on Bar t close -> filled on Bar t+1 open (no look-ahead)
    CURRENT_BAR_CLOSE = "CURRENT_BAR_CLOSE"  # Filled on Bar t close with slippage


class OrderRequest(BaseModel):
    symbol: str
    side: OrderSide
    order_type: OrderType = OrderType.MARKET
    quantity: Decimal = Field(gt=0, description="Order quantity in units of base asset")
    limit_price: Optional[Decimal] = Field(None, gt=0, description="Required for limit orders")


class Order(BaseModel):
    order_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: Decimal
    limit_price: Optional[Decimal] = None
    status: OrderStatus = OrderStatus.PENDING
    created_at: datetime
    filled_at: Optional[datetime] = None
    fill_price: Optional[Decimal] = None
    fee: Decimal = Decimal("0")
    slippage: Decimal = Decimal("0")
    rejection_reason: Optional[str] = None


class Trade(BaseModel):
    trade_id: str
    order_id: str
    symbol: str
    side: OrderSide
    quantity: Decimal
    price: Decimal
    fee: Decimal
    slippage: Decimal
    timestamp: datetime
    realized_pnl: Decimal = Decimal("0")


class PositionSnapshot(BaseModel):
    symbol: str
    quantity: Decimal
    avg_cost: Decimal
    current_price: Decimal
    market_value: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal


class EquityPoint(BaseModel):
    timestamp: datetime
    cash: Decimal
    holdings_value: Decimal
    total_equity: Decimal
    drawdown_pct: Decimal = Decimal("0")
    peak_equity: Decimal = Decimal("0")


class PerformanceMetrics(BaseModel):
    initial_capital: Decimal
    ending_capital: Decimal
    net_profit: Decimal
    total_return_pct: Decimal
    cagr_pct: Optional[Decimal] = None
    max_drawdown_pct: Decimal
    sharpe_ratio: Optional[Decimal] = None
    sortino_ratio: Optional[Decimal] = None
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate_pct: Decimal
    profit_factor: Optional[Decimal] = None
    total_fees_paid: Decimal


class BacktestConfig(BaseModel):
    initial_capital: Decimal = Field(default=Decimal("100000.00"), gt=0)
    fee_bps: Decimal = Field(default=Decimal("10.0"), ge=0, description="Transaction fee in basis points (10 bps = 0.1%)")
    slippage_bps: Decimal = Field(default=Decimal("5.0"), ge=0, description="Execution slippage in basis points")
    execution_mode: ExecutionMode = ExecutionMode.NEXT_BAR_OPEN


class BacktestRunRequest(BaseModel):
    symbol: str = "BTC/USDT"
    market_type: MarketType = MarketType.CRYPTO
    timeframe: Timeframe = Timeframe.D1
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    limit: int = Field(default=100, ge=10, le=1000)
    strategy_name: str = "sma_crossover"
    strategy_params: Dict[str, Any] = Field(default_factory=dict)
    config: BacktestConfig = Field(default_factory=BacktestConfig)


class BacktestRunResponse(BaseModel):
    symbol: str
    market_type: MarketType
    timeframe: str
    strategy_name: str
    bars_processed: int
    config: BacktestConfig
    metrics: PerformanceMetrics
    final_positions: List[PositionSnapshot]
    equity_curve: List[EquityPoint]
    trades: List[Trade]
