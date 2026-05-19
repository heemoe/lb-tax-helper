import os
from pathlib import Path

import pytest

from lb_tax_helper.pdf_reader import read_pdf_text


def test_all_statement_pdfs_unlock_with_configured_passwords():
    files = sorted(Path("monthly-statements").glob("statement-monthly-*.pdf"))
    passwords = [item.strip() for item in os.environ.get("LB_TAX_HELPER_TEST_PASSWORDS", "").split(",") if item.strip()]
    if not files:
        pytest.skip("monthly statement PDFs are private and not committed")
    if not passwords:
        pytest.skip("set LB_TAX_HELPER_TEST_PASSWORDS to run private PDF integration test")

    results = [read_pdf_text(path, passwords) for path in files]

    assert len(results) == len(files)
    assert len(results) >= 28
    assert all(result.error is None for result in results)
    assert {result.password_used for result in results}.issubset(set(passwords))
    assert all("综合" in result.text for result in results)
