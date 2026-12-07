"""시트 그리드(행/열 2차원 리스트) -> 구조화 결과. 파일 I/O 및 DB 의존성 없음.

지원 레이아웃 (헤더 기반, 열 순서 무관):
- 포트폴리오 블록: 헤더 행(`자산군`, `종목명`, `계좌`, `세팅비중`, `월투자금`, `수량`, `투자금`, `현재가`)
  → 데이터 행 → `sum` 행(`월투자금` 열 = 포트폴리오 월투자금). 블록 직전의 단일 셀 `...포트폴리오` 행은 블록명.
- 하단 월별 이력: 헤더 행(`월투자금`, `총잔고`, 선택 `누적투자원금`) + (`연월` 또는 `연`/`월`) 행들.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.domain.portfolio_calculator import (
    HUNDRED, compute_initial_sub_weights, parse_sheet_decimal, validate_weights_sum_100,
)

Q4 = Decimal("0.0001")
Q8 = Decimal("0.00000001")
Q2 = Decimal("0.01")

KNOWN_NAMES: dict[str, tuple[str, str, str, str | None]] = {
    # name -> (ticker, market_type, currency, sub_exchange)
    "삼성전자": ("005930", "KRX_EQUITY", "KRW", None),
    "krx금현물": ("KRX_GOLD_1G", "KRX_GOLD", "KRW", None),
    "금현물": ("KRX_GOLD_1G", "KRX_GOLD", "KRW", None),
    "rp": ("CASH_RP", "FIXED_CASH", "KRW", None),
    "비트코인": ("KRW-BTC", "UPBIT_CRYPTO", "KRW", None),
    "btc": ("KRW-BTC", "UPBIT_CRYPTO", "KRW", None),
    "이더리움": ("KRW-ETH", "UPBIT_CRYPTO", "KRW", None),
    "eth": ("KRW-ETH", "UPBIT_CRYPTO", "KRW", None),
    "마이크로소프트": ("MSFT", "US_EQUITY", "USD", "NASDAQ"),
    "msft": ("MSFT", "US_EQUITY", "USD", "NASDAQ"),
    "엔비디아": ("NVDA", "US_EQUITY", "USD", "NASDAQ"),
    "nvda": ("NVDA", "US_EQUITY", "USD", "NASDAQ"),
}

_GF_RE = re.compile(r'googlefinance\(\s*"+([^"]+)"+', re.IGNORECASE)
_PERIOD_RE = re.compile(r"(\d{4})\D{1,3}(\d{1,2})")


@dataclass
class ParsedHolding:
    row: int
    name: str
    account_name: str
    ticker: str
    market_type: str
    currency: str
    sub_exchange: str | None
    quantity: Decimal
    invested_amount_krw: Decimal
    current_price: Decimal | None
    sub_target_weight_pct: Decimal = Decimal("0.00")


@dataclass
class ParsedAssetClass:
    name: str
    target_weight_pct: Decimal | None = None
    first_row: int = 0
    holdings: list[ParsedHolding] = field(default_factory=list)


@dataclass
class ParsedPortfolio:
    name: str
    monthly_budget_krw: Decimal = Decimal("0")
    asset_classes: list[ParsedAssetClass] = field(default_factory=list)


@dataclass
class ParsedAccount:
    name: str
    institution_name: str
    account_type: str


@dataclass
class ParsedSnapshot:
    row: int
    year_month: str
    monthly_contribution_krw: Decimal
    cumulative_principal_krw: Decimal
    total_eval_krw: Decimal


@dataclass
class SheetParseResult:
    portfolios: list[ParsedPortfolio] = field(default_factory=list)
    accounts: list[ParsedAccount] = field(default_factory=list)
    snapshots: list[ParsedSnapshot] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)


def _s(v: Any) -> str:
    return "" if v is None else str(v).strip()


def mask_account_numbers(text: str) -> str:
    """4자리 이상 숫자열(계좌번호)을 `****` 로 마스킹."""
    return re.sub(r"\d{4,}(?:[-\s]\d+)*", "****", text)


def infer_account(raw: str) -> ParsedAccount:
    masked = mask_account_numbers(raw).strip()
    upper = raw.upper()
    if "업비트" in raw or "UPBIT" in upper:
        atype, inst = "CRYPTO", "업비트"
    elif "금현물" in raw:
        atype, inst = "GOLD_SPOT", "시트 이관"
    elif "연금" in raw:
        atype, inst = "PENSION", "시트 이관"
    elif "ISA" in upper:
        atype, inst = "ISA", "시트 이관"
    elif "CMA" in upper:
        atype, inst = "CMA", "시트 이관"
    else:
        atype, inst = "BROKERAGE", "시트 이관"
    return ParsedAccount(name=masked[:100] or "미지정 계좌", institution_name=inst, account_type=atype)


def map_ticker(name: str, formula: str, account_type: str) -> tuple[str, str, str, str | None, bool]:
    """(ticker, market_type, currency, sub_exchange, confident)"""
    m = _GF_RE.search(formula or "")
    if m:
        src = m.group(1)
        if ":" not in src:
            return src.strip().upper(), "US_EQUITY", "USD", None, True
        prefix, _, code = src.partition(":")
        p = prefix.strip().upper()
        code = code.strip()
        if p in ("KRX", "KOSDAQ", "KOSPI"):
            return code, "KRX_EQUITY", "KRW", None, True
        if p == "CURRENCY":
            sym = code.upper().replace("KRW", "")
            return f"KRW-{sym}", "UPBIT_CRYPTO", "KRW", None, True
        return code.upper(), "US_EQUITY", "USD", p if p in ("NASDAQ", "NYSE", "AMEX") else None, True
    known = KNOWN_NAMES.get(re.sub(r"\(.*?\)", "", name).strip().lower())
    if known:
        return (*known, True)
    if account_type == "CRYPTO":
        return name.upper(), "UPBIT_CRYPTO", "KRW", None, False
    if re.fullmatch(r"\d{6}", name):
        return name, "KRX_EQUITY", "KRW", None, True
    if re.fullmatch(r"[A-Z]{1,5}", name):
        return name, "US_EQUITY", "USD", "NASDAQ", False
    return name, "KRX_EQUITY", "KRW", None, False


_HEADER_ALIASES = {
    "asset": ("자산군",),
    "account": ("계좌",),
    "weight": ("세팅비중", "세팅 비중"),
    "budget": ("월투자금", "월 투자금"),
    "name": ("종목명", "종목"),
    "qty": ("수량", "보유수량"),
    "invested": ("투자금", "매입금액", "투자원금"),
    "price": ("현재가",),
}


def _header_map(cells: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for idx, c in enumerate(cells):
        key = c.replace(" ", "")
        for field_name, aliases in _HEADER_ALIASES.items():
            if field_name in out:
                continue
            if any(key == a.replace(" ", "") for a in aliases):
                out[field_name] = idx
    return out


def parse_sheet_grid(
    grid: list[list[Any]], formulas: list[list[Any]] | None = None
) -> SheetParseResult:
    """grid: 표시값 2차원 배열(행 1부터 보고). formulas: 같은 크기의 수식 문자열 배열(선택)."""
    res = SheetParseResult()
    accounts: dict[str, ParsedAccount] = {}
    cols: dict[str, int] | None = None
    block: ParsedPortfolio | None = None
    classes: dict[str, ParsedAssetClass] = {}
    cur_class: ParsedAssetClass | None = None
    pending_name: str | None = None
    history_cols: dict[str, int] | None = None
    history_year: str | None = None
    running_principal = Decimal("0")
    block_no = 0

    def err(row: int, column: str, message: str) -> None:
        res.errors.append({"row": row, "column": column, "message": message})

    def num(row: int, column: str, cell: Any, *, nonneg: bool = False) -> Decimal | None:
        try:
            d = parse_sheet_decimal(cell)
        except ValueError:
            err(row, column, f"숫자 형식 오류: {cell!r}")
            return None
        if nonneg and d < 0:
            err(row, column, f"음수는 허용되지 않습니다: {cell!r}")
            return None
        return d

    def close_block(has_sum: bool) -> None:
        nonlocal block, classes, cur_class
        if block is None:
            return
        if not has_sum:
            res.warnings.append(f"'{block.name}' 블록에 sum 행이 없어 월투자금을 0 으로 처리했습니다.")
        block.asset_classes = list(classes.values())
        for ac in block.asset_classes:
            if ac.target_weight_pct is None:
                err(ac.first_row, "세팅비중", f"자산군 '{ac.name}' 의 세팅비중이 없습니다.")
                ac.target_weight_pct = Decimal("0.00")
            weights = compute_initial_sub_weights([h.invested_amount_krw for h in ac.holdings])
            for h, w in zip(ac.holdings, weights):
                h.sub_target_weight_pct = w
        if block.asset_classes:
            chk = validate_weights_sum_100([a.target_weight_pct for a in block.asset_classes])
            if not chk.is_valid:
                err(
                    block.asset_classes[0].first_row, "세팅비중",
                    f"'{block.name}' 자산군 세팅비중 합계가 100.00 이 아닙니다 (합계 {chk.total}, 차이 {chk.diff}).",
                )
        res.portfolios.append(block)
        block, classes, cur_class = None, {}, None

    for ridx, raw_row in enumerate(grid):
        rno = ridx + 1
        cells = [_s(c) for c in raw_row]
        if not any(cells):
            continue
        lowered = [c.replace(" ", "") for c in cells]

        # 포트폴리오 블록 헤더
        if "자산군" in lowered and ("종목명" in lowered or "종목" in lowered):
            if block is not None:
                close_block(False)
            cols = _header_map(cells)
            history_cols = None
            block_no += 1
            default = "메인 포트폴리오" if block_no == 1 else (
                "연금저축 포트폴리오" if block_no == 2 else f"포트폴리오 {block_no}"
            )
            block = ParsedPortfolio(name=pending_name or default)
            pending_name = None
            continue

        # 하단 월별 이력 헤더
        if "월투자금" in lowered and "총잔고" in lowered and "자산군" not in lowered:
            if block is not None:
                close_block(False)
            history_cols = {}
            for i, c in enumerate(lowered):
                if c == "월투자금":
                    history_cols["contrib"] = i
                elif c == "총잔고":
                    history_cols["eval"] = i
                elif c in ("누적투자원금", "누적원금", "누적투자금", "투자원금"):
                    history_cols["principal"] = i
                elif c in ("연월", "년월", "기간"):
                    history_cols["period"] = i
                elif c in ("연", "년"):
                    history_cols["year"] = i
                elif c == "월":
                    history_cols["month"] = i
            running_principal = Decimal("0")
            history_year = None
            cols = None
            continue

        if history_cols is not None:
            hc = history_cols
            contrib_cell = cells[hc["contrib"]] if hc["contrib"] < len(cells) else ""
            eval_cell = cells[hc["eval"]] if hc["eval"] < len(cells) else ""
            period = None
            if "period" in hc and hc["period"] < len(cells):
                m = _PERIOD_RE.search(cells[hc["period"]])
                if m:
                    period = (m.group(1), int(m.group(2)))
            else:
                if "year" in hc and hc["year"] < len(cells):
                    ym = re.search(r"\d{4}", cells[hc["year"]])
                    if ym:
                        history_year = ym.group(0)
                if "month" in hc and hc["month"] < len(cells):
                    mm = re.search(r"\d{1,2}", cells[hc["month"]])
                    if history_year and mm:
                        period = (history_year, int(mm.group(0)))
                if period is None:
                    # 단일 셀 'YYYY-MM' 또는 헤더 없는 [연, 월] 인접 셀 허용
                    prefix_cells = cells[: min(hc["contrib"], 4)]
                    for c in prefix_cells:
                        m = _PERIOD_RE.search(c)
                        if m:
                            period = (m.group(1), int(m.group(2)))
                            history_year = m.group(1)
                            break
                    if period is None:
                        found_month: int | None = None
                        for c in prefix_cells:
                            ym2 = re.search(r"(?:19|20)\d{2}", c)
                            if ym2:
                                history_year = ym2.group(0)
                                continue
                            mm2 = re.fullmatch(r"(\d{1,2})\s*월?", c)
                            if mm2:
                                found_month = int(mm2.group(1))
                        if history_year and found_month is not None:
                            period = (history_year, found_month)
            if period is None or not (1 <= period[1] <= 12):
                continue
            if not contrib_cell and not eval_cell:
                continue  # 숫자가 기입된 월까지만
            contrib = num(rno, "월투자금", contrib_cell) if contrib_cell else Decimal("0")
            total_eval = num(rno, "총잔고", eval_cell) if eval_cell else Decimal("0")
            if contrib is None or total_eval is None:
                continue
            if "principal" in hc and hc["principal"] < len(cells) and cells[hc["principal"]]:
                principal = num(rno, "누적투자원금", cells[hc["principal"]])
                if principal is None:
                    continue
                running_principal = principal
            else:
                running_principal += contrib
            res.snapshots.append(
                ParsedSnapshot(
                    row=rno,
                    year_month=f"{period[0]}-{period[1]:02d}",
                    monthly_contribution_krw=contrib.quantize(Q4, ROUND_HALF_UP),
                    cumulative_principal_krw=running_principal.quantize(Q4, ROUND_HALF_UP),
                    total_eval_krw=total_eval.quantize(Q4, ROUND_HALF_UP),
                )
            )
            continue

        if block is None:
            non_empty = [c for c in cells if c]
            if len(non_empty) == 1 and "포트폴리오" in non_empty[0]:
                pending_name = non_empty[0]
                continue
            # sum 행 직후 헤더 반복 없이 바로 이어지는 2번째 포트폴리오 블록 허용
            if cols is not None:
                ai = cols.get("asset")
                ni = cols.get("name")
                has_asset = ai is not None and ai < len(cells) and bool(cells[ai])
                has_name = ni is not None and ni < len(cells) and bool(cells[ni])
                if has_asset and (has_name or not any(c.lower() == "sum" for c in cells)):
                    block_no += 1
                    default = "메인 포트폴리오" if block_no == 1 else (
                        "연금저축 포트폴리오" if block_no == 2 else f"포트폴리오 {block_no}"
                    )
                    block = ParsedPortfolio(name=pending_name or default)
                    pending_name = None
                else:
                    continue
            else:
                continue

        def cell(key: str) -> str:
            i = cols.get(key)  # type: ignore[union-attr]
            return cells[i] if i is not None and i < len(cells) else ""

        # sum 행
        if any(c.lower() == "sum" for c in cells):
            budget = num(rno, "월투자금", cell("budget"), nonneg=True) if cell("budget") else Decimal("0")
            block.monthly_budget_krw = (budget or Decimal("0")).quantize(Q4, ROUND_HALF_UP)
            close_block(True)
            continue

        asset_name = cell("asset")
        if asset_name:
            cur_class = classes.get(asset_name)
            if cur_class is None:
                cur_class = ParsedAssetClass(name=asset_name, first_row=rno)
                classes[asset_name] = cur_class
        if cur_class is None:
            err(rno, "자산군", "자산군명이 없는 행입니다.")
            continue

        weight_cell = cell("weight")
        item_name = cell("name")
        is_summary = item_name == "" or item_name.endswith("합계")
        if weight_cell:
            w = num(rno, "세팅비중", weight_cell, nonneg=True)
            if w is not None:
                if w > HUNDRED:
                    err(rno, "세팅비중", "세팅비중은 100 이하여야 합니다.")
                elif is_summary or cur_class.target_weight_pct is None:
                    cur_class.target_weight_pct = w.quantize(Q2, ROUND_HALF_UP)
        if is_summary:
            continue

        qty = num(rno, "수량", cell("qty"), nonneg=True) if cell("qty") else Decimal("0")
        invested = num(rno, "투자금", cell("invested"), nonneg=True) if cell("invested") else Decimal("0")
        price = num(rno, "현재가", cell("price")) if cell("price") else None
        if qty is None or invested is None:
            continue
        acc_raw = cell("account") or "미지정 계좌"
        acc = infer_account(acc_raw)
        accounts.setdefault(acc.name, acc)
        formula = ""
        if formulas is not None and ridx < len(formulas):
            pi = cols.get("price")
            if pi is not None and pi < len(formulas[ridx]):
                formula = _s(formulas[ridx][pi])
        ticker, market, currency, sub_ex, confident = map_ticker(item_name, formula, acc.account_type)
        if not confident:
            res.warnings.append(
                f"행 {rno}: '{item_name}' 의 티커를 확정하지 못해 '{ticker}' ({market}) 로 임시 매핑했습니다. 이관 후 보정하세요."
            )
        cur_class.holdings.append(
            ParsedHolding(
                row=rno, name=item_name[:150], account_name=acc.name, ticker=ticker[:50],
                market_type=market, currency=currency, sub_exchange=sub_ex,
                quantity=qty.quantize(Q8, ROUND_HALF_UP),
                invested_amount_krw=invested.quantize(Q4, ROUND_HALF_UP),
                current_price=price.quantize(Q4, ROUND_HALF_UP) if price is not None else None,
            )
        )

    if block is not None:
        close_block(False)
    if not res.portfolios:
        res.errors.append({"row": 0, "column": "-", "message": "포트폴리오 블록(자산군/종목명 헤더)을 찾을 수 없습니다."})
    res.accounts = list(accounts.values())
    return res
