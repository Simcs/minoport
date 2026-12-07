"use client";
import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { PieChart as PieChartIcon } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { validateSetupForm } from "@/lib/validation";
import { useAuth } from "@/contexts/AuthContext";
import type { TokenResponse } from "@/lib/types";

export default function SetupPage() {
  const router = useRouter();
  const { loading, needsSetup, signIn } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && !needsSetup) router.replace("/login");
  }, [loading, needsSetup, router]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const errs = validateSetupForm(username, password, confirmPassword);
    const first = Object.values(errs)[0];
    if (first) { setError(first); return; }
    setSubmitting(true); setError(null);
    try {
      const res = await api.post<TokenResponse>("/api/auth/setup", { username, password }, false);
      signIn(res.access_token);
      router.replace("/settings");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "설정 중 오류가 발생했습니다.");
    } finally { setSubmitting(false); }
  }

  return (
    <div className="auth-shell">
      <form className="auth-card" onSubmit={onSubmit} data-testid="setup-form">
        <div className="row" style={{ marginBottom: 18 }}>
          <span className="brand-logo" aria-hidden="true">
            <PieChartIcon size={16} strokeWidth={2.4} />
          </span>
          <div>
            <div style={{ fontWeight: 800, fontSize: 17, letterSpacing: "-0.02em" }}>Minoport</div>
            <div className="muted" style={{ fontSize: 12 }}>최초 1회 관리자 계정 생성</div>
          </div>
        </div>
        <h1 style={{ fontSize: 19, marginBottom: 16 }}>최초 관리자 설정</h1>
        <label>
          아이디
          <input
            data-testid="setup-form-username-input"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
          />
        </label>
        <label>
          비밀번호 (8자 이상)
          <input
            data-testid="setup-form-password-input"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="new-password"
          />
        </label>
        <label>
          비밀번호 확인
          <input
            data-testid="setup-form-confirm-input"
            type="password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            autoComplete="new-password"
          />
        </label>
        {error && <p className="error" role="alert" data-testid="setup-form-error">{error}</p>}
        <button className="primary" type="submit" disabled={submitting} data-testid="setup-form-submit-button">
          {submitting ? "생성 중..." : "관리자 생성"}
        </button>
      </form>
    </div>
  );
}
