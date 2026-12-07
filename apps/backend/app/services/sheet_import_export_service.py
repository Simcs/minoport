"""시트(CSV/XLSX) 2단계 이관: 미리보기 + 원자적 적재."""
from __future__ import annotations

import csv
import io
import os
import re
import zipfile
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.errors import AppError, unprocessable
from app.core.security import utcnow
from app.domain.portfolio_calculator import (
    compute_initial_sub_weights, validate_weights_sum_100,
)
from app.domain.sheet_parser import ParsedPortfolio, SheetParseResult, parse_sheet_grid
from app.models import (
    Account,
    AssetClass,
    BrokerCredential,
    Holding,
    MonthlySnapshot,
    Portfolio,
    TradeBatch,
    TradeOrderItem,
)
from app.repositories.account_repo import AccountRepo
from app.repositories.credential_repo import CredentialRepo
from app.repositories.holding_repo import HoldingRepo
from app.repositories.portfolio_repo import PortfolioRepo
from app.repositories.snapshot_repo import TOTAL_KEY, SnapshotRepo
from app.repositories.trade_repo import TradeRepo

MAX_BYTES = 10 * 1024 * 1024
Q4 = Decimal("0.0001")

STANDARD_ASSET_CLASS_ALIASES: dict[str, str] = {
    "현금": "현금",
    "현금성자산": "현금",
    "예수금": "현금",
    "cma": "현금",
    "채권": "채권",
    "국채": "채권",
    "금": "금",
    "금현물": "금",
    "krx금": "금",
    "krx금현물": "금",
    "kospi": "국내지수",
    "국내주식": "국내지수",
    "국내지수": "국내지수",
    "한국주식": "국내지수",
    "nasdaq": "해외지수",
    "s&p": "해외지수",
    "s&p500": "해외지수",
    "해외주식": "해외지수",
    "해외지수": "해외지수",
    "미국주식": "해외지수",
    "배당주": "배당주",
    "배당": "배당주",
    "배당/인컴": "배당주",
    "개별주": "개별주",
    "개별주식": "개별주",
    "암호화폐": "암호화폐",
    "코인": "암호화폐",
    "가상자산": "암호화폐",
}


def normalize_asset_class_name(name: str) -> str:
    key = name.strip().lower().replace(" ", "")
    return STANDARD_ASSET_CLASS_ALIASES.get(key, name.strip())


def _parse_error(message: str, errors: list[dict[str, Any]] | None = None) -> AppError:
    return AppError(
        message, code="SHEET_PARSE_ERROR", status_code=400, details={"errors": errors or []}
    )


def read_grid(data: bytes, filename: str) -> tuple[list[list[Any]], list[list[Any]] | None]:
    """파일 -> (표시값 그리드, 수식 그리드|None). 형식/크기 위반 시 SHEET_PARSE_ERROR."""
    if len(data) > MAX_BYTES:
        raise _parse_error("파일 크기는 10MB 이하여야 합니다.")
    name = (filename or "").lower()
    if name.endswith(".csv"):
        text = None
        for enc in ("utf-8-sig", "cp949", "euc-kr"):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise _parse_error("CSV 인코딩을 인식할 수 없습니다 (UTF-8/CP949/EUC-KR 지원).")
        return [list(r) for r in csv.reader(io.StringIO(text))], None
    if name.endswith(".xlsx"):
        from openpyxl import load_workbook

        try:
            wb_v = load_workbook(io.BytesIO(data), data_only=True)
            wb_f = load_workbook(io.BytesIO(data), data_only=False)
        except Exception:  # noqa: BLE001
            raise _parse_error("XLSX 파일을 읽을 수 없습니다 (손상되었거나 잘못된 형식).") from None
        ws_v, ws_f = wb_v.active, wb_f.active
        grid: list[list[Any]] = []
        formulas: list[list[Any]] = []
        for row_v, row_f in zip(ws_v.iter_rows(), ws_f.iter_rows()):
            g_row, f_row = [], []
            for cv, cf in zip(row_v, row_f):
                v = cv.value
                if isinstance(v, (int, float)) and not isinstance(v, bool) and "%" in (cv.number_format or ""):
                    v = f"{Decimal(repr(v)) * 100}%"
                g_row.append(v)
                f_row.append(cf.value if isinstance(cf.value, str) and cf.value.startswith("=") else None)
            grid.append(g_row)
            formulas.append(f_row)
        return grid, formulas
    raise _parse_error("허용되지 않는 파일 형식입니다 (.xlsx, .csv 만 지원).")


def _result_summary(res: SheetParseResult) -> dict[str, Any]:
    return {
        "portfolio_count": len(res.portfolios),
        "asset_class_count": sum(len(p.asset_classes) for p in res.portfolios),
        "holding_count": sum(len(a.holdings) for p in res.portfolios for a in p.asset_classes),
        "account_count": len(res.accounts),
        "snapshot_count": len(res.snapshots),
        "warning_count": len(res.warnings),
        "error_count": len(res.errors),
    }


class SheetImportExportService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.portfolio_repo = PortfolioRepo(db)
        self.account_repo = AccountRepo(db)
        self.holding_repo = HoldingRepo(db)
        self.snapshot_repo = SnapshotRepo(db)

    # ------------------------------------------------------------ preview
    def _archive_upload(self, data: bytes, filename: str, stage: str) -> None:
        if not data or os.environ.get("PYTEST_CURRENT_TEST"):
            return
        try:
            archive_dir = Path(os.environ.get("IMPORT_ARCHIVE_DIR", "data/imports"))
            archive_dir.mkdir(parents=True, exist_ok=True)
            safe_name = re.sub(r"[^\w.\-가-힣]", "_", Path(filename or "upload.bin").name)
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            (archive_dir / f"{ts}_{stage}_{safe_name}").write_bytes(data)
        except OSError:
            pass

    def parse(self, data: bytes, filename: str) -> SheetParseResult:
        grid, formulas = read_grid(data, filename)
        return parse_sheet_grid(grid, formulas)

    def preview_sheet_import(self, data: bytes, filename: str) -> tuple[SheetParseResult, dict[str, Any]]:
        self._archive_upload(data, filename, "preview")
        res = self.parse(data, filename)
        return res, _result_summary(res)

    # ------------------------------------------------------------ execute
    def execute_sheet_import(self, data: bytes, filename: str, mode: str) -> dict[str, Any]:
        if mode not in ("REPLACE", "UPSERT"):
            raise unprocessable("mode 는 REPLACE 또는 UPSERT 여야 합니다.", "INVALID_IMPORT_MODE")
        self._archive_upload(data, filename, f"execute_{mode.lower()}")
        res = self.parse(data, filename)
        if res.errors:
            raise _parse_error("시트 검증 오류가 있어 이관을 중단했습니다.", res.errors)
        try:
            summary = self._apply(res, mode)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        summary["warnings"] = res.warnings + summary.get("warnings", [])
        summary["mode"] = mode
        return summary

    def _apply(self, res: SheetParseResult, mode: str) -> dict[str, Any]:
        extra_warnings: list[str] = []
        counts = {"portfolios_created": 0, "portfolios_updated": 0, "holdings_created": 0,
                  "holdings_updated": 0, "accounts_created": 0, "snapshots_upserted": 0}

        if mode == "REPLACE":
            for p in self.portfolio_repo.list_all():
                self.portfolio_repo.delete(p)  # 매매 이력은 FK SET NULL 로 보존
            self.db.execute(delete(MonthlySnapshot).where(MonthlySnapshot.source == "SHEET_IMPORT"))
            self.db.flush()

        # 계좌 (기본 MANUAL, 기존 계좌는 유지)
        account_ids: dict[str, int] = {}
        for pa in res.accounts:
            acc = self.account_repo.get_by_name(pa.name)
            if acc is None:
                acc = self.account_repo.add(
                    Account(
                        name=pa.name, institution_name=pa.institution_name,
                        account_type=pa.account_type, sync_mode="MANUAL",
                    )
                )
                counts["accounts_created"] += 1
            account_ids[pa.name] = acc.id

        touched: list[Portfolio] = []
        for pp in res.portfolios:
            pf = self.portfolio_repo.get_by_name(pp.name)
            if pf is None:
                pf = self.portfolio_repo.add(Portfolio(name=pp.name))
                counts["portfolios_created"] += 1
            else:
                counts["portfolios_updated"] += 1
            self._apply_portfolio(pf, pp, account_ids, counts)
            touched.append(pf)

        # 최종 무결성 검증 (UPSERT 병합 결과 포함)
        for pf in touched:
            self.db.refresh(pf)
            acs = list(pf.asset_classes)
            if acs:
                chk = validate_weights_sum_100([a.target_weight_pct for a in acs])
                if not chk.is_valid:
                    raise unprocessable(
                        f"'{pf.name}' 자산군 세팅비중 합계가 100.00% 가 아닙니다 (현재 {chk.total}%).",
                        "WEIGHT_SUM_NOT_100",
                        {"total": str(chk.total), "diff": str(chk.diff)},
                    )

        # 월별 스냅샷 (TOTAL 스코프)
        for s in res.snapshots:
            existing = self.snapshot_repo.find(s.year_month, "TOTAL", TOTAL_KEY)
            if existing is not None and existing.source != "SHEET_IMPORT":
                extra_warnings.append(f"{s.year_month} 스냅샷은 {existing.source} 데이터가 있어 건너뛰었습니다.")
                continue
            profit = s.total_eval_krw - s.cumulative_principal_krw
            ret = (
                (profit / s.cumulative_principal_krw * 100).quantize(Decimal("0.0001"), ROUND_HALF_UP)
                if s.cumulative_principal_krw > 0
                else None
            )
            self.snapshot_repo.upsert(
                year_month=s.year_month, scope_type="TOTAL", portfolio_id=None, portfolio_key=TOTAL_KEY,
                monthly_contribution_krw=s.monthly_contribution_krw,
                cumulative_principal_krw=s.cumulative_principal_krw, total_eval_krw=s.total_eval_krw,
                profit_krw=profit, return_pct=ret, source="SHEET_IMPORT",
            )
            counts["snapshots_upserted"] += 1
        return {**counts, "warnings": extra_warnings}

    def _apply_portfolio(
        self, pf: Portfolio, pp: ParsedPortfolio, account_ids: dict[str, int], counts: dict[str, int]
    ) -> None:
        existing_classes = {a.name: a for a in self.db.scalars(
            select(AssetClass).where(AssetClass.portfolio_id == pf.id))}
        for ai, pac in enumerate(pp.asset_classes):
            norm_name = normalize_asset_class_name(pac.name)
            ac = existing_classes.get(norm_name)
            if ac is None:
                ac = AssetClass(portfolio_id=pf.id, name=norm_name, target_weight_pct=pac.target_weight_pct,
                                display_order=ai)
                self.db.add(ac)
                self.db.flush()
                existing_classes[norm_name] = ac
            else:
                ac.target_weight_pct = pac.target_weight_pct
            for hi, ph in enumerate(pac.holdings):
                aid = account_ids[ph.account_name]
                h = self.holding_repo.find_in_asset_class(ac.id, aid, ph.ticker)
                qty, inv = ph.quantity, ph.invested_amount_krw
                override = None
                if ph.market_type == "FIXED_CASH":
                    qty = qty if qty > 0 else Decimal(1)
                    override = ph.current_price if ph.current_price is not None else inv
                avg = (inv / qty).quantize(Q4, ROUND_HALF_UP) if qty > 0 else Decimal("0")
                if h is None:
                    h = Holding(
                        asset_class_id=ac.id, account_id=aid, name=ph.name, ticker=ph.ticker,
                        market_type=ph.market_type, currency=ph.currency,
                        sub_target_weight_pct=ph.sub_target_weight_pct, display_order=hi,
                    )
                    self.db.add(h)
                    counts["holdings_created"] += 1
                else:
                    counts["holdings_updated"] += 1
                h.name = ph.name
                h.sub_exchange = ph.sub_exchange
                h.quantity, h.invested_amount_krw, h.avg_buy_price_krw = qty, inv, avg
                h.manual_price_override = override
                h.sub_target_weight_pct = ph.sub_target_weight_pct
                h.is_active = True
                self.db.flush()
            # UPSERT 병합 후 세부 비중 합이 100 이 아니면 투자금 비례로 재산출
            self.db.refresh(ac)
            active = [h for h in ac.holdings if h.is_active]
            if active and not validate_weights_sum_100([h.sub_target_weight_pct for h in active]).is_valid:
                for h, w in zip(active, compute_initial_sub_weights([h.invested_amount_krw for h in active])):
                    h.sub_target_weight_pct = w
                self.db.flush()

    # ------------------------------------------------------------ backup export
    @staticmethod
    def _escape_csv_text(value: Any) -> str:
        text = "" if value is None else str(value)
        if text and text[0] in ("=", "+", "-", "@"):
            return f"'{text}"
        return text

    @staticmethod
    def _dec_str(value: Decimal | None) -> str | None:
        return None if value is None else str(value)

    def export_backup_json(self) -> dict[str, Any]:
        """비밀키(암호문/평문)·계좌번호 원문을 구조적으로 제외한 전체 JSON 백업 페이로드 생성."""
        portfolios = self.portfolio_repo.list_all()
        accounts = self.account_repo.list_all()
        credentials = CredentialRepo(self.db).list_all()
        batches = self.db.scalars(select(TradeBatch).order_by(TradeBatch.id)).all()
        items = self.db.scalars(select(TradeOrderItem).order_by(TradeOrderItem.id)).all()
        snapshots = self.snapshot_repo.list_all()

        items_by_batch: dict[int, list[TradeOrderItem]] = {}
        for it in items:
            items_by_batch.setdefault(it.batch_id, []).append(it)

        return {
            "schema_version": "1.0",
            "exported_at": utcnow().isoformat(),
            "portfolios": [
                {
                    "id": p.id,
                    "name": p.name,
                    "rebalance_month": p.rebalance_month,
                    "rebalance_day": p.rebalance_day,
                    "display_order": p.display_order,
                    "is_active": p.is_active,
                    "asset_classes": [
                        {
                            "id": ac.id,
                            "name": ac.name,
                            "target_weight_pct": str(ac.target_weight_pct),
                            "display_order": ac.display_order,
                            "holdings": [
                                {
                                    "id": h.id,
                                    "account_id": h.account_id,
                                    "name": h.name,
                                    "ticker": h.ticker,
                                    "market_type": h.market_type,
                                    "sub_exchange": h.sub_exchange,
                                    "currency": h.currency,
                                    "sub_target_weight_pct": str(h.sub_target_weight_pct),
                                    "quantity": str(h.quantity),
                                    "invested_amount_krw": str(h.invested_amount_krw),
                                    "avg_buy_price_krw": str(h.avg_buy_price_krw),
                                    "manual_price_override": self._dec_str(h.manual_price_override),
                                    "is_active": h.is_active,
                                }
                                for h in ac.holdings
                            ],
                        }
                        for ac in p.asset_classes
                    ],
                }
                for p in portfolios
            ],
            "accounts": [
                {
                    "id": a.id,
                    "name": a.name,
                    "institution_name": a.institution_name,
                    "account_type": a.account_type,
                    "sync_mode": a.sync_mode,
                    "credential_id": a.credential_id,
                    "account_number_masked": a.account_number_masked,
                    "cash_balance_krw": str(a.cash_balance_krw),
                    "cash_balance_usd": str(a.cash_balance_usd),
                    "is_active": a.is_active,
                }
                for a in accounts
            ],
            "credentials_metadata": [
                {
                    "id": c.id,
                    "provider": c.provider,
                    "label": c.label,
                    "masked_app_key": c.masked_app_key,
                    "last_verify_status": c.last_verify_status,
                }
                for c in credentials
            ],
            "trade_batches": [
                {
                    "id": b.id,
                    "portfolio_id": b.portfolio_id,
                    "portfolio_name_snapshot": b.portfolio_name_snapshot,
                    "batch_type": b.batch_type,
                    "allocation_mode": b.allocation_mode,
                    "execution_mode": b.execution_mode,
                    "status": b.status,
                    "deposit_amount_krw": str(b.deposit_amount_krw),
                    "usd_krw_rate_snapshot": str(b.usd_krw_rate_snapshot),
                    "created_at": b.created_at.isoformat() if b.created_at else None,
                    "executed_at": b.executed_at.isoformat() if b.executed_at else None,
                    "items": [
                        {
                            "id": it.id,
                            "holding_id": it.holding_id,
                            "account_id": it.account_id,
                            "account_name_snapshot": it.account_name_snapshot,
                            "asset_class_name_snapshot": it.asset_class_name_snapshot,
                            "holding_name_snapshot": it.holding_name_snapshot,
                            "ticker_snapshot": it.ticker_snapshot,
                            "channel": it.channel,
                            "side": it.side,
                            "price_type": it.price_type,
                            "requested_qty": str(it.requested_qty),
                            "requested_price_krw": str(it.requested_price_krw),
                            "requested_amount_krw": str(it.requested_amount_krw),
                            "executed_qty": str(it.executed_qty),
                            "executed_price_krw": self._dec_str(it.executed_price_krw),
                            "broker_order_id": it.broker_order_id,
                            "status": it.status,
                            "error_message": it.error_message,
                        }
                        for it in items_by_batch.get(b.id, [])
                    ],
                }
                for b in batches
            ],
            "monthly_snapshots": [
                {
                    "id": s.id,
                    "year_month": s.year_month,
                    "scope_type": s.scope_type,
                    "portfolio_id": s.portfolio_id,
                    "portfolio_key_snapshot": s.portfolio_key_snapshot,
                    "monthly_contribution_krw": str(s.monthly_contribution_krw),
                    "cumulative_principal_krw": str(s.cumulative_principal_krw),
                    "total_eval_krw": str(s.total_eval_krw),
                    "profit_krw": str(s.profit_krw),
                    "return_pct": self._dec_str(s.return_pct),
                    "source": s.source,
                    "captured_at": s.captured_at.isoformat() if s.captured_at else None,
                }
                for s in snapshots
            ],
        }

    def _build_holdings_csv(self) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "portfolio_name", "asset_class_name", "asset_target_weight_pct",
            "holding_name", "ticker", "market_type", "currency",
            "account_name", "sub_target_weight_pct", "quantity",
            "invested_amount_krw", "avg_buy_price_krw", "manual_price_override", "is_active",
        ])
        acc_map = {a.id: a.name for a in self.account_repo.list_all()}
        for p in self.portfolio_repo.list_all():
            for ac in p.asset_classes:
                for h in ac.holdings:
                    writer.writerow([
                        self._escape_csv_text(p.name),
                        self._escape_csv_text(ac.name),
                        str(ac.target_weight_pct),
                        self._escape_csv_text(h.name),
                        self._escape_csv_text(h.ticker),
                        h.market_type,
                        h.currency,
                        self._escape_csv_text(acc_map.get(h.account_id, "")),
                        str(h.sub_target_weight_pct),
                        str(h.quantity),
                        str(h.invested_amount_krw),
                        str(h.avg_buy_price_krw),
                        str(h.manual_price_override) if h.manual_price_override is not None else "",
                        str(h.is_active),
                    ])
        return buf.getvalue().encode("utf-8-sig")

    def _build_snapshots_csv(self) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "year_month", "scope_type", "portfolio_key",
            "monthly_contribution_krw", "cumulative_principal_krw",
            "total_eval_krw", "profit_krw", "return_pct", "source", "captured_at",
        ])
        for s in self.snapshot_repo.list_all():
            writer.writerow([
                s.year_month,
                s.scope_type,
                self._escape_csv_text(s.portfolio_key_snapshot),
                str(s.monthly_contribution_krw),
                str(s.cumulative_principal_krw),
                str(s.total_eval_krw),
                str(s.profit_krw),
                str(s.return_pct) if s.return_pct is not None else "",
                s.source,
                s.captured_at.isoformat() if s.captured_at else "",
            ])
        return buf.getvalue().encode("utf-8-sig")

    def _build_trades_csv(self) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "batch_id", "portfolio_name", "batch_type", "allocation_mode", "execution_mode",
            "batch_status", "deposit_amount_krw", "item_id", "account_name", "holding_name",
            "ticker", "channel", "side", "price_type", "requested_qty", "requested_price_krw",
            "requested_amount_krw", "executed_qty", "executed_price_krw", "status", "error_message",
        ])
        batches = {b.id: b for b in self.db.scalars(select(TradeBatch).order_by(TradeBatch.id)).all()}
        items = self.db.scalars(select(TradeOrderItem).order_by(TradeOrderItem.id)).all()
        for it in items:
            b = batches.get(it.batch_id)
            writer.writerow([
                str(it.batch_id),
                self._escape_csv_text(b.portfolio_name_snapshot if b else ""),
                b.batch_type if b else "",
                b.allocation_mode if b else "",
                b.execution_mode if b else "",
                b.status if b else "",
                str(b.deposit_amount_krw) if b else "",
                str(it.id),
                self._escape_csv_text(it.account_name_snapshot),
                self._escape_csv_text(it.holding_name_snapshot),
                self._escape_csv_text(it.ticker_snapshot),
                it.channel,
                it.side,
                it.price_type,
                str(it.requested_qty),
                str(it.requested_price_krw),
                str(it.requested_amount_krw),
                str(it.executed_qty),
                str(it.executed_price_krw) if it.executed_price_krw is not None else "",
                it.status,
                self._escape_csv_text(it.error_message or ""),
            ])
        return buf.getvalue().encode("utf-8-sig")

    def export_backup_csv(
        self, target: Literal["all", "holdings", "snapshots", "trades"] = "all"
    ) -> tuple[bytes, str, str]:
        if target == "holdings":
            return self._build_holdings_csv(), "text/csv; charset=utf-8", "minoport-holdings.csv"
        if target == "snapshots":
            return self._build_snapshots_csv(), "text/csv; charset=utf-8", "minoport-snapshots.csv"
        if target == "trades":
            return self._build_trades_csv(), "text/csv; charset=utf-8", "minoport-trades.csv"

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("holdings.csv", self._build_holdings_csv())
            zf.writestr("monthly_snapshots.csv", self._build_snapshots_csv())
            zf.writestr("trade_history.csv", self._build_trades_csv())
        return zip_buf.getvalue(), "application/zip", "minoport-backup-csv.zip"
