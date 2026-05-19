---
name: longbridge-tax-skill
description: Build local China resident tax-filing drafts from Longbridge monthly statement PDFs. Use when the user has password-protected Longbridge or Long Bridge monthly statement PDFs and asks to parse statements, calculate FIFO realized gains/losses, dividends, withholding tax, HKD/CNY reference amounts, China individual income tax filing fields, or generate a static HTML report for audit and filing review.
---

# 长桥月结单报税Skill

Use this skill to run the local `lb-tax-helper` workflow and explain the generated report without exposing private brokerage PDFs.

## Privacy Rules

- Keep all PDFs, extracted text, generated HTML, account numbers, addresses, and names local.
- Do not commit or paste statement PDFs, `output/`, `tmp/`, `reports/`, `exports/`, `parsed/`, or files containing account identifiers.
- Prefer the repository `.gitignore` patterns before running any report.
- Treat the output as a filing draft and audit trail, not tax or legal advice.

## Standard Workflow

1. Locate the project root containing `pyproject.toml` and `src/lb_tax_helper/`.
2. Put Longbridge monthly statement PDFs under `monthly-statements/`.
3. Build the report with the helper script:

```bash
python skills/longbridge-tax-skill/scripts/build_longbridge_tax_report.py \
  --input monthly-statements \
  --output output/report.html
```

4. Pass passwords explicitly; never hard-code a user's private PDF password in the repository or skill:

```bash
python skills/longbridge-tax-skill/scripts/build_longbridge_tax_report.py \
  --password <password-1> \
  --password <password-2>
```

5. Use `--year 2024` or repeated `--year` flags when the user only wants selected tax years.
6. Open or inspect `output/report.html`. If browser automation cannot access `file://`, use static checks with `rg` and report the exact file path.
7. If any month says `需复核`, inspect the warning and the month detail before giving filing numbers.

## Report Reading Order

Use the `报税填表参考` section first. It separates fields by tax-form category:

- `境外财产转让所得应纳税所得额`: realized stock/option gains after FIFO cost basis, converted to CNY.
- `财产转让所得应纳税额`: the above amount times 20%, with losses displayed as zero for direct filing reference.
- `境外利息、股息、红利所得应纳税所得额`: dividends converted to CNY.
- `利息、股息、红利所得应纳税额`: dividends converted to CNY times 20%.

Use `年度分析总览` only as an analysis view. `参考盈利` is `已实现盈亏 + 股息`; do not put it directly into a single tax-form field.

For tax-form wording and user-facing explanations, read `references/tax-fields.md`.

## Implementation Notes

- FIFO cost basis is calculated from parsed buys and sells.
- Buy net outflow is cost basis; sell net inflow is proceeds.
- Missing beginning lots must stay visible and make the period incomplete.
- Withholding tax and financing interest are listed separately and are not silently deducted from reference profit.
- FX and withdrawals are displayed as cash movements but not counted as income.
- CNY values use the report generation HKD/CNY reference rate unless the user supplies a different rate.

## Verification

After changes or before telling the user the report is ready, run:

```bash
uv run pytest
uv run lb-tax-helper build --input monthly-statements --output output/report.html
uv run python -m compileall src
```

Then confirm:

- `read_errors` is zero or explicitly reported.
- No month marked `需复核` is used as final filing advice without explanation.
- The HTML contains `报税填表参考`.
- Private identifiers do not appear in the generated HTML.
