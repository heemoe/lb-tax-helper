# lb-tax-helper

本地长桥月结单 PDF 报税统计工具。它会解锁 `monthly-statements/` 中的 PDF，解析交易、股息和现金流水，按 FIFO 生成一个静态 HTML 报税草稿。

```bash
uv run lb-tax-helper build \
  --input monthly-statements \
  --output output/report.html \
  --password <your-pdf-password>
```

PDF 密码不会写在代码里。你可以重复传入多个候选密码：

```bash
uv run lb-tax-helper build \
  --password <password-1> \
  --password <password-2>
```

也可以用环境变量传入逗号分隔的候选密码：

```bash
LB_TAX_HELPER_PASSWORDS="<password-1>,<password-2>" \
  uv run lb-tax-helper build --input monthly-statements --output output/report.html
```

默认 HKD/CNY 参考汇率：`0.87318`，即 `1 HKD = 0.87318 CNY`。

注意：这不是税务法律意见。HTML 里标红的未匹配期初仓位不会被静默计入完整年度收益。

## 长桥月结单报税Skill

本仓库包含可分享的 Codex Skill：

```text
skills/longbridge-tax-skill/
```

使用方式：

```bash
python skills/longbridge-tax-skill/scripts/build_longbridge_tax_report.py \
  --input monthly-statements \
  --output output/report.html \
  --password <your-pdf-password>
```

这个 Skill 的重点是让 Codex 按固定流程本地解析长桥月结单，并优先读取 HTML 中的 `报税填表参考` 字段。分享仓库前不要加入任何真实 PDF、生成报表或个人密码。
