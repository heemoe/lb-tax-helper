from __future__ import annotations

import argparse
import os
from pathlib import Path

from .report import DEFAULT_HKD_CNY_RATE, DEFAULT_PASSWORDS, build_report, render_html_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lb-tax-helper")
    subparsers = parser.add_subparsers(dest="command", required=True)

    build = subparsers.add_parser("build", help="Build a static HTML tax report from monthly statement PDFs.")
    build.add_argument("--input", type=Path, default=Path("monthly-statements"), help="Directory containing statement PDFs.")
    build.add_argument("--output", type=Path, default=Path("output/report.html"), help="HTML report output path.")
    build.add_argument("--password", action="append", default=None, help="PDF password candidate. Can be passed multiple times.")
    build.add_argument("--hkd-cny-rate", default=str(DEFAULT_HKD_CNY_RATE), help="Reference CNY amount for 1 HKD.")
    build.add_argument("--year", action="append", default=None, help="Limit report to one year. Can be passed multiple times.")

    args = parser.parse_args(argv)
    if args.command == "build":
        passwords = args.password or _passwords_from_env() or DEFAULT_PASSWORDS
        report = build_report(
            input_dir=args.input,
            passwords=passwords,
            hkd_cny_rate=args.hkd_cny_rate,
            years=set(args.year) if args.year else None,
        )
        html = render_html_report(report)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(html, encoding="utf-8")
        print(f"Wrote {args.output}")
        return 1 if report.read_errors else 0
    return 0


def _passwords_from_env() -> list[str]:
    raw = os.environ.get("LB_TAX_HELPER_PASSWORDS", "")
    return [item.strip() for item in raw.split(",") if item.strip()]


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
