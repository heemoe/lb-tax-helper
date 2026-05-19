from decimal import Decimal

from lb_tax_helper.parser import parse_statement_text, normalize_pdf_text


def test_normalize_pdf_text_fixes_cjk_compatibility_characters():
    assert "买入" in normalize_pdf_text("买⼊")
    assert "现金分红" in normalize_pdf_text("现⾦分红")


def test_parse_multiline_trade_records_stock_and_option_symbols():
    text = """
2025.08
综合账户月结单
交易明细
2025.08.20 2025.08.21 OS20250821186709 卖出 AAPU
Direxion Daily AAPL Bull 2X Shares
12.00 34.50 414.00 411.67
下单时间 成交时间 数量 平均价格
2025.08.20 2025.08.21 OS20250821147747 买入 TSLA251017C350000
TSLA 251017 350 Call
1.00 12.00 1,200.00 -1,203.40
其他资金出入明细
"""

    statement = parse_statement_text("statement-monthly-202508-H00000000.pdf", text)

    assert statement.month == "2025-08"
    assert [(t.side, t.symbol, t.quantity, t.net_amount) for t in statement.trades] == [
        ("SELL", "AAPU", Decimal("12.00"), Decimal("411.67")),
        ("BUY", "TSLA251017C350000", Decimal("1.00"), Decimal("-1203.40")),
    ]


def test_parse_cash_flows_dividends_withholding_interest_and_ignored_transfers():
    text = """
2024.07
其他资金出入明细
币种: 美元
2024.07.03 现金分红 TSLL(US25460G2865) Cash Dividend USD 0.08177
per Share (Ordinary Dividend) , Held:1150
94.04
2024.07.03 其他 Withholding TAX -9.40
2024.07.01 贷款利息 融资利息 -6.72
币种: 港元
2024.07.31 货币兑换入账 USD 换汇至 HKD @ 7.8389 43,229.73
2024.07.31 现金取款 -43,229.73
汇总 (港元) 0.00
责任说明
"""

    statement = parse_statement_text("statement-monthly-202407-H00000000.pdf", text)

    assert [(f.kind, f.currency, f.amount) for f in statement.cash_flows] == [
        ("DIVIDEND", "USD", Decimal("94.04")),
        ("WITHHOLDING_TAX", "USD", Decimal("-9.40")),
        ("INTEREST", "USD", Decimal("-6.72")),
        ("FX", "HKD", Decimal("43229.73")),
        ("WITHDRAWAL", "HKD", Decimal("-43229.73")),
    ]


def test_parse_withholding_fee_uses_actual_fee_not_per_share_rate():
    text = """
2024.10
其他资金出入明细
币种: 美元
2024.10.02 公司行动其他费用 TSLL.US Cash Dividend: 0.08028 USD per Share
Withholding Tax/Dividend Fee -9.45
"""

    statement = parse_statement_text("statement-monthly-202410-H00000000.pdf", text)

    assert [(f.kind, f.currency, f.amount) for f in statement.cash_flows] == [
        ("WITHHOLDING_TAX", "USD", Decimal("-9.45")),
    ]


def test_parse_canonicalizes_option_descriptions_and_tsll_aliases():
    text = """
2023.11
期权交易明细
市场: 美国市场; 币种: 美元
2023.10.31 2023.11.01 OS2023110102844 卖出 TSLA
231103 207.5 Call
5.00 2.00 1,000.00 995.78
股票交易明细
市场: 美国市场; 币种: 美元
2024.10.25 2024.10.28 OS2024102848238 卖出 特斯拉每日 2 倍做多
ETF - Direxion
588.00 13.545 7,964.46 7,959.44
2025.07.31 2025.08.01 OS20250801178733 卖出 TSLL
2 倍做多特斯拉 ETF - Direxion
645.00 10.95 7,062.75 7,057.47
"""

    statement = parse_statement_text("statement-monthly-202311-H00000000.pdf", text)

    assert [trade.symbol for trade in statement.trades] == [
        "TSLA231103C207500",
        "TSLL",
        "TSLL",
    ]


def test_parse_trade_quantity_when_pdf_splits_decimal_with_space():
    text = """
2023.10
股票交易明细
市场: 美国市场; 币种: 美元
2023.10.13 2023.10.17 OS2023101600118 买入 SE Sea 103. 00 44.81 4,615.43 -4,616.74
下单时间 成交时间 数量 平均价格
2023.10.18 2023.10.20 OS2023101900653 卖出 SE Sea 103. 00 46.44 4,783.32 4,781.96
下单时间 成交时间 数量 平均价格
"""

    statement = parse_statement_text("statement-monthly-202310-H00000000.pdf", text)

    assert [(trade.side, trade.symbol, trade.quantity) for trade in statement.trades] == [
        ("BUY", "SE", Decimal("103.00")),
        ("SELL", "SE", Decimal("103.00")),
    ]


def test_parse_trade_quantity_when_pdf_splits_integer_components():
    text = """
2023.10
股票交易明细
市场: 美国市场; 币种: 美元
2023.10.03 2023.10.05 OS2023100401792 买入 NIO NIO 1,0 60.00 8.6567 9,176.10 -9,184.58
2023.10.13 2023.10.17 OS2023101600123 买入 SNAP Snap 5 05.00 9.12 4,605.60 -4,609.65
2023.10.20 2023.10.24 OS2023102300759 买入 T AT & T 59 5.00 15.65 9,311.75 -9,320.97
"""

    statement = parse_statement_text("statement-monthly-202310-H00000000.pdf", text)

    assert [(trade.symbol, trade.quantity) for trade in statement.trades] == [
        ("NIO", Decimal("1060.00")),
        ("SNAP", Decimal("505.00")),
        ("T", Decimal("595.00")),
    ]


def test_parse_cash_flow_amount_stops_before_statement_footer():
    text = """
2024.07
其他资金出入明细
币种: 美元
2024.07.01 贷款利息 融资利息 -6.72
客户姓名 H00000000 Page 1 of 2
2024.07
综合账户月结单
2024.07.31
币种: 港元
2025.10.15 现金取款 -72,146.65
客户姓名 H00000000 Page 1 of 2
2025.10
综合账户月结单
2025.10.31
责任说明
"""

    statement = parse_statement_text("statement-monthly-202407-H00000000.pdf", text)

    assert [(flow.kind, flow.currency, flow.amount) for flow in statement.cash_flows] == [
        ("INTEREST", "USD", Decimal("-6.72")),
        ("WITHDRAWAL", "HKD", Decimal("-72146.65")),
    ]
