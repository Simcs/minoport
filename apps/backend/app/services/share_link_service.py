"""외부 읽기 전용 공유 링크 발급 · 폐기 · 서버 단 정제(Sanitized) 조회 서비스."""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import not_found
from app.core.security import ensure_utc, utcnow
from app.models import ShareLink
from app.services.dashboard_service import DashboardService
from app.services.snapshot_service import SnapshotService

ZERO = Decimal("0")
Q4 = Decimal("0.0001")
Q8 = Decimal("0.00000001")
DEFAULT_TARGET_TOTAL_KRW = Decimal("10000000.0000")


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class ShareLinkService:
    def __init__(self, db: Session, *, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()

    def list_links(self, admin_user_id: int) -> list[ShareLink]:
        return list(
            self.db.scalars(
                select(ShareLink)
                .where(ShareLink.admin_user_id == admin_user_id)
                .order_by(ShareLink.created_at.desc(), ShareLink.id.desc())
            )
        )

    def create_link(
        self,
        *,
        admin_user_id: int,
        name: str,
        expires_in_days: int | None = None,
    ) -> tuple[ShareLink, str]:
        raw_token = secrets.token_urlsafe(24)
        now = utcnow()
        expires_at = now + timedelta(days=expires_in_days) if expires_in_days else None
        row = ShareLink(
            admin_user_id=admin_user_id,
            name=name.strip(),
            token_prefix=raw_token[:8],
            token_hash=_hash_token(raw_token),
            target_total_krw=DEFAULT_TARGET_TOTAL_KRW,
            expires_at=expires_at,
            created_at=now,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row, raw_token

    def revoke_link(self, admin_user_id: int, link_id: int) -> ShareLink:
        row = self.db.scalar(
            select(ShareLink).where(
                ShareLink.id == link_id,
                ShareLink.admin_user_id == admin_user_id,
            )
        )
        if row is None:
            raise not_found("공유 링크를 찾을 수 없습니다.", "SHARE_LINK_NOT_FOUND")
        if row.revoked_at is None:
            row.revoked_at = utcnow()
            self.db.commit()
        return row

    def get_public_shared_dashboard(self, raw_token: str) -> dict[str, Any]:
        """토큰 검증 후 서버 단에서 1,000만 원 기준 환산 & 손익/투자금/계좌 완전 제거 페이로드 반환."""
        token_hash = _hash_token(raw_token.strip())
        link = self.db.scalar(select(ShareLink).where(ShareLink.token_hash == token_hash))
        now = utcnow()
        if link is None or link.revoked_at is not None:
            raise not_found("유효하지 않거나 만료된 공유 링크입니다.", "SHARE_LINK_INVALID")
        if link.expires_at is not None:
            exp = ensure_utc(link.expires_at)
            if exp is not None and exp <= now:
                raise not_found("유효하지 않거나 만료된 공유 링크입니다.", "SHARE_LINK_INVALID")

        link.last_accessed_at = now
        self.db.commit()

        dash = DashboardService(self.db, settings=self.settings).build_dashboard()
        real_total = dash.total_eval_krw
        target_total = link.target_total_krw
        scale = (target_total / real_total) if real_total > ZERO else ZERO

        def s4(v: Decimal) -> Decimal:
            return (v * scale).quantize(Q4, rounding=ROUND_HALF_UP)

        def s8(v: Decimal) -> Decimal:
            return (v * scale).quantize(Q8, rounding=ROUND_HALF_UP)

        portfolios_out: list[dict[str, Any]] = []
        for p in dash.portfolios:
            acs_out: list[dict[str, Any]] = []
            for ac in p.asset_classes:
                holdings_out = [
                    {
                        "holding_id": h.holding_id,
                        "name": h.name,
                        "ticker": h.ticker,
                        "market_type": h.market_type,
                        "currency": h.currency,
                        "applied_native_price": h.applied_native_price,
                        "applied_price_krw": h.applied_price_krw,
                        "effective_target_weight_pct": h.effective_target_weight_pct,
                        "current_weight_pct": h.current_weight_pct,
                        "scaled_quantity": s8(h.quantity),
                        "scaled_eval_krw": s4(h.eval_amount_krw),
                        "scaled_ideal_krw": s4(h.ideal_amount_krw),
                        "scaled_red_buy_krw": s4(h.red_buy_krw),
                    }
                    for h in ac.holdings
                ]
                acs_out.append(
                    {
                        "asset_class_id": ac.asset_class_id,
                        "name": ac.name,
                        "target_weight_pct": ac.target_weight_pct,
                        "current_weight_pct": ac.current_weight_pct,
                        "weight_diff_pct": ac.weight_diff_pct,
                        "scaled_eval_krw": s4(ac.eval_amount_krw),
                        "scaled_ideal_krw": s4(ac.ideal_amount_krw),
                        "scaled_red_buy_krw": s4(ac.red_buy_krw),
                        "holdings": holdings_out,
                    }
                )
            portfolios_out.append(
                {
                    "portfolio_id": p.portfolio_id,
                    "name": p.name,
                    "scaled_eval_krw": s4(p.total_eval_krw),
                    "total_target_weight_pct": p.total_target_weight_pct,
                    "total_current_weight_pct": p.total_current_weight_pct,
                    "asset_classes": acs_out,
                }
            )

        # 월별 스냅샷 추이 (원금·손익·수익률 완전 제외, 평가금/순투자금만 환산)
        hist = SnapshotService(self.db, settings=self.settings).get_snapshot_history(scope_type="TOTAL")
        snap_items = hist["items"]
        trend_scale = scale
        if trend_scale == ZERO and snap_items:
            last_eval = snap_items[-1].total_eval_krw
            if last_eval > ZERO:
                trend_scale = target_total / last_eval

        monthly_trend = [
            {
                "year_month": s.year_month,
                "scaled_eval_krw": (s.total_eval_krw * trend_scale).quantize(Q4, rounding=ROUND_HALF_UP),
                "scaled_monthly_contribution_krw": (s.monthly_contribution_krw * trend_scale).quantize(
                    Q4, rounding=ROUND_HALF_UP
                ),
            }
            for s in snap_items
        ]

        return {
            "share_name": link.name,
            "target_total_krw": target_total,
            "total_eval_krw": target_total if real_total > ZERO else ZERO.quantize(Q4),
            "usd_krw_rate": dash.usd_krw_rate,
            "last_quote_synced_at": dash.last_quote_synced_at,
            "portfolios": portfolios_out,
            "monthly_trend": monthly_trend,
        }
