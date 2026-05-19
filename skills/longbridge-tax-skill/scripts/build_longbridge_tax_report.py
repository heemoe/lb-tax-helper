#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a Longbridge monthly statement tax report.")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Path to the lb-tax-helper repository.")
    parser.add_argument("--input", default="monthly-statements", help="Directory containing statement PDFs.")
    parser.add_argument("--output", default="output/report.html", help="Output HTML path.")
    parser.add_argument("--password", action="append", default=None, help="PDF password candidate; repeatable.")
    parser.add_argument("--hkd-cny-rate", default=None, help="Reference CNY amount for 1 HKD.")
    parser.add_argument("--year", action="append", default=None, help="Tax year to include; repeatable.")
    args = parser.parse_args()

    repo = find_repo(args.repo.resolve())
    command = [
        "uv",
        "run",
        "lb-tax-helper",
        "build",
        "--input",
        args.input,
        "--output",
        args.output,
    ]
    for password in args.password or []:
        command.extend(["--password", password])
    if args.hkd_cny_rate:
        command.extend(["--hkd-cny-rate", args.hkd_cny_rate])
    for year in args.year or []:
        command.extend(["--year", year])

    return subprocess.call(command, cwd=repo)


def find_repo(start: Path) -> Path:
    for candidate in [start, *start.parents]:
        if (candidate / "pyproject.toml").is_file() and (candidate / "src" / "lb_tax_helper").is_dir():
            return candidate
    raise SystemExit(
        "Cannot find lb-tax-helper repo. Run from the repository root or pass --repo /path/to/lb-tax-helper."
    )


if __name__ == "__main__":
    sys.exit(main())
