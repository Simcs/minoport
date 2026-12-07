"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ArrowLeftRight,
  Bell,
  Eye,
  EyeOff,
  LayoutDashboard,
  LogOut,
  PieChart as PieChartIcon,
  RefreshCw,
  Settings,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { usePrivacy } from "@/contexts/PrivacyContext";
import { ApiError, api } from "@/lib/api";
import { TokenStore } from "@/lib/auth";
import { formatKstTime } from "@/lib/format";
import type { FullDashboardResponse, SyncRunSummary, SyncStatusResponse } from "@/lib/types";

interface AppHeaderProps {
  onSyncComplete?: () => void;
}

const NAV_ITEMS = [
  { href: "/", label: "대시보드", mobileLabel: "대시보드", testId: "app-header-nav-home", Icon: LayoutDashboard },
  { href: "/trading", label: "매매 실행", mobileLabel: "매매", testId: "app-header-nav-trading", Icon: ArrowLeftRight },
  { href: "/history", label: "자산 추이", mobileLabel: "추이", testId: "app-header-nav-history", Icon: TrendingUp },
  { href: "/settings", label: "설정", mobileLabel: "설정", testId: "app-header-nav-settings", Icon: Settings },
] as const;

export default function AppHeader({ onSyncComplete }: AppHeaderProps) {
  const pathname = usePathname() || "/";
  const { logout } = useAuth();
  const { isMasked, isObfuscated, toggleGlobalMask, toggleObfuscate, setRealTotalEvalKrw } = usePrivacy();
  const [syncing, setSyncing] = useState(false);
  const [cooldown, setCooldown] = useState(0);
  const [status, setStatus] = useState<SyncStatusResponse | null>(null);
  const [rebalanceDueCount, setRebalanceDueCount] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    if (!TokenStore.getToken()) return;
    try {
      const [res, dash] = await Promise.all([
        api.get<SyncStatusResponse>("/api/sync/status"),
        api.get<FullDashboardResponse>("/api/dashboard").catch(() => null),
      ]);
      setStatus(res);
      setCooldown(res.cooldown_remaining_seconds);
      if (dash?.portfolios) {
        setRebalanceDueCount(dash.portfolios.filter((p) => p.rebalance_due).length);
      }
      if (dash?.total_eval_krw) {
        setRealTotalEvalKrw(Number(dash.total_eval_krw));
      }
    } catch {
      // 인증 전 또는 테스트 환경에서는 조용히 무시
    }
  }, [setRealTotalEvalKrw]);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  useEffect(() => {
    if (cooldown <= 0) return;
    const id = window.setInterval(() => {
      setCooldown((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => window.clearInterval(id);
  }, [cooldown]);

  const handleManualSync = async () => {
    if (syncing || cooldown > 0) return;
    setSyncing(true);
    setNotice(null);
    try {
      await api.post<SyncRunSummary>("/api/sync/refresh", {});
      setCooldown(10);
      await loadStatus();
      window.dispatchEvent(new CustomEvent("minoport:sync-complete"));
      onSyncComplete?.();
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 429) {
          const detailObj = err.detail as { error?: { details?: { retry_after_seconds?: number } } } | undefined;
          const retry = Number(detailObj?.error?.details?.retry_after_seconds ?? 10);
          setCooldown(retry);
        }
        setNotice(err.message);
      } else {
        setNotice("동기화 요청 중 오류가 발생했습니다.");
      }
    } finally {
      setSyncing(false);
    }
  };

  const quoteTime = formatKstTime(status?.last_quote_synced_at);
  const accountTime = formatKstTime(status?.last_account_synced_at);
  const isNavActive = (href: string) =>
    href === "/" ? pathname === "/" || pathname.startsWith("/portfolios") : pathname.startsWith(href);

  return (
    <>
      <header className="app-header">
        <div className="app-header-inner">
          <Link href="/" className="brand-link">
            <span className="brand-logo" aria-hidden="true">
              <PieChartIcon size={16} strokeWidth={2.4} />
            </span>
            <span>Minoport</span>
          </Link>

          <nav className="header-nav" aria-label="주 메뉴">
            {NAV_ITEMS.map(({ href, label, testId, Icon }) => (
              <Link
                key={href}
                href={href}
                data-testid={testId}
                data-active={isNavActive(href) ? "true" : "false"}
                className="header-nav-link"
              >
                <Icon size={15} />
                <span>{label}</span>
              </Link>
            ))}
          </nav>

          <div className="header-actions">
            {rebalanceDueCount > 0 && (
              <Link
                href="/trading?tab=rebalance"
                className="rebalance-pill"
                data-testid="app-header-rebalance-badge"
              >
                <Bell size={13} />
                <span>리밸런싱 도래 ({rebalanceDueCount})</span>
              </Link>
            )}

            <span className="header-sync-meta" data-testid="app-header-last-synced">
              시세 {quoteTime} · 계좌 {accountTime}
            </span>

            <button
              type="button"
              className="btn-sm"
              data-testid="app-header-sync-button"
              disabled={syncing || cooldown > 0}
              onClick={handleManualSync}
              title={`시세 ${quoteTime} · 계좌 ${accountTime}`}
            >
              <RefreshCw size={14} className={syncing ? "spin" : ""} />
              <span className="header-btn-label">
                {syncing ? "동기화 중..." : cooldown > 0 ? `동기화 (${cooldown}s)` : "수동 동기화"}
              </span>
            </button>

            <button
              type="button"
              className={`btn-sm ${isObfuscated ? "btn-obfuscate-active" : ""}`}
              data-testid="app-header-obfuscate-toggle"
              aria-pressed={isObfuscated}
              onClick={toggleObfuscate}
              title="공유 모드 (총액 1,000만 원 기준 비율 환산)"
            >
              <Sparkles size={14} />
              <span className="header-btn-label">{isObfuscated ? "공유 중 (1천만)" : "공유 모드"}</span>
            </button>

            <button
              type="button"
              className="btn-sm"
              data-testid="app-header-privacy-toggle"
              aria-pressed={!isMasked}
              onClick={toggleGlobalMask}
              title={isMasked ? "금액 표시" : "금액 가리기"}
            >
              {isMasked ? <Eye size={14} /> : <EyeOff size={14} />}
              <span className="header-btn-label">{isMasked ? "금액 표시" : "금액 가리기"}</span>
            </button>

            <button
              type="button"
              className="btn-sm ghost"
              data-testid="app-header-logout-button"
              onClick={logout}
              title="로그아웃"
            >
              <LogOut size={14} />
              <span className="header-btn-label">로그아웃</span>
            </button>
          </div>
        </div>
        {isObfuscated && (
          <div className="obfuscate-banner" data-testid="obfuscate-mode-banner">
            <span>
              <Sparkles size={13} style={{ verticalAlign: "-2px", marginRight: 5 }} />
              <strong>공유 모드 (총액 1,000만 원 기준 환산)</strong> — 평가금·수량은 비율 환산되며 투자금·수익금·수익률은 비노출됩니다.
            </span>
            <button type="button" className="btn-xs" onClick={toggleObfuscate}>
              종료
            </button>
          </div>
        )}
        {notice && (
          <div
            style={{
              background: "var(--err-soft)",
              borderTop: "1px solid var(--err-border)",
              padding: "6px 20px",
              textAlign: "center",
            }}
          >
            <span className="error" style={{ fontSize: 12 }} data-testid="app-header-sync-notice">
              {notice}
            </span>
          </div>
        )}
      </header>

      <nav className="mobile-bottom-nav" aria-label="모바일 하단 메뉴">
        {NAV_ITEMS.map(({ href, mobileLabel, Icon }) => (
          <Link
            key={href}
            href={href}
            className="mobile-nav-item"
            data-active={isNavActive(href) ? "true" : "false"}
          >
            <Icon size={20} strokeWidth={isNavActive(href) ? 2.4 : 1.8} />
            <span>{mobileLabel}</span>
            {href === "/trading" && rebalanceDueCount > 0 && <span className="mobile-nav-dot" />}
          </Link>
        ))}
      </nav>
    </>
  );
}
