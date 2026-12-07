"""한국투자증권(KIS) 어댑터: 실전/모의 도메인 분기, OAuth 토큰 발급, 경량 연결 검증."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import httpx

from app.adapters.broker_base import (
    BrokerAccountSnapshot,
    BrokerAdapter,
    BrokerCancelResult,
    BrokerHoldingItem,
    BrokerOrderRequest,
    BrokerOrderResult,
    BrokerOrderStatus,
    VerifyResult,
)

KIS_BASE_URLS = {
    "KIS_REAL": "https://openapi.koreainvestment.com:9443",
    "KIS_PAPER": "https://openapivts.koreainvestment.com:29443",
}
KST = timezone(timedelta(hours=9))


class KisBrokerAdapter(BrokerAdapter):
    def __init__(
        self,
        provider: str,
        app_key: str,
        app_secret: str,
        account_number: str | None = None,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 10.0,
    ) -> None:
        if provider not in KIS_BASE_URLS:
            raise ValueError(f"unsupported KIS provider: {provider}")
        self.provider = provider
        self.base_url = KIS_BASE_URLS[provider]
        self._app_key = app_key
        self._app_secret = app_secret
        self.account_number = account_number
        self._transport = transport
        self._timeout = timeout
        self._last_call_monotonic: float = 0.0

    def _throttle(self) -> None:
        min_interval = 0.6 if self.provider == "KIS_PAPER" else 0.1
        elapsed = time.monotonic() - self._last_call_monotonic
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)
        self._last_call_monotonic = time.monotonic()

    @staticmethod
    def _dec(val: object, default: str = "0") -> Decimal:
        if val is None or str(val).strip() == "":
            return Decimal(default)
        try:
            return Decimal(str(val).strip())
        except InvalidOperation:
            return Decimal(default)

    def _parse_account_parts(self) -> tuple[str, str]:
        digits = "".join(ch for ch in (self.account_number or "") if ch.isdigit())
        if len(digits) < 10:
            raise RuntimeError("KIS 계좌번호 형식이 올바르지 않습니다(10자리 필요).")
        return digits[:8], digits[8:10]

    def _client(self) -> httpx.Client:
        return httpx.Client(base_url=self.base_url, timeout=self._timeout, transport=self._transport)

    def issue_token(self) -> tuple[str, datetime]:
        """POST /oauth2/tokenP -> (access_token, 만료시각 UTC). 실패 시 RuntimeError."""
        try:
            with self._client() as c:
                r = c.post(
                    "/oauth2/tokenP",
                    json={
                        "grant_type": "client_credentials",
                        "appkey": self._app_key,
                        "appsecret": self._app_secret,
                    },
                )
        except httpx.HTTPError as exc:
            raise RuntimeError(f"KIS 토큰 발급 요청 실패: {type(exc).__name__}") from None
        if r.status_code != 200:
            raise RuntimeError(f"KIS 토큰 발급 실패 (HTTP {r.status_code})")
        data = r.json()
        token = data.get("access_token")
        if not token:
            raise RuntimeError("KIS 토큰 응답에 access_token 이 없습니다.")
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(data.get("expires_in", 86400)))
        exp_str = data.get("access_token_token_expired")
        if exp_str:
            try:
                expires_at = datetime.strptime(exp_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=KST).astimezone(
                    timezone.utc
                )
            except ValueError:
                pass
        return token, expires_at

    def check_token(self, token: str) -> VerifyResult:
        """경량 시세 조회(삼성전자 현재가)로 토큰/키 유효성 확인."""
        headers = {
            "authorization": f"Bearer {token}",
            "appkey": self._app_key,
            "appsecret": self._app_secret,
            "tr_id": "FHKST01010100",
            "custtype": "P",
        }
        params = {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": "005930"}
        try:
            with self._client() as c:
                r = c.get(
                    "/uapi/domestic-stock/v1/quotations/inquire-price", headers=headers, params=params
                )
        except httpx.HTTPError as exc:
            return VerifyResult(False, f"KIS 연결 실패: {type(exc).__name__}")
        if r.status_code != 200:
            return VerifyResult(False, f"KIS 응답 오류 (HTTP {r.status_code})")
        body = r.json()
        if str(body.get("rt_cd", "0")) != "0":
            return VerifyResult(False, f"KIS 오류: {str(body.get('msg1', ''))[:200]}")
        return VerifyResult(True, "KIS 연동 성공")

    def verify_connection(self) -> VerifyResult:
        try:
            token, _ = self.issue_token()
        except RuntimeError as exc:
            return VerifyResult(False, str(exc))
        return self.check_token(token)

    def _headers(self, token: str, tr_id: str) -> dict[str, str]:
        return {
            "authorization": f"Bearer {token}",
            "appkey": self._app_key,
            "appsecret": self._app_secret,
            "tr_id": tr_id,
            "custtype": "P",
        }

    def _fetch_domestic_balance(
        self, client: httpx.Client, token: str, cano: str, acnt_prdt_cd: str
    ) -> tuple[Decimal, list[BrokerHoldingItem]]:
        self._throttle()
        tr_id = "VTTC8434R" if self.provider == "KIS_PAPER" else "TTTC8434R"
        params = {
            "CANO": cano,
            "ACNT_PRDT_CD": acnt_prdt_cd,
            "AFHR_FLPR_YN": "N",
            "OFL_YN": "",
            "INQR_DVSN": "02",
            "UNPR_DVSN": "01",
            "FUND_STTL_ICLD_YN": "N",
            "FNCG_AMT_AUTO_RDPT_YN": "N",
            "PRCS_DVSN": "00",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
        }
        try:
            r = client.get(
                "/uapi/domestic-stock/v1/trading/inquire-balance",
                headers=self._headers(token, tr_id),
                params=params,
            )
        except httpx.HTTPError as exc:
            raise RuntimeError(f"KIS 국내 잔고조회 실패: {type(exc).__name__}") from None
        if r.status_code != 200:
            raise RuntimeError(f"KIS 국내 잔고조회 오류 (HTTP {r.status_code})")
        body = r.json()
        if str(body.get("rt_cd", "0")) != "0":
            raise RuntimeError(f"KIS 국내 잔고조회 오류: {str(body.get('msg1', ''))[:200]}")

        items: list[BrokerHoldingItem] = []
        for row in body.get("output1") or []:
            ticker = str(row.get("pdno", "")).strip()
            if not ticker:
                continue
            qty = self._dec(row.get("hldg_qty"))
            invested = self._dec(row.get("pchs_amt")).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
            avg_price = self._dec(row.get("pchs_avg_pric"))
            if avg_price == 0 and qty > 0:
                avg_price = (invested / qty).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            items.append(
                BrokerHoldingItem(
                    ticker=ticker,
                    quantity=qty,
                    invested_amount_krw=invested,
                    avg_buy_price_krw=avg_price.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
                    currency="KRW",
                )
            )

        out2 = body.get("output2") or []
        cash_krw = self._dec(out2[0].get("dnca_tot_amt")) if out2 else Decimal("0.0000")
        return cash_krw.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP), items

    def _fetch_overseas_balance(
        self,
        client: httpx.Client,
        token: str,
        cano: str,
        acnt_prdt_cd: str,
        usd_krw_rate: Decimal,
    ) -> tuple[Decimal, list[BrokerHoldingItem]]:
        self._throttle()
        tr_id = "VTTS3012R" if self.provider == "KIS_PAPER" else "TTTS3012R"
        params = {
            "CANO": cano,
            "ACNT_PRDT_CD": acnt_prdt_cd,
            "OVRS_EXCG_CD": "NASD",
            "TR_CRCY_CD": "USD",
            "CTX_AREA_FK200": "",
            "CTX_AREA_NK200": "",
        }
        try:
            r = client.get(
                "/uapi/overseas-stock/v1/trading/inquire-balance",
                headers=self._headers(token, tr_id),
                params=params,
            )
        except httpx.HTTPError as exc:
            raise RuntimeError(f"KIS 해외 잔고조회 실패: {type(exc).__name__}") from None
        if r.status_code != 200:
            raise RuntimeError(f"KIS 해외 잔고조회 오류 (HTTP {r.status_code})")
        body = r.json()
        if str(body.get("rt_cd", "0")) != "0":
            raise RuntimeError(f"KIS 해외 잔고조회 오류: {str(body.get('msg1', ''))[:200]}")

        items: list[BrokerHoldingItem] = []
        for row in body.get("output1") or []:
            ticker = str(row.get("ovrs_pdno", "")).strip()
            if not ticker:
                continue
            qty = self._dec(row.get("ovrs_cblc_qty"))
            krw_amt = self._dec(row.get("krw_pchs_amt") or row.get("frcr_pchs_amt_krw"))
            if krw_amt > 0:
                invested_krw = krw_amt.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            else:
                usd_amt = self._dec(row.get("frcr_pchs_amt1"))
                invested_krw = (usd_amt * usd_krw_rate).quantize(
                    Decimal("0.0001"), rounding=ROUND_HALF_UP
                )
            avg_buy_krw = (
                Decimal("0.0000")
                if qty == 0
                else (invested_krw / qty).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            )
            items.append(
                BrokerHoldingItem(
                    ticker=ticker,
                    quantity=qty,
                    invested_amount_krw=invested_krw,
                    avg_buy_price_krw=avg_buy_krw,
                    currency="USD",
                )
            )

        out2 = body.get("output2") or {}
        if isinstance(out2, list):
            out2 = out2[0] if out2 else {}
        cash_usd = self._dec(
            out2.get("frcr_dncl_amt_2") or out2.get("ord_psbl_frcr_amt")
        ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        return cash_usd, items

    def fetch_account_snapshot(
        self,
        *,
        access_token: str | None = None,
        market_scopes: set[str] | None = None,
        usd_krw_rate: Decimal | None = None,
    ) -> BrokerAccountSnapshot:
        if not access_token:
            raise RuntimeError("KIS 접근 토큰이 필요합니다.")
        cano, acnt_prdt_cd = self._parse_account_parts()
        scopes = market_scopes or {"KRX_EQUITY", "US_EQUITY"}
        rate = usd_krw_rate or Decimal("1350.0000")

        cash_krw: Decimal | None = None
        cash_usd: Decimal | None = None
        holdings: list[BrokerHoldingItem] = []

        with self._client() as client:
            if "KRX_EQUITY" in scopes:
                cash_krw, krx_items = self._fetch_domestic_balance(
                    client, access_token, cano, acnt_prdt_cd
                )
                holdings.extend(krx_items)
            if "US_EQUITY" in scopes:
                cash_usd, us_items = self._fetch_overseas_balance(
                    client, access_token, cano, acnt_prdt_cd, rate
                )
                holdings.extend(us_items)

        return BrokerAccountSnapshot(
            cash_balance_krw=cash_krw,
            cash_balance_usd=cash_usd,
            holdings=holdings,
        )

    def place_order(
        self,
        order: BrokerOrderRequest,
        *,
        access_token: str | None = None,
    ) -> BrokerOrderResult:
        if not access_token:
            return BrokerOrderResult(False, None, "REJECTED", Decimal("0"), None, "KIS 접근 토큰이 필요합니다.")
        try:
            cano, acnt_prdt_cd = self._parse_account_parts()
        except RuntimeError as exc:
            return BrokerOrderResult(False, None, "REJECTED", Decimal("0"), None, str(exc))

        self._throttle()
        is_paper = self.provider == "KIS_PAPER"
        if order.market_type == "KRX_EQUITY":
            tr_id = (
                ("VTTC0802U" if order.side == "BUY" else "VTTC0801U")
                if is_paper
                else ("TTTC0802U" if order.side == "BUY" else "TTTC0801U")
            )
            ord_dvsn = "01" if order.price_type == "MARKET" else "00"
            ord_unpr = "0" if order.price_type == "MARKET" else str(int(order.limit_price_native or 0))
            payload = {
                "CANO": cano,
                "ACNT_PRDT_CD": acnt_prdt_cd,
                "PDNO": order.symbol,
                "ORD_DVSN": ord_dvsn,
                "ORD_QTY": str(int(order.quantity)),
                "ORD_UNPR": ord_unpr,
            }
            path = "/uapi/domestic-stock/v1/trading/order-cash"
        elif order.market_type == "US_EQUITY":
            tr_id = (
                ("VTTT1002U" if order.side == "BUY" else "VTTT1001U")
                if is_paper
                else ("TTTT1002U" if order.side == "BUY" else "TTTT1006U")
            )
            exch = (order.sub_exchange or "NASD").upper()
            ord_unpr = str(order.limit_price_native or Decimal("0.00"))
            payload = {
                "CANO": cano,
                "ACNT_PRDT_CD": acnt_prdt_cd,
                "OVRS_EXCG_CD": exch,
                "PDNO": order.symbol,
                "ORD_QTY": str(int(order.quantity)),
                "OVRS_ORD_UNPR": ord_unpr,
                "ORD_SVR_DVSN_CD": "0",
                "ORD_DVSN": "00",
            }
            path = "/uapi/overseas-stock/v1/trading/order"
        else:
            return BrokerOrderResult(
                False, None, "REJECTED", Decimal("0"), None, f"미지원 시장 유형: {order.market_type}"
            )

        try:
            with self._client() as client:
                r = client.post(path, headers=self._headers(access_token, tr_id), json=payload)
        except httpx.HTTPError as exc:
            return BrokerOrderResult(False, None, "REJECTED", Decimal("0"), None, f"KIS 주문 요청 실패: {type(exc).__name__}")

        if r.status_code != 200:
            return BrokerOrderResult(False, None, "REJECTED", Decimal("0"), None, f"KIS 주문 오류 (HTTP {r.status_code})")
        body = r.json()
        if str(body.get("rt_cd", "")) != "0":
            msg = str(body.get("msg1", "KIS 주문 거절"))[:200]
            return BrokerOrderResult(False, None, "REJECTED", Decimal("0"), None, msg)

        out = body.get("output") or {}
        odno = str(out.get("ODNO") or out.get("odno") or "").strip() or None
        return BrokerOrderResult(True, odno, "SUBMITTED", Decimal("0"), None, "KIS 주문 접수 완료")

    def get_order_status(
        self,
        broker_order_id: str,
        *,
        symbol: str = "",
        market_type: str = "KRX_EQUITY",
        access_token: str | None = None,
    ) -> BrokerOrderStatus:
        if not access_token:
            raise RuntimeError("KIS 접근 토큰이 필요합니다.")
        cano, acnt_prdt_cd = self._parse_account_parts()
        self._throttle()
        today_str = datetime.now(KST).strftime("%Y%m%d")
        is_paper = self.provider == "KIS_PAPER"
        if market_type == "US_EQUITY":
            tr_id = "VTTS3035R" if is_paper else "TTTS3035R"
            path = "/uapi/overseas-stock/v1/trading/inquire-ccnl"
            params = {
                "CANO": cano,
                "ACNT_PRDT_CD": acnt_prdt_cd,
                "PDNO": symbol,
                "ORD_STRT_DT": today_str,
                "ORD_END_DT": today_str,
                "SLL_BUY_DVSN": "00",
                "CCLD_NCCS_DVSN": "00",
                "OVRS_EXCG_CD": "NASD",
                "SORT_SQN": "DS",
                "ORD_DT": "",
                "ORD_GNO_BRNO": "",
                "ODNO": broker_order_id,
                "CTX_AREA_NK200": "",
                "CTX_AREA_FK200": "",
            }
        else:
            tr_id = "VTTC8001R" if is_paper else "TTTC8001R"
            path = "/uapi/domestic-stock/v1/trading/inquire-daily-ccld"
            params = {
                "CANO": cano,
                "ACNT_PRDT_CD": acnt_prdt_cd,
                "INQR_STRT_DT": today_str,
                "INQR_END_DT": today_str,
                "SLL_BUY_DVSN_CD": "00",
                "INQR_DVSN": "00",
                "PDNO": symbol,
                "CCLD_DVSN": "00",
                "ORD_GNO_BRNO": "",
                "ODNO": broker_order_id,
                "INQR_DVSN_3": "00",
                "INQR_DVSN_1": "",
                "CTX_AREA_FK100": "",
                "CTX_AREA_NK100": "",
            }

        with self._client() as client:
            r = client.get(path, headers=self._headers(access_token, tr_id), params=params)
        if r.status_code != 200:
            raise RuntimeError(f"KIS 체결 조회 오류 (HTTP {r.status_code})")
        body = r.json()
        if str(body.get("rt_cd", "")) != "0":
            raise RuntimeError(f"KIS 체결 조회 오류: {str(body.get('msg1', ''))[:200]}")

        rows = body.get("output1") or body.get("output") or []
        for row in rows:
            if str(row.get("odno") or row.get("ODNO") or "").strip() == broker_order_id:
                filled_qty = self._dec(row.get("tot_ccld_qty") or row.get("ft_ccld_qty"))
                rem_qty = self._dec(row.get("rmn_qty") or row.get("nccs_qty"))
                avg_pr = self._dec(row.get("avg_prvs") or row.get("ft_ccld_unpr3"))
                status: str = "FILLED" if filled_qty > 0 and rem_qty == 0 else "SUBMITTED"
                return BrokerOrderStatus(
                    broker_order_id=broker_order_id,
                    status=status,  # type: ignore[arg-type]
                    executed_qty=filled_qty,
                    executed_price_native=avg_pr if avg_pr > 0 else None,
                    remaining_qty=rem_qty,
                )
        return BrokerOrderStatus(
            broker_order_id=broker_order_id,
            status="SUBMITTED",
            executed_qty=Decimal("0"),
            executed_price_native=None,
            remaining_qty=Decimal("0"),
        )

    def cancel_order(
        self,
        broker_order_id: str,
        *,
        symbol: str = "",
        market_type: str = "KRX_EQUITY",
        quantity: Decimal = Decimal("0"),
        access_token: str | None = None,
    ) -> BrokerCancelResult:
        if not access_token:
            return BrokerCancelResult(False, broker_order_id, "KIS 접근 토큰이 필요합니다.")
        cano, acnt_prdt_cd = self._parse_account_parts()
        self._throttle()
        is_paper = self.provider == "KIS_PAPER"
        if market_type == "US_EQUITY":
            tr_id = "VTTT1004U" if is_paper else "TTTT1004U"
            path = "/uapi/overseas-stock/v1/trading/order-rvsecncl"
            payload = {
                "CANO": cano,
                "ACNT_PRDT_CD": acnt_prdt_cd,
                "OVRS_EXCG_CD": "NASD",
                "PDNO": symbol,
                "ORGN_ODNO": broker_order_id,
                "RVSE_CNCL_DVSN_CD": "02",
                "ORD_QTY": str(int(quantity)) if quantity > 0 else "0",
                "OVRS_ORD_UNPR": "0",
                "ORD_SVR_DVSN_CD": "0",
            }
        else:
            tr_id = "VTTC0803U" if is_paper else "TTTC0803U"
            path = "/uapi/domestic-stock/v1/trading/order-rvsecncl"
            payload = {
                "CANO": cano,
                "ACNT_PRDT_CD": acnt_prdt_cd,
                "KRX_FWDG_ORD_ORGNO": "",
                "ORGN_ODNO": broker_order_id,
                "ORD_DVSN": "00",
                "RVSE_CNCL_DVSN_CD": "02",
                "ORD_QTY": str(int(quantity)) if quantity > 0 else "0",
                "ORD_UNPR": "0",
                "QTY_ALL_ORD_YN": "Y",
            }
        try:
            with self._client() as client:
                r = client.post(path, headers=self._headers(access_token, tr_id), json=payload)
        except httpx.HTTPError as exc:
            return BrokerCancelResult(False, broker_order_id, f"KIS 취소 요청 실패: {type(exc).__name__}")
        if r.status_code != 200:
            return BrokerCancelResult(False, broker_order_id, f"KIS 취소 오류 (HTTP {r.status_code})")
        body = r.json()
        if str(body.get("rt_cd", "")) != "0":
            return BrokerCancelResult(False, broker_order_id, str(body.get("msg1", "취소 실패"))[:200])
        return BrokerCancelResult(True, broker_order_id, "KIS 주문 취소 완료")
