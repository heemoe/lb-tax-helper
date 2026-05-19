from decimal import Decimal

from lb_tax_helper.fifo import build_fifo_ledger
from lb_tax_helper.models import Trade


def trade(month, date, side, symbol, quantity, net_amount, currency="USD", order_id=None):
    return Trade(
        month=month,
        trade_date=date,
        settlement_date=date,
        order_id=order_id or f"{side}-{date}-{symbol}",
        side=side,
        symbol=symbol,
        name=symbol,
        quantity=Decimal(str(quantity)),
        average_price=Decimal("0"),
        gross_amount=abs(Decimal(str(net_amount))),
        net_amount=Decimal(str(net_amount)),
        currency=currency,
        source_file="sample.pdf",
        page=1,
        raw_text="",
    )


def test_fifo_matches_partial_sales_across_months_and_keeps_remaining_lot():
    trades = [
        trade("2024-01", "2024-01-02", "BUY", "TSLA", 10, "-1005"),
        trade("2024-02", "2024-02-01", "SELL", "TSLA", 4, "478"),
        trade("2024-03", "2024-03-01", "SELL", "TSLA", 3, "360"),
    ]

    ledger = build_fifo_ledger(trades)

    assert [s.realized_pl for s in ledger.sales] == [Decimal("76.00"), Decimal("58.50")]
    assert ledger.open_lots[("USD", "TSLA")][0].remaining_quantity == Decimal("3")
    assert ledger.unmatched_sales == []


def test_fifo_marks_opening_position_sales_as_unmatched_without_guessing_cost():
    trades = [
        trade("2024-01", "2024-01-10", "SELL", "NIO", 5, "50"),
    ]

    ledger = build_fifo_ledger(trades)

    assert ledger.sales[0].realized_pl is None
    assert ledger.sales[0].unmatched_quantity == Decimal("5")
    assert ledger.sales[0].proceeds == Decimal("50")
    assert ledger.unmatched_sales[0].symbol == "NIO"
