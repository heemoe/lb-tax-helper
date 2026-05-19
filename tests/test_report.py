from pathlib import Path

import os

import pytest

import lb_tax_helper.report as report_module
from lb_tax_helper.models import PdfReadResult
from lb_tax_helper.report import build_report, render_html_report


def test_build_report_from_real_pdfs_marks_unmatched_sales_and_includes_all_months(tmp_path):
    files = sorted(Path("monthly-statements").glob("statement-monthly-*.pdf"))
    passwords = [item.strip() for item in os.environ.get("LB_TAX_HELPER_TEST_PASSWORDS", "").split(",") if item.strip()]
    if not files:
        pytest.skip("monthly statement PDFs are private and not committed")
    if not passwords:
        pytest.skip("set LB_TAX_HELPER_TEST_PASSWORDS to run private PDF integration test")
    report = build_report(
        input_dir=Path("monthly-statements"),
        passwords=passwords,
        hkd_cny_rate="0.87318",
    )

    months = {month.month for month in report.months}
    assert "2023-09" in months
    assert "2023-12" in months
    assert "2024-01" in months
    assert "2025-12" in months
    assert len(months) == len(files)
    assert report.years
    assert all(month.is_complete for month in report.months)
    assert next(month for month in report.months if month.month == "2025-11").is_complete
    assert next(month for month in report.months if month.month == "2025-12").is_complete
    assert [
        sale
        for month in report.months
        for sale in month.sales
        if sale.trade.quantity == 0 and sale.trade.net_amount != 0
    ] == []
    assert [
        flow
        for month in report.months
        for flow in month.cash_flows
        if (flow.kind in {"WITHDRAWAL", "INTEREST"} and flow.amount > 0)
    ] == []

    html = render_html_report(report)

    assert "年度分析总览" in html
    assert "先看这里" in html
    assert "分析口径" in html
    assert "财产转让所得应纳税额</strong> = 已实现盈亏折 CNY x 20%" in html
    assert "仅展示，不计入收益" in html
    assert "报税填表参考" in html
    assert "境外财产转让所得应纳税所得额" in html
    assert "境外利息、股息、红利所得应纳税所得额" in html
    assert "95,643.62" in html
    assert "19,128.72" in html
    assert "股息折 CNY" in html
    assert "1,895.10" in html
    assert "379.02" in html
    assert "1,004.86" in html
    assert "2023-09" in html
    assert "2023-12" in html
    assert "2024-01" in html
    assert "2025-12" in html
    assert "未匹配期初仓位" not in html
    assert "1 HKD = 0.87318 CNY" in html


def test_build_report_year_filter_excludes_read_errors_from_other_years(tmp_path, monkeypatch):
    current_year_pdf = tmp_path / "statement-monthly-202401-H00000000.pdf"
    other_year_pdf = tmp_path / "statement-monthly-202501-H00000000.pdf"
    current_year_pdf.write_bytes(b"%PDF-2024")
    other_year_pdf.write_bytes(b"%PDF-2025")

    def fake_read_pdf_text(path, passwords):
        if "202501" in path.name:
            return PdfReadResult(path=path, password_used=None, text="", pages=0, error="bad password")
        return PdfReadResult(path=path, password_used="secret", text="2024.01\n综合账户月结单\n", pages=1)

    monkeypatch.setattr(report_module, "read_pdf_text", fake_read_pdf_text)

    report = build_report(tmp_path, passwords=["secret"], years={"2024"})

    assert [month.month for month in report.months] == ["2024-01"]
    assert report.read_errors == []


def test_build_report_marks_positive_withholding_for_review(tmp_path, monkeypatch):
    statement_pdf = tmp_path / "statement-monthly-202410-H00000000.pdf"
    statement_pdf.write_bytes(b"%PDF-2024")

    def fake_read_pdf_text(path, passwords):
        text = """
2024.10
USD 换汇至 HKD @ 7.8
其他资金出入明细
币种: 美元
2024.10.02 公司行动其他费用 TSLL.US Cash Dividend: 0.08028 USD per Share
Withholding Tax/Dividend Fee 9.45
"""
        return PdfReadResult(path=path, password_used="secret", text=text, pages=1)

    monkeypatch.setattr(report_module, "read_pdf_text", fake_read_pdf_text)

    report = build_report(tmp_path, passwords=["secret"])

    assert report.months[0].is_complete is False
    assert report.months[0].warnings == ["预扣税金额为正数, 请复核是否为退回或解析异常"]
