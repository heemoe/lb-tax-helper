from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from .models import FifoLedger, Lot, LotMatch, RealizedSale, Trade

CENT = Decimal("0.01")


def build_fifo_ledger(trades: list[Trade]) -> FifoLedger:
    open_lots: dict[tuple[str, str], list[Lot]] = defaultdict(list)
    sales: list[RealizedSale] = []
    unmatched_sales: list[RealizedSale] = []

    for trade in sorted(trades, key=lambda item: (item.trade_date, item.order_id)):
        key = (trade.currency, trade.symbol)
        if trade.side == "BUY":
            open_lots[key].append(
                Lot(
                    trade=trade,
                    remaining_quantity=trade.quantity,
                    remaining_cost=abs(trade.net_amount),
                )
            )
            continue

        sale = _match_sale(trade, open_lots[key])
        sales.append(sale)
        if sale.unmatched_quantity > 0:
            unmatched_sales.append(sale)

    return FifoLedger(sales=sales, open_lots=dict(open_lots), unmatched_sales=unmatched_sales)


def _match_sale(trade: Trade, lots: list[Lot]) -> RealizedSale:
    remaining = trade.quantity
    matches: list[LotMatch] = []
    cost_basis = Decimal("0")

    for lot in lots:
        if remaining <= 0:
            break
        if lot.remaining_quantity <= 0:
            continue
        matched_quantity = min(remaining, lot.remaining_quantity)
        allocated_cost = (lot.remaining_cost * matched_quantity / lot.remaining_quantity).quantize(CENT, ROUND_HALF_UP)
        lot.remaining_quantity -= matched_quantity
        lot.remaining_cost -= allocated_cost
        remaining -= matched_quantity
        cost_basis += allocated_cost
        matches.append(
            LotMatch(
                buy_order_id=lot.trade.order_id,
                buy_date=lot.trade.trade_date,
                quantity=matched_quantity,
                allocated_cost=allocated_cost,
            )
        )

    matched_quantity = trade.quantity - remaining
    proceeds = trade.net_amount.quantize(CENT, ROUND_HALF_UP)
    realized_pl = (proceeds - cost_basis).quantize(CENT, ROUND_HALF_UP) if remaining == 0 else None
    return RealizedSale(
        trade=trade,
        matched_quantity=matched_quantity,
        unmatched_quantity=remaining,
        proceeds=proceeds,
        cost_basis=cost_basis.quantize(CENT, ROUND_HALF_UP),
        realized_pl=realized_pl,
        matches=matches,
    )
