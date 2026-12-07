const krw = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 0 });

/** 원화: 정수 반올림 + 천단위 콤마. */
export function formatKrw(value: number | string | null | undefined): string {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n)) return "0";
  return krw.format(Math.round(n));
}

export function formatUsd(value: number | string | null | undefined): string {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n)) return "0.00";
  return n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/** 수량: 최대 8자리 소수, 불필요한 0 제거. */
export function formatQuantity(value: number | string | null | undefined): string {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n)) return "0";
  return n.toLocaleString("en-US", { maximumFractionDigits: 8 });
}

export function formatPercent(value: number | string | null | undefined, digits = 2): string {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n)) return (0).toFixed(digits) + "%";
  return n.toFixed(digits) + "%";
}

/** 비중 합계 (정수 센트 단위 계산으로 부동소수 오차 방지). */
export function sumWeightsHundredths(values: (string | number)[]): number {
  return values.reduce<number>((acc, v) => {
    const n = Number(v);
    return acc + (Number.isFinite(n) ? Math.round(n * 100) : 0);
  }, 0);
}

export function isWeightSum100(values: (string | number)[]): boolean {
  return values.length > 0 && sumWeightsHundredths(values) === 10000;
}

/** 부호 포함 원화 정수 포맷 (+120,000 / -50,000 / 0). */
export function formatSignedKrw(value: number | string | null | undefined): string {
  const n = Math.round(Number(value ?? 0));
  if (!Number.isFinite(n)) return "0";
  if (n > 0) return `+${krw.format(n)}`;
  if (n < 0) return `-${krw.format(Math.abs(n))}`;
  return "0";
}

/** KST(Asia/Seoul) 기준 간략 시각 포맷 (MM/DD HH:mm). */
export function formatKstTime(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "-";
  return new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(d);
}

/** 콤마·원·공백이 섞인 사용자 입력 문자열을 유한 숫자로 역파싱 (유효하지 않으면 null). */
export function parseNumericInput(raw: string): number | null {
  const cleaned = raw.replace(/[,₩원\s]/g, "").trim();
  if (!cleaned || cleaned === "-" || cleaned === ".") return null;
  if (!/^-?\d+(\.\d+)?$/.test(cleaned)) return null;
  const n = Number(cleaned);
  return Number.isFinite(n) ? n : null;
}
