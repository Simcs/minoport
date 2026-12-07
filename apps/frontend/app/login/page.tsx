"use client";
import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { PieChart as PieChartIcon } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { validateLoginForm } from "@/lib/validation";
import { useAuth } from "@/contexts/AuthContext";
import type { TokenResponse } from "@/lib/types";

export default function LoginPage() {
  const router = useRouter();
  const { signIn, sessionExpired } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const first = Object.values(validateLoginForm(username, password))[0];
    if (first) { setError(first); return; }
    setSubmitting(true); setError(null);
    try {
      const res = await api.post<TokenResponse>("/api/auth/login", { username, password }, false);
      signIn(res.access_token);
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "로그인 중 오류가 발생했습니다.");
    } finally { setSubmitting(false); }
  }

  return (
    <div className="auth-shell">
      <form className="auth-card" onSubmit={onSubmit} data-testid="login-form">
        <div className="row" style={{ marginBottom: 18 }}>
          <span className="brand-logo" aria-hidden="true">
            <PieChartIcon size={16} strokeWidth={2.4} />
          </span>
          <div>
            <div style={{ fontWeight: 800, fontSize: 17, letterSpacing: "-0.02em" }}>Minoport</div>
            <div className="muted" style={{ fontSize: 12 }}>개인 포트폴리오 자산배분 관리</div>
          </div>
        </div>
        <h1 style={{ fontSize: 19, marginBottom: 16 }}>관리자 로그인</h1>
        {sessionExpired && (
          <p className="error" data-testid="login-session-expired">
            세션이 만료되었습니다. 다시 로그인하세요.
          </p>
        )}
        <label>
          아이디
          <input
            data-testid="login-form-username-input"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            placeholder="관리자 아이디"
          />
        </label>
        <label>
          비밀번호
          <input
            data-testid="login-form-password-input"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
            placeholder="비밀번호"
          />
        </label>
        {error && <p className="error" role="alert" data-testid="login-form-error">{error}</p>}
        <button className="primary" type="submit" disabled={submitting} data-testid="login-form-submit-button">
          {submitting ? "로그인 중..." : "로그인"}
        </button>
      </form>
    </div>
  );
}
