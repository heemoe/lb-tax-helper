# Tax Field Reference

Use this reference when explaining the HTML report fields to a user filling China individual income tax foreign-income forms.

## Field Mapping

| HTML field | Tax-form meaning | Include stock trading gains? |
|---|---|---|
| `境外财产转让所得应纳税所得额` | Realized stock/option gains after FIFO cost basis, converted to CNY | Yes |
| `财产转让所得应纳税额` | `境外财产转让所得应纳税所得额 x 20%` | Yes |
| `境外利息、股息、红利所得应纳税所得额` | Dividends converted to CNY | No |
| `利息、股息、红利所得应纳税额` | `境外利息、股息、红利所得应纳税所得额 x 20%` | No |
| `参考盈利` | Analysis-only amount: realized P/L plus dividends | Do not file directly |
| `预扣税` | Foreign withholding tax or dividend fee parsed from statements | List separately; do not silently net |
| `融资利息` | Margin/financing interest parsed from statements | List separately; do not silently net |

## Explanation Pattern

When the user asks whether a value is correct:

1. Identify the tax year first.
2. Compare the user's screenshot with `报税填表参考`, not `年度分析总览`.
3. If the user put `参考盈利 CNY` into `财产转让所得`, explain that it double-counts dividends.
4. Tell them to use the split values:
   - `境外财产转让所得应纳税所得额`
   - `境外利息、股息、红利所得应纳税所得额`
5. Mention that final treatment of losses, foreign tax credits, historical exchange rates, and deductions should be confirmed against current official tax guidance.

## Loss Handling

The report keeps negative realized P/L visible in analysis views. In `报税填表参考`, negative realized CNY is displayed as `0.00` for direct-field convenience, because many filing UIs do not accept negative tax amounts. If the user needs loss carryover, offset treatment, or a formal negative declaration, verify the current official rule before advising.
