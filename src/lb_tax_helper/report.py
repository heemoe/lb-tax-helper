from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from html import escape
from pathlib import Path

from .fifo import build_fifo_ledger
from .models import CashFlow, MonthSummary, PdfReadResult, Statement, TaxReport, YearSummary
from .parser import parse_statement_text
from .pdf_reader import read_pdf_text

DEFAULT_PASSWORDS: list[str] = []
DEFAULT_HKD_CNY_RATE = Decimal("0.87318")
DEFAULT_USD_HKD_RATE = Decimal("7.8")
CENT = Decimal("0.01")
DEFAULT_TAX_RATE = Decimal("0.20")


def build_report(
    input_dir: Path,
    passwords: list[str] | None = None,
    hkd_cny_rate: str | Decimal = DEFAULT_HKD_CNY_RATE,
    years: set[str] | None = None,
) -> TaxReport:
    password_candidates = passwords or DEFAULT_PASSWORDS
    hkd_cny = Decimal(str(hkd_cny_rate))
    pdf_paths = [path for path in sorted(input_dir.glob("*.pdf")) if _year_allowed(path.name, years)]
    read_results = [read_pdf_text(path, password_candidates) for path in pdf_paths]
    read_errors = [result for result in read_results if result.error is not None]
    statements = [
        parse_statement_text(result.path.name, result.text)
        for result in read_results
        if result.error is None and _year_allowed(result.path.name, years)
    ]

    trades = [trade for statement in statements for trade in statement.trades]
    ledger = build_fifo_ledger(trades)
    sales_by_month = defaultdict(list)
    for sale in ledger.sales:
        sales_by_month[sale.trade.month].append(sale)

    cash_by_month = defaultdict(list)
    for statement in statements:
        for flow in statement.cash_flows:
            cash_by_month[flow.month].append(flow)

    raw_rates_by_month = {statement.month: statement.usd_hkd_rate for statement in statements}
    rates_by_month = {statement.month: statement.usd_hkd_rate or DEFAULT_USD_HKD_RATE for statement in statements}
    warnings_by_month: dict[str, list[str]] = defaultdict(list)
    for statement in statements:
        warnings_by_month[statement.month].extend(statement.warnings)

    months: list[MonthSummary] = []
    for month in sorted({statement.month for statement in statements}):
        sales = sales_by_month[month]
        flows = cash_by_month[month]
        realized_hkd = sum((_to_hkd(sale.realized_pl, sale.trade.currency, rates_by_month[month]) for sale in sales if sale.realized_pl is not None), Decimal("0"))
        dividend_hkd = _sum_flows(flows, "DIVIDEND", rates_by_month[month])
        withholding_hkd = _sum_flows(flows, "WITHHOLDING_TAX", rates_by_month[month])
        interest_hkd = _sum_flows(flows, "INTEREST", rates_by_month[month])
        reference_profit_hkd = realized_hkd + dividend_hkd
        incomplete_sales = [sale for sale in sales if sale.realized_pl is None]
        warnings = list(warnings_by_month[month])
        if any(flow.kind == "WITHHOLDING_TAX" and flow.amount > 0 for flow in flows):
            warnings.append("预扣税金额为正数, 请复核是否为退回或解析异常")
        if raw_rates_by_month.get(month) is None and _month_needs_usd_conversion(sales, flows):
            warnings.append("未找到 USD/HKD 参考汇率, USD 金额按默认 7.8 折算")
        if incomplete_sales:
            warnings.append(f"未匹配期初仓位 {len(incomplete_sales)} 笔")
        months.append(
            MonthSummary(
                month=month,
                realized_hkd=_money(realized_hkd),
                dividend_hkd=_money(dividend_hkd),
                dividend_cny=_money(dividend_hkd * hkd_cny),
                withholding_hkd=_money(withholding_hkd),
                interest_hkd=_money(interest_hkd),
                reference_profit_hkd=_money(reference_profit_hkd),
                reference_profit_cny=_money(reference_profit_hkd * hkd_cny),
                is_complete=not incomplete_sales and not warnings,
                warnings=warnings,
                sales=sales,
                cash_flows=flows,
            )
        )

    years_summary = _build_years(months, hkd_cny)
    return TaxReport(
        months=months,
        years=years_summary,
        statements=statements,
        read_errors=read_errors,
        hkd_cny_rate=hkd_cny,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )


def render_html_report(report: TaxReport) -> str:
    filing_rows = "\n".join(_render_filing_row(year) for year in report.years)
    year_cards = "\n".join(_render_year_card(year) for year in report.years)
    year_rows = "\n".join(_render_year_row(year) for year in report.years)
    month_rows = "\n".join(_render_month_row(month) for month in report.months)
    details = "\n".join(_render_month_detail(month) for month in report.months)
    errors = "\n".join(_render_error(error) for error in report.read_errors)
    period = _report_period(report)
    statement_count = len(report.statements) + len(report.read_errors)
    incomplete_count = sum(1 for month in report.months if not month.is_complete)
    overall_status = _overall_status_text(incomplete_count, len(report.read_errors))

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>长桥月结单报税统计</title>
  <style>
    :root {{
      color-scheme: light;
      --ink: #172033;
      --muted: #657084;
      --line: #d9dfeb;
      --line-strong: #bec7d8;
      --bg: #f6f8fb;
      --surface: #ffffff;
      --surface-soft: #eef4f8;
      --brand: #145c63;
      --blue: #255a9b;
      --good: #0a7f55;
      --bad: #b42318;
      --warn: #a15c00;
      --warn-bg: #fff4e5;
      --accent: #7a4b00;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font: 14px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}
    .shell {{
      max-width: 1180px;
      margin: 0 auto;
      padding: 0 20px;
    }}
    .hero {{
      background: linear-gradient(180deg, #ffffff 0%, #edf5f6 100%);
      border-bottom: 1px solid var(--line);
    }}
    .hero-inner {{
      padding: 30px 20px 26px;
    }}
    h1, h2, h3, p {{ margin-top: 0; }}
    h1 {{
      max-width: 760px;
      margin-bottom: 10px;
      font-size: 32px;
      line-height: 1.15;
      letter-spacing: 0;
    }}
    h2 {{ margin-bottom: 8px; font-size: 22px; }}
    h3 {{ margin: 18px 0 10px; font-size: 16px; }}
    .eyebrow {{
      color: var(--brand);
      font-size: 13px;
      font-weight: 700;
      margin-bottom: 8px;
    }}
    .lead {{
      max-width: 850px;
      color: #39465a;
      font-size: 16px;
      margin-bottom: 16px;
    }}
    .meta-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
      color: var(--muted);
    }}
    .meta-pill, .status-pill {{
      display: inline-flex;
      align-items: center;
      min-height: 26px;
      padding: 3px 9px;
      border: 1px solid var(--line);
      border-radius: 999px;
      background: #fff;
      font-size: 12px;
      font-weight: 650;
      white-space: nowrap;
    }}
    .status-ok {{ color: var(--good); border-color: #b8dfd0; background: #edf8f3; }}
    .status-bad {{ color: var(--bad); border-color: #f2b8b5; background: #fff0ef; }}
    main {{ padding: 20px 0 48px; }}
    section {{
      margin: 22px 0 30px;
    }}
    .section-copy {{ color: var(--muted); max-width: 860px; margin-bottom: 14px; }}
    .read-guide {{
      display: grid;
      grid-template-columns: minmax(0, 1.15fr) minmax(280px, 0.85fr);
      gap: 16px;
      align-items: stretch;
    }}
    .guide-panel, .year-card, .note-panel {{
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 16px;
    }}
    .guide-list {{
      margin: 0;
      padding-left: 22px;
    }}
    .guide-list li {{ margin: 8px 0; }}
    .formula {{
      background: var(--surface-soft);
      border-left: 4px solid var(--brand);
      padding: 12px 14px;
      border-radius: 6px;
      color: #253348;
    }}
    .formula strong {{ color: var(--brand); }}
    .filing-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
      gap: 12px;
    }}
    .filing-card {{
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 16px;
    }}
    .filing-card h3 {{ margin-top: 0; }}
    .filing-items {{
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 8px 14px;
      margin: 0;
    }}
    .filing-items dt {{ color: var(--muted); }}
    .filing-items dd {{ margin: 0; text-align: right; font-weight: 750; }}
    .tax-total {{
      margin-top: 12px;
      padding-top: 12px;
      border-top: 1px solid var(--line);
      color: var(--accent);
      font-weight: 800;
    }}
    .year-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 12px;
    }}
    .year-card header {{
      display: flex;
      justify-content: space-between;
      gap: 10px;
      align-items: flex-start;
      margin-bottom: 12px;
    }}
    .year-title {{ font-size: 18px; font-weight: 800; }}
    .primary-label {{ color: var(--muted); font-size: 12px; font-weight: 650; }}
    .primary-amount {{
      margin: 4px 0 2px;
      font-size: 28px;
      line-height: 1.15;
      font-weight: 800;
      letter-spacing: 0;
    }}
    .primary-amount span {{ font-size: 13px; color: var(--muted); font-weight: 700; }}
    .metric-grid {{
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 6px 14px;
      margin: 14px 0 0;
      color: var(--muted);
    }}
    .metric-grid dd {{ margin: 0; color: var(--ink); font-weight: 650; text-align: right; }}
    .positive {{ color: var(--good); }}
    .negative {{ color: var(--bad); }}
    .neutral {{ color: var(--ink); }}
    .table-wrap {{
      overflow-x: auto;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface);
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      min-width: 880px;
    }}
    th, td {{
      border-bottom: 1px solid var(--line);
      padding: 9px 10px;
      text-align: right;
      vertical-align: top;
      word-break: break-word;
    }}
    tr:last-child td {{ border-bottom: 0; }}
    th:first-child, td:first-child, .left {{ text-align: left; }}
    th {{ color: var(--muted); font-weight: 700; background: #f9fafc; }}
    .money {{ font-variant-numeric: tabular-nums; font-weight: 700; white-space: nowrap; }}
    .subline {{ display: block; color: var(--muted); font-size: 12px; margin-top: 2px; }}
    .ok {{ color: var(--good); font-weight: 700; }}
    .bad {{ color: var(--bad); font-weight: 700; }}
    .warning {{
      background: var(--warn-bg);
      border: 1px solid #ffd79a;
      border-radius: 6px;
      padding: 10px 12px;
      margin: 8px 0;
      color: var(--warn);
    }}
    details {{
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 8px;
      margin: 10px 0;
      overflow: hidden;
    }}
    summary {{
      cursor: pointer;
      display: grid;
      grid-template-columns: 110px minmax(0, 1fr) auto;
      gap: 10px;
      align-items: center;
      padding: 12px 14px;
      font-weight: 750;
    }}
    details[open] summary {{ border-bottom: 1px solid var(--line); }}
    .summary-metrics {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px 12px;
      color: var(--muted);
      font-size: 12px;
      font-weight: 650;
    }}
    .detail-body {{ padding: 4px 14px 16px; }}
    .detail-note {{ color: var(--muted); margin: 10px 0 12px; }}
    .empty {{ color: var(--muted); margin: 0; }}
    .legacy-table {{ margin-top: 12px; }}
    .legacy-table h2 {{ margin-top: 20px; }}
    .small {{ color: var(--muted); font-size: 12px; }}
    @media (max-width: 760px) {{
      .hero-inner {{ padding-top: 24px; }}
      h1 {{ font-size: 26px; }}
      .read-guide {{ grid-template-columns: 1fr; }}
      summary {{ grid-template-columns: 1fr; }}
      .primary-amount {{ font-size: 24px; }}
    }}
  </style>
</head>
<body>
<header class="hero">
  <div class="shell hero-inner">
    <div class="eyebrow">长桥月结单报税统计</div>
    <h1>先看报税填表参考，再展开月份核对来源</h1>
    <p class="lead">这份报表是报税草稿，不是税务法律意见。它把股票卖出盈利和股息红利拆成税表里的不同项目，避免把“参考盈利”误填进某一个所得类别。</p>
    <div class="meta-row">
      <span class="meta-pill">覆盖月份: {escape(period)}</span>
      <span class="meta-pill">PDF: {statement_count} 份</span>
      <span class="meta-pill">生成时间: {escape(report.generated_at)}</span>
      <span class="meta-pill">1 HKD = {_fmt(report.hkd_cny_rate)} CNY</span>
      {_status_pill(incomplete_count == 0 and not report.read_errors, overall_status)}
    </div>
  </div>
</header>
<main class="shell">
  <section class="read-guide">
    <div class="guide-panel">
      <h2>先看这里</h2>
      <ol class="guide-list">
        <li><strong>财产转让所得</strong> 对应股票/期权卖出的已实现盈亏，不包含股息。</li>
        <li><strong>利息、股息、红利所得</strong> 对应股息折 CNY，不包含股票卖出盈利。</li>
        <li><strong>参考盈利</strong> 只是分析口径: 已实现盈亏 + 股息，不要直接填进某一个税表项目。</li>
        <li><strong>预扣税、融资利息</strong> 只单独列示，没有被静默抵扣进应纳税额。</li>
      </ol>
    </div>
    <div class="note-panel">
      <h2>口径</h2>
      <p class="formula"><strong>财产转让所得应纳税额</strong> = 已实现盈亏折 CNY x 20%<br><strong>股息红利所得应纳税额</strong> = 股息折 CNY x 20%</p>
      <p class="small">CNY 只是按生成报表时的 HKD/CNY 参考汇率换算。严格申报口径、历史汇率和税项抵扣规则，需要按实际税务要求确认。</p>
    </div>
  </section>
  <section>
    <h2>报税填表参考</h2>
    <p class="section-copy">这一区按个税 App 常见项目拆开。填财产转让所得时看“境外财产转让所得应纳税所得额”，填股息红利时看“境外利息、股息、红利所得应纳税所得额”。</p>
    <div class="filing-grid">{filing_rows}</div>
  </section>
  <section>
    <h2>年度分析总览</h2>
    <p class="section-copy">这里保留“已实现盈亏 + 股息”的分析口径，方便看整体收益；报税填表优先使用上面的拆分字段。</p>
    <div class="year-grid">{year_cards}</div>
    <div class="table-wrap legacy-table">
      <table>
        <thead><tr><th>年份</th><th>已实现盈亏 HKD</th><th>股息 HKD</th><th>股息折 CNY</th><th>预扣税 HKD</th><th>融资利息 HKD</th><th>参考盈利 HKD</th><th>参考盈利 CNY</th><th>状态</th></tr></thead>
        <tbody>{year_rows}</tbody>
      </table>
    </div>
  </section>
  <section>
    <h2>月度统计</h2>
    <p class="section-copy">月度表把“当月结论”和“构成”分开看。换汇、取款等流水只在明细里展示，不计入参考盈利。</p>
    <div class="table-wrap">
      <table>
        <thead><tr><th>月份</th><th>当月参考盈利 HKD</th><th>构成 HKD</th><th>股息折 CNY</th><th>税费单独列示 HKD</th><th>参考盈利 CNY</th><th>状态</th></tr></thead>
        <tbody>{month_rows}</tbody>
      </table>
    </div>
  </section>
  <section>
    <h2>明细与审计线索</h2>
    <p class="section-copy">这里保留每笔卖出与买入 lot 的匹配关系。遇到税务局或自己复核成本时，从对应月份展开查看。</p>
    {details}
  </section>
  <section>
    <h2>PDF 读取错误</h2>
    {errors or '<p class="small">无读取错误。</p>'}
  </section>
</main>
</body>
</html>
"""


def _render_year_card(year: YearSummary) -> str:
    return f"""
<article class="year-card">
  <header>
    <div>
      <div class="year-title">{escape(year.year)}</div>
      <div class="primary-label">默认草稿主数 · 参考盈利 HKD</div>
    </div>
    {_status_pill(year.is_complete, "完整" if year.is_complete else "需复核")}
  </header>
  <div class="primary-amount {_amount_class(year.reference_profit_hkd)}">{_fmt_profit(year.reference_profit_hkd)} <span>HKD</span></div>
  <div class="small">约 {_fmt_money(year.reference_profit_cny)} CNY</div>
  <dl class="metric-grid">
    <dt>已实现盈亏</dt><dd class="{_amount_class(year.realized_hkd)}">{_fmt_profit(year.realized_hkd)}</dd>
    <dt>股息</dt><dd>{_fmt_money(year.dividend_hkd)}</dd>
    <dt>股息折 CNY</dt><dd>{_fmt_money(year.dividend_cny)}</dd>
    <dt>预扣税</dt><dd>{_fmt_money(year.withholding_hkd)}</dd>
    <dt>融资利息</dt><dd>{_fmt_money(year.interest_hkd)}</dd>
  </dl>
</article>
"""


def _render_filing_row(year: YearSummary) -> str:
    realized_income = _nonnegative(year.realized_cny)
    realized_tax = _nonnegative(year.realized_tax_cny)
    return f"""
<article class="filing-card">
  <h3>{escape(year.year)} 填表参考</h3>
  <dl class="filing-items">
    <dt>境外财产转让所得应纳税所得额</dt><dd class="money">{_fmt_money(realized_income)}</dd>
    <dt>税率</dt><dd>0.2</dd>
    <dt>财产转让所得应纳税额</dt><dd class="money">{_fmt_money(realized_tax)}</dd>
    <dt>境外利息、股息、红利所得应纳税所得额</dt><dd class="money">{_fmt_money(year.dividend_cny)}</dd>
    <dt>税率</dt><dd>0.2</dd>
    <dt>利息、股息、红利所得应纳税额</dt><dd class="money">{_fmt_money(year.dividend_tax_cny)}</dd>
  </dl>
  <div class="tax-total">两项应纳税额合计: {_fmt_money(realized_tax + year.dividend_tax_cny)} CNY</div>
</article>
"""


def _render_year_row(year: YearSummary) -> str:
    status = _status_pill(year.is_complete, "完整" if year.is_complete else "需复核")
    return (
        f"<tr><td><strong>{escape(year.year)}</strong></td>"
        f"<td class=\"money {_amount_class(year.realized_hkd)}\">{_fmt_profit(year.realized_hkd)}</td>"
        f"<td class=\"money\">{_fmt_money(year.dividend_hkd)}</td>"
        f"<td class=\"money\">{_fmt_money(year.dividend_cny)}</td>"
        f"<td class=\"money\">{_fmt_money(year.withholding_hkd)}</td>"
        f"<td class=\"money\">{_fmt_money(year.interest_hkd)}</td>"
        f"<td class=\"money {_amount_class(year.reference_profit_hkd)}\">{_fmt_profit(year.reference_profit_hkd)}</td>"
        f"<td class=\"money\">{_fmt_money(year.reference_profit_cny)}</td><td>{status}</td></tr>"
    )


def _render_month_row(month: MonthSummary) -> str:
    status = _status_pill(month.is_complete, "完整" if month.is_complete else "需复核")
    if month.warnings:
        status += "".join(f'<span class="subline">{escape(warning)}</span>' for warning in month.warnings)
    return (
        f"<tr><td><strong>{escape(month.month)}</strong></td>"
        f"<td class=\"money {_amount_class(month.reference_profit_hkd)}\">{_fmt_profit(month.reference_profit_hkd)}</td>"
        f"<td class=\"left\">已实现盈亏 <span class=\"money {_amount_class(month.realized_hkd)}\">{_fmt_profit(month.realized_hkd)}</span>"
        f"<span class=\"subline\">股息 {_fmt_money(month.dividend_hkd)}</span></td>"
        f"<td class=\"money\">{_fmt_money(month.dividend_cny)}</td>"
        f"<td class=\"left\">预扣税 <span class=\"money\">{_fmt_money(month.withholding_hkd)}</span>"
        f"<span class=\"subline\">融资利息 {_fmt_money(month.interest_hkd)}</span></td>"
        f"<td class=\"money\">{_fmt_money(month.reference_profit_cny)}</td><td class=\"left\">{status}</td></tr>"
    )


def _render_month_detail(month: MonthSummary) -> str:
    warnings = "".join(f'<div class="warning">{escape(warning)}</div>' for warning in month.warnings)
    sales_rows = "\n".join(_render_sale_row(sale) for sale in month.sales) or "<tr><td colspan=\"8\" class=\"left small\">本月无卖出交易。</td></tr>"
    cash_rows = "\n".join(_render_cash_row(flow) for flow in month.cash_flows) or "<tr><td colspan=\"5\" class=\"left small\">本月无现金流水。</td></tr>"
    cash_count = len(month.cash_flows)
    return f"""
<details>
  <summary>
    <span>{escape(month.month)}</span>
    <span class="summary-metrics">
      <span>参考盈利 {_fmt_profit(month.reference_profit_hkd)} HKD</span>
      <span>卖出 {len(month.sales)} 笔</span>
      <span>现金流水 {cash_count} 条</span>
    </span>
    {_status_pill(month.is_complete, "完整" if month.is_complete else "需复核")}
  </summary>
  <div class="detail-body">
    {warnings}
    <p class="detail-note">本月参考盈利 = 已实现盈亏 {_fmt_profit(month.realized_hkd)} + 股息 {_fmt_money(month.dividend_hkd)}。下面保留原始匹配线索，便于复核。</p>
    <h3>卖出 FIFO 匹配</h3>
    <div class="table-wrap">
      <table>
        <thead><tr><th>日期</th><th>标的</th><th>币种</th><th>数量</th><th>卖出净收入</th><th>FIFO 成本</th><th>已实现盈亏</th><th>成本来源</th></tr></thead>
        <tbody>{sales_rows}</tbody>
      </table>
    </div>
    <h3>现金流水</h3>
    <div class="table-wrap">
      <table>
        <thead><tr><th>日期</th><th>类型</th><th>币种</th><th>金额</th><th>报表口径</th></tr></thead>
        <tbody>{cash_rows}</tbody>
      </table>
    </div>
  </div>
</details>
"""


def _render_sale_row(sale) -> str:
    if sale.realized_pl is None:
        pl = '<span class="bad">未匹配期初仓位</span>'
        match_text = f"缺失买入成本: 数量 {_fmt(sale.unmatched_quantity)}"
    else:
        pl = f'<span class="money {_amount_class(sale.realized_pl)}">{_fmt_profit(sale.realized_pl)}</span>'
        match_text = "; ".join(
            f"{match.buy_date} 买入单 {match.buy_order_id}: 数量 {_fmt(match.quantity)}, 成本 {_fmt_money(match.allocated_cost)}"
            for match in sale.matches
        )
    return (
        f"<tr><td>{escape(sale.trade.trade_date)}</td><td class=\"left\">{escape(sale.trade.symbol)}</td>"
        f"<td>{escape(sale.trade.currency)}</td><td>{_fmt(sale.trade.quantity)}</td>"
        f"<td class=\"money\">{_fmt_money(sale.proceeds)}</td><td class=\"money\">{_fmt_money(sale.cost_basis)}</td>"
        f"<td>{pl}</td><td class=\"left small\">{escape(match_text)}</td></tr>"
    )


def _render_cash_row(flow: CashFlow) -> str:
    return (
        f"<tr><td>{escape(flow.date)}</td><td class=\"left\">{escape(_cash_kind_label(flow.kind))}</td>"
        f"<td>{escape(flow.currency)}</td><td class=\"money {_amount_class(flow.amount)}\">{_fmt_profit(flow.amount)}</td>"
        f"<td class=\"left small\">{escape(_cash_flow_scope(flow.kind))}</td></tr>"
    )


def _render_error(error: PdfReadResult) -> str:
    return f'<div class="warning">{escape(_mask_account(error.path.name))}: {escape(error.error or "")}</div>'


def _report_period(report: TaxReport) -> str:
    if not report.months:
        return "无可用月份"
    first = report.months[0].month
    last = report.months[-1].month
    return first if first == last else f"{first} 至 {last}"


def _overall_status_text(incomplete_months: int, read_errors: int) -> str:
    if incomplete_months == 0 and read_errors == 0:
        return "全部月份完整"
    parts = []
    if incomplete_months:
        parts.append(f"{incomplete_months} 个月需复核")
    if read_errors:
        parts.append(f"{read_errors} 个 PDF 读取失败")
    return "，".join(parts)


def _status_pill(is_ok: bool, text: str) -> str:
    css_class = "status-ok" if is_ok else "status-bad"
    return f'<span class="status-pill {css_class}">{escape(text)}</span>'


def _amount_class(value: Decimal | None) -> str:
    if value is None or value == 0:
        return "neutral"
    return "positive" if value > 0 else "negative"


def _fmt_profit(value: Decimal) -> str:
    if value > 0:
        return f"+{_fmt_money(value)}"
    return _fmt_money(value)


def _cash_kind_label(kind: str) -> str:
    labels = {
        "DIVIDEND": "股息",
        "WITHHOLDING_TAX": "预扣税 / 股息税",
        "INTEREST": "融资利息",
        "FX": "换汇",
        "WITHDRAWAL": "取款",
        "DEPOSIT": "存款",
    }
    return labels.get(kind, kind)


def _cash_flow_scope(kind: str) -> str:
    if kind == "DIVIDEND":
        return "计入参考盈利"
    if kind in {"WITHHOLDING_TAX", "INTEREST"}:
        return "单独列示，不自动抵扣"
    if kind in {"FX", "WITHDRAWAL", "DEPOSIT"}:
        return "仅展示，不计入收益"
    return "仅展示"


def _build_years(months: list[MonthSummary], hkd_cny: Decimal) -> list[YearSummary]:
    by_year: dict[str, list[MonthSummary]] = defaultdict(list)
    for month in months:
        by_year[month.month[:4]].append(month)
    years: list[YearSummary] = []
    for year, rows in sorted(by_year.items()):
        realized = sum((row.realized_hkd for row in rows), Decimal("0"))
        dividend = sum((row.dividend_hkd for row in rows), Decimal("0"))
        withholding = sum((row.withholding_hkd for row in rows), Decimal("0"))
        interest = sum((row.interest_hkd for row in rows), Decimal("0"))
        reference = realized + dividend
        years.append(
            YearSummary(
                year=year,
                realized_hkd=_money(realized),
                realized_cny=_money(realized * hkd_cny),
                realized_tax_cny=_money(realized * hkd_cny * DEFAULT_TAX_RATE),
                dividend_hkd=_money(dividend),
                dividend_cny=_money(dividend * hkd_cny),
                dividend_tax_cny=_money(dividend * hkd_cny * DEFAULT_TAX_RATE),
                withholding_hkd=_money(withholding),
                interest_hkd=_money(interest),
                reference_profit_hkd=_money(reference),
                reference_profit_cny=_money(reference * hkd_cny),
                is_complete=all(row.is_complete for row in rows),
            )
        )
    return years


def _sum_flows(flows: list[CashFlow], kind: str, usd_hkd_rate: Decimal) -> Decimal:
    return sum((_to_hkd(flow.amount, flow.currency, usd_hkd_rate) for flow in flows if flow.kind == kind), Decimal("0"))


def _month_needs_usd_conversion(sales, flows: list[CashFlow]) -> bool:
    for sale in sales:
        if sale.trade.currency == "USD" and sale.realized_pl is not None:
            return True
    return any(flow.currency == "USD" and flow.kind in {"DIVIDEND", "WITHHOLDING_TAX", "INTEREST"} for flow in flows)


def _to_hkd(amount: Decimal | None, currency: str, usd_hkd_rate: Decimal) -> Decimal:
    if amount is None:
        return Decimal("0")
    if currency == "HKD":
        return amount
    if currency == "USD":
        return amount * usd_hkd_rate
    return amount


def _year_allowed(filename: str, years: set[str] | None) -> bool:
    if not years:
        return True
    return any(year in filename for year in years)


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, ROUND_HALF_UP)


def _nonnegative(value: Decimal) -> Decimal:
    return max(value, Decimal("0.00"))


def _fmt_money(value: Decimal) -> str:
    return f"{value:,.2f}"


def _fmt(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _mask_account(value: str) -> str:
    return __import__("re").sub(r"H\d+", "H******", value)
