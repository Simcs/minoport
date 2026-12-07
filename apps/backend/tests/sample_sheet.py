"""테스트용 시트 샘플 생성기 (CSV / XLSX)."""
import csv
import io

SAMPLE_ROWS = [
    ["메인 포트폴리오"],
    ["자산군", "계좌", "세팅비중", "월투자금", "종목명", "수량", "투자금", "현재가"],
    ["현금", "CMA(1234-5678-90)", "20%", "", "RP", "", "5,000,000", ""],
    ["개별주", "위탁(1234567890)", "19%", "", "삼성전자", "10", "700,000", "70,000"],
    ["개별주", "위탁(1234567890)", "", "", "마이크로소프트", "2", "1,000,000", ""],
    ["개별주", "", "", "", "개별주 합계", "", "", ""],
    ["금", "금현물(111122223333)", "11%", "", "KRX금현물", "5", "600,000", "130,000"],
    ["달러", "", "0%", "", "", "", "", ""],
    ["암호화폐", "업비트", "50%", "", "비트코인(BTC)", "0.01234567", "(0)", ""],
    ["sum", "", "100%", "2,000,000", "", "", "", ""],
    [],
    ["연금저축 포트폴리오"],
    ["자산군", "계좌", "세팅비중", "월투자금", "종목명", "수량", "투자금", "현재가"],
    ["ETF", "연금저축 CMA(9999888877)", "100%", "", "KODEX200", "3", "100,000", "35,000"],
    ["sum", "", "100%", "300,000", "", "", "", ""],
    [],
    ["연", "월", "월투자금", "총잔고"],
    ["2024", "5", "2,000,000", "2,100,000"],
    ["", "6", "2,000,000", "4,300,000"],
    ["", "7", "", ""],
]


def sample_csv_bytes(rows=None, encoding="utf-8-sig") -> bytes:
    buf = io.StringIO()
    csv.writer(buf).writerows(rows if rows is not None else SAMPLE_ROWS)
    return buf.getvalue().encode(encoding)


def sample_xlsx_bytes(rows=None, price_formulas=True) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    for r in rows if rows is not None else SAMPLE_ROWS:
        ws.append(r)
    if price_formulas and rows is None:
        # 삼성전자 / 마이크로소프트 현재가 열(H) 수식 (행 4, 5)
        ws["H4"] = '=googlefinance("krx:005930")'
        ws["H5"] = '=googlefinance("NASDAQ:MSFT")'
    # 세팅비중을 퍼센트 서식 숫자로 (0.2 -> 20%)
    ws["C3"] = 0.2
    ws["C3"].number_format = "0%"
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()
