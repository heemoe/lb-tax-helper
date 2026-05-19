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

### 使用教程

1. 克隆仓库并进入项目目录：

```bash
git clone https://github.com/heemoe/lb-tax-helper.git
cd lb-tax-helper
```

2. 新建一个本地文件夹，名字必须是 `monthly-statements`：

```bash
mkdir -p monthly-statements
```

3. 把所有需要统计的长桥月结单 PDF 文件放进 `monthly-statements/`。

示例目录结构：

```text
lb-tax-helper/
├── monthly-statements/
│   ├── statement-monthly-202401-xxxx.pdf
│   ├── statement-monthly-202402-xxxx.pdf
│   └── statement-monthly-202403-xxxx.pdf
├── skills/
├── src/
└── README.md
```

`monthly-statements/` 已经写入 `.gitignore`，不会被提交到 GitHub。请不要把真实 PDF、生成的 HTML、账号、地址或密码发给别人。

4. 运行 Skill 包里的脚本生成 HTML：

```bash
python skills/longbridge-tax-skill/scripts/build_longbridge_tax_report.py \
  --input monthly-statements \
  --output output/report.html \
  --password <your-pdf-password>
```

如果 PDF 可能有多个密码，重复传入 `--password`：

```bash
python skills/longbridge-tax-skill/scripts/build_longbridge_tax_report.py \
  --input monthly-statements \
  --output output/report.html \
  --password <password-1> \
  --password <password-2>
```

也可以只生成某一年：

```bash
python skills/longbridge-tax-skill/scripts/build_longbridge_tax_report.py \
  --input monthly-statements \
  --output output/report-2024.html \
  --password <your-pdf-password> \
  --year 2024
```

5. 用浏览器打开生成结果：

```text
output/report.html
```

优先查看 HTML 顶部的 `报税填表参考`。其中：

- `境外财产转让所得应纳税所得额` 对应股票/期权卖出的已实现盈亏折 CNY。
- `境外利息、股息、红利所得应纳税所得额` 对应股息折 CNY。
- `参考盈利` 只是分析口径，不要直接填进某一个税表项目。

这个 Skill 的重点是让 Codex 按固定流程本地解析长桥月结单，并优先读取 HTML 中的 `报税填表参考` 字段。分享仓库前不要加入任何真实 PDF、生成报表或个人密码。
