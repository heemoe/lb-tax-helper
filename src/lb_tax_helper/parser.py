from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .models import CashFlow, Statement, Trade

DATE = r"\d{4}\.\d{2}\.\d{2}"
TRADE_START_RE = re.compile(
    rf"^(?P<trade>{DATE})\s+(?P<settle>{DATE})\s+(?P<order>OS\d+)\s+(?P<side>买入|卖出)\s*(?P<rest>.*)$"
)
CASH_START_RE = re.compile(rf"^(?P<date>{DATE})\s+(?P<rest>.+)$")
MONTH_IN_TEXT_RE = re.compile(r"(?P<year>20\d{2})[.-](?P<month>\d{2})(?![.-]\d{2})")
MONTH_IN_FILE_RE = re.compile(r"(20\d{2})(\d{2})")
NUM = r"-?[\d,]+(?:\.\d+)?"
TRADE_NUMERIC_TAIL_RE = re.compile(
    rf"(?P<name>.*?)\s*(?P<qty>{NUM})\s+(?P<avg>{NUM})\s+(?P<gross>{NUM})\s+(?P<net>{NUM})\s*$"
)
AMOUNT_RE = re.compile(NUM)
PAGE_MARK_RE = re.compile(r"^\[\[PAGE:(\d+)]]$")
NOISE_PREFIXES = (
    "下单时间",
    "成交时间",
    "佣金",
    "平台费",
    "印花税",
    "交收费",
    "交易征费",
    "交易费",
    "会财局",
    "证券交易委员会费",
    "交易活动收费",
    "期权清算费",
    "期权监管费",
    "期权交收费",
    "交易所费用",
    "其他交易费用",
    "综合审计跟踪费用",
)


def normalize_pdf_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\x00", " ").replace("\x01", " ")
    text = text.replace("买 /卖", "买/卖")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"(?<=\d)\.\s+(?=\d)", ".", text)
    return "\n".join(line.strip() for line in text.splitlines())


def parse_statement_text(source_file: str, text: str) -> Statement:
    normalized = normalize_pdf_text(text)
    lines_with_pages = _lines_with_pages(normalized)
    month = _extract_month(source_file, normalized)
    statement = Statement(source_file=source_file, month=month)
    statement.usd_hkd_rate = _extract_usd_hkd_rate(normalized)
    statement.trades = _parse_trades(lines_with_pages, source_file, month)
    statement.cash_flows = _parse_cash_flows(lines_with_pages, source_file, month)
    return statement


def _lines_with_pages(text: str) -> list[tuple[int, str]]:
    current_page = 1
    result: list[tuple[int, str]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        page_match = PAGE_MARK_RE.match(line)
        if page_match:
            current_page = int(page_match.group(1))
            continue
        result.append((current_page, line))
    return result


def _extract_month(source_file: str, text: str) -> str:
    file_match = MONTH_IN_FILE_RE.search(Path(source_file).name)
    if file_match:
        return f"{file_match.group(1)}-{file_match.group(2)}"
    text_match = MONTH_IN_TEXT_RE.search(text)
    if text_match:
        return f"{text_match.group('year')}-{text_match.group('month')}"
    return "unknown"


def _parse_trades(lines_with_pages: list[tuple[int, str]], source_file: str, month: str) -> list[Trade]:
    starts: list[tuple[int, int, re.Match[str]]] = []
    for index, (page, line) in enumerate(lines_with_pages):
        match = TRADE_START_RE.match(line)
        if match:
            starts.append((index, page, match))

    trades: list[Trade] = []
    for pos, (start_index, page, match) in enumerate(starts):
        end_index = starts[pos + 1][0] if pos + 1 < len(starts) else len(lines_with_pages)
        block = [line for _, line in lines_with_pages[start_index:end_index]]
        trade = _parse_trade_block(source_file, month, page, match, block)
        if trade is not None:
            trades.append(trade)
    return trades


def _parse_trade_block(
    source_file: str,
    month: str,
    page: int,
    match: re.Match[str],
    block: list[str],
) -> Trade | None:
    side = "BUY" if match.group("side") == "买入" else "SELL"
    rest = match.group("rest").strip()
    name_parts: list[str] = []
    numeric_match: re.Match[str] | None = None

    candidates = [rest, *block[1:]]
    for candidate in candidates:
        line = candidate.strip()
        if not line:
            continue
        if line.startswith(NOISE_PREFIXES):
            break
        line = _normalize_split_trade_numbers(line)
        numeric_match = TRADE_NUMERIC_TAIL_RE.match(line)
        if numeric_match:
            inline_name = numeric_match.group("name").strip()
            if inline_name:
                name_parts.append(inline_name)
            break
        if not _is_trade_detail_noise(line):
            name_parts.append(line)

    if numeric_match is None:
        return None

    quantity = _to_decimal(numeric_match.group("qty"))
    average_price = _to_decimal(numeric_match.group("avg"))
    gross_amount = _to_decimal(numeric_match.group("gross"))
    net_amount = _to_decimal(numeric_match.group("net"))
    raw_name = " ".join(part for part in name_parts if part).strip()
    name = _clean_instrument_name(raw_name)
    symbol = _canonical_symbol(name)
    currency = _infer_trade_currency(block, symbol, name)

    return Trade(
        month=month,
        trade_date=_date(match.group("trade")),
        settlement_date=_date(match.group("settle")),
        order_id=match.group("order"),
        side=side,
        symbol=symbol,
        name=name or symbol,
        quantity=quantity,
        average_price=average_price,
        gross_amount=gross_amount,
        net_amount=net_amount,
        currency=currency,
        source_file=source_file,
        page=page,
        raw_text="\n".join(block[:12]),
    )


def _is_trade_detail_noise(line: str) -> bool:
    if line.startswith(NOISE_PREFIXES):
        return True
    if re.match(r"^\d{2}:\d{2}:\d{2}\s", line):
        return True
    if "Page " in line or line in {"交易明细", "股票交易明细", "期权交易明细"}:
        return True
    return False


def _clean_instrument_name(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip()
    name = name.replace(" - ", "-")
    return name


def _normalize_split_trade_numbers(line: str) -> str:
    return re.sub(
        rf"\b(?P<head>\d[\d,]*)\s+(?P<tail>\d{{1,3}}\.\d{{2}})(?=\s+{NUM}\s+{NUM}\s+{NUM}\s*$)",
        r"\g<head>\g<tail>",
        line,
    )


def _canonical_symbol(name: str) -> str:
    cleaned = name.strip()
    if not cleaned:
        return "UNKNOWN"
    if _looks_like_tsll(cleaned):
        return "TSLL"
    option_code = re.search(r"\b[A-Z]{1,6}\d{6}[CP]\d{6,}\b", cleaned)
    if option_code:
        return option_code.group(0)
    option_description = _option_description_code(cleaned)
    if option_description:
        return option_description
    first_token = cleaned.split()[0].strip(",")
    if re.fullmatch(r"[A-Z]{1,8}(?:\.[A-Z]{1,3})?", first_token):
        return first_token
    if re.fullmatch(r"[A-Z]{1,6}\d{6}", first_token) and len(cleaned.split()) > 1:
        return " ".join(cleaned.split()[:3])
    return cleaned


def _looks_like_tsll(name: str) -> bool:
    compact = re.sub(r"\s+", "", name).lower()
    return (
        name.startswith("TSLL")
        or "dailytslabull2xshares" in compact
        or "2xshares" in compact and "tsla" in compact and "bull" in compact
        or "2倍做多特斯拉" in compact
        or "2倍每日做多特斯拉" in compact
        or "特斯拉每日2倍做多" in compact
    )


def _option_description_code(name: str) -> str | None:
    match = re.search(
        r"\b(?P<root>[A-Z]{1,6})\s+(?P<expiry>\d{6})\s+(?P<strike>\d+(?:\.\d+)?)\s+(?P<kind>Call|Put)\b",
        name,
        re.IGNORECASE,
    )
    if not match:
        return None
    kind = "C" if match.group("kind").lower() == "call" else "P"
    strike = Decimal(match.group("strike"))
    strike_code = f"{int(strike * Decimal('1000')):06d}"
    return f"{match.group('root')}{match.group('expiry')}{kind}{strike_code}"


def _infer_trade_currency(block: list[str], symbol: str, name: str) -> str:
    joined = "\n".join(block)
    if "币种: 美元" in joined or "美国市场; 美元" in joined:
        return "USD"
    if "币种: 港元" in joined or "香港市场; 港元" in joined:
        return "HKD"
    if any(token in joined for token in ("证券交易委员会费", "交易活动收费", "期权清算费", "期权监管费", "期权交收费")):
        return "USD"
    if any(token in joined for token in ("印花税", "交易征费", "会财局交易征费")):
        return "HKD"
    if re.search(r"\b[A-Z]{1,8}(?:\.US)?\b", f"{symbol} {name}") or "Call" in name or "Put" in name:
        return "USD"
    return "HKD"


def _parse_cash_flows(lines_with_pages: list[tuple[int, str]], source_file: str, month: str) -> list[CashFlow]:
    flows: list[CashFlow] = []
    current_currency: str | None = None
    index = 0
    while index < len(lines_with_pages):
        page, line = lines_with_pages[index]
        currency = _currency_from_line(line)
        if currency:
            current_currency = currency
            index += 1
            continue

        match = CASH_START_RE.match(line)
        if not match or TRADE_START_RE.match(line) or not _is_cash_flow_line(line):
            index += 1
            continue

        block = [line]
        cursor = index + 1
        while cursor < len(lines_with_pages):
            _, next_line = lines_with_pages[cursor]
            if CASH_START_RE.match(next_line) or TRADE_START_RE.match(next_line):
                break
            if _is_statement_footer_line(next_line):
                break
            if _currency_from_line(next_line) or next_line.startswith(("汇总", "责任说明", "01.", "02.")):
                break
            if next_line:
                block.append(next_line)
            cursor += 1

        joined = " ".join(block)
        kind = _cash_flow_kind(joined)
        amount = _cash_flow_amount(kind, block)
        if kind and amount is not None:
            flow_currency = current_currency or _infer_cash_currency(joined)
            flows.append(
                CashFlow(
                    month=month,
                    date=_date(match.group("date")),
                    kind=kind,
                    currency=flow_currency,
                    amount=amount,
                    memo=re.sub(rf"^{DATE}\s+", "", joined).strip(),
                    source_file=source_file,
                    page=page,
                )
            )
        index = max(cursor, index + 1)
    return flows


def _is_statement_footer_line(line: str) -> bool:
    return (
        " Page " in line
        or "综合账户月结单" in line
        or "综合账戶月结单" in line
        or re.fullmatch(r"\d{4}\.\d{2}(?:\.\d{2})?", line) is not None
    )


def _is_cash_flow_line(line: str) -> bool:
    return any(
        token in line
        for token in (
            "现金分红",
            "Withholding",
            "公司行动其他费用",
            "贷款利息",
            "货币兑换",
            "现金取款",
            "现金存款",
        )
    )


def _cash_flow_kind(text: str) -> str | None:
    if "现金分红" in text:
        return "DIVIDEND"
    if "Withholding" in text or "公司行动其他费用" in text:
        return "WITHHOLDING_TAX"
    if "贷款利息" in text or "融资利息" in text:
        return "INTEREST"
    if "货币兑换" in text:
        return "FX"
    if "现金取款" in text:
        return "WITHDRAWAL"
    if "现金存款" in text:
        return "DEPOSIT"
    return None


def _currency_from_line(line: str) -> str | None:
    if "币种:" in line or line.startswith("币种 "):
        if "美元" in line:
            return "USD"
        if "港元" in line:
            return "HKD"
    return None


def _infer_cash_currency(text: str) -> str:
    if "USD" in text or ".US" in text:
        return "USD"
    if "HKD" in text or "港元" in text:
        return "HKD"
    return "USD"


def _cash_flow_amount(kind: str | None, block: list[str]) -> Decimal | None:
    if kind is None or not block:
        return None
    if kind in {"DIVIDEND", "WITHHOLDING_TAX"}:
        return _last_decimal(" ".join(block))
    return _last_decimal(block[0])


def _extract_usd_hkd_rate(text: str) -> Decimal | None:
    rates: list[Decimal] = []
    for line in text.splitlines():
        if "USD 换汇至 HKD @" in line:
            match = re.search(r"@\s*([\d.]+)", line)
            if match:
                rates.append(_to_decimal(match.group(1)))
        if line.startswith("美元 "):
            for number in AMOUNT_RE.findall(line):
                value = _to_decimal(number)
                if Decimal("6") <= value <= Decimal("9"):
                    rates.append(value)
    return rates[-1] if rates else None


def _last_decimal(text: str) -> Decimal | None:
    matches = AMOUNT_RE.findall(text)
    if not matches:
        return None
    return _to_decimal(matches[-1])


def _to_decimal(value: str) -> Decimal:
    try:
        return Decimal(value.replace(",", ""))
    except InvalidOperation:
        return Decimal("0")


def _date(value: str) -> str:
    return value.replace(".", "-")
