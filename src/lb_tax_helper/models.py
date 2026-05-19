from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class PdfReadResult:
    path: Path
    password_used: str | None
    text: str
    pages: int
    error: str | None = None


@dataclass(frozen=True)
class Trade:
    month: str
    trade_date: str
    settlement_date: str
    order_id: str
    side: str
    symbol: str
    name: str
    quantity: Decimal
    average_price: Decimal
    gross_amount: Decimal
    net_amount: Decimal
    currency: str
    source_file: str
    page: int
    raw_text: str


@dataclass(frozen=True)
class CashFlow:
    month: str
    date: str
    kind: str
    currency: str
    amount: Decimal
    memo: str
    source_file: str
    page: int


@dataclass
class Statement:
    source_file: str
    month: str
    trades: list[Trade] = field(default_factory=list)
    cash_flows: list[CashFlow] = field(default_factory=list)
    usd_hkd_rate: Decimal | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass
class Lot:
    trade: Trade
    remaining_quantity: Decimal
    remaining_cost: Decimal


@dataclass(frozen=True)
class LotMatch:
    buy_order_id: str
    buy_date: str
    quantity: Decimal
    allocated_cost: Decimal


@dataclass
class RealizedSale:
    trade: Trade
    matched_quantity: Decimal
    unmatched_quantity: Decimal
    proceeds: Decimal
    cost_basis: Decimal
    realized_pl: Decimal | None
    matches: list[LotMatch] = field(default_factory=list)

    @property
    def symbol(self) -> str:
        return self.trade.symbol


@dataclass
class FifoLedger:
    sales: list[RealizedSale]
    open_lots: dict[tuple[str, str], list[Lot]]
    unmatched_sales: list[RealizedSale]


@dataclass
class MonthSummary:
    month: str
    realized_hkd: Decimal
    dividend_hkd: Decimal
    dividend_cny: Decimal
    withholding_hkd: Decimal
    interest_hkd: Decimal
    reference_profit_hkd: Decimal
    reference_profit_cny: Decimal
    is_complete: bool
    warnings: list[str] = field(default_factory=list)
    sales: list[RealizedSale] = field(default_factory=list)
    cash_flows: list[CashFlow] = field(default_factory=list)


@dataclass
class YearSummary:
    year: str
    realized_hkd: Decimal
    realized_cny: Decimal
    realized_tax_cny: Decimal
    dividend_hkd: Decimal
    dividend_cny: Decimal
    dividend_tax_cny: Decimal
    withholding_hkd: Decimal
    interest_hkd: Decimal
    reference_profit_hkd: Decimal
    reference_profit_cny: Decimal
    is_complete: bool


@dataclass
class TaxReport:
    months: list[MonthSummary]
    years: list[YearSummary]
    statements: list[Statement]
    read_errors: list[PdfReadResult]
    hkd_cny_rate: Decimal
    generated_at: str
