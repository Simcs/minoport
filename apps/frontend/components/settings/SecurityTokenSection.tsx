"use client";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { validatePasswordChange } from "@/lib/validation";
import type { ApiTokenCreated, ApiTokenItem } from "@/lib/types";

export default function SecurityTokenSection() {
  const [cur, setCur] = useState(""); const [next, setNext] = useState(""); const [confirm, setConfirm] = useState("");
  const [pwMsg, setPwMsg] = useState<string | null>(null); const [pwErr, setPwErr] = useState<string | null>(null);
  const [tokens, setTokens] = useState<ApiTokenItem[]>([]);
  const [name, setName] = useState("");
  const [created, setCreated] = useState<string | null>(null);
  const [tokErr, setTokErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    try { setTokens(await api.get<ApiTokenItem[]>("/api/auth/api-tokens")); } catch (e) { setTokErr(e instanceof ApiError ? e.message : "조회 실패"); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  async function changePassword() {
    setPwMsg(null); setPwErr(null);
    const first = Object.values(validatePasswordChange(cur, next, confirm))[0];
    if (first) { setPwErr(first); return; }
    try {
      await api.post("/api/auth/change-password", { current_password: cur, new_password: next });
      setPwMsg("비밀번호가 변경되었습니다."); setCur(""); setNext(""); setConfirm("");
    } catch (e) { setPwErr(e instanceof ApiError ? e.message : "변경 실패"); }
  }
  async function createToken() {
    setTokErr(null);
    if (!name.trim()) { setTokErr("토큰 별칭을 입력하세요."); return; }
    try {
      const r = await api.post<ApiTokenCreated>("/api/auth/api-tokens", { name: name.trim() });
      setCreated(r.token); setName(""); await load();
    } catch (e) { setTokErr(e instanceof ApiError ? e.message : "발급 실패"); }
  }
  async function revoke(id: number) {
    try { await api.del(`/api/auth/api-tokens/${id}`); await load(); } catch (e) { setTokErr(e instanceof ApiError ? e.message : "폐기 실패"); }
  }

  return (
    <section data-testid="security-token-section">
      <div className="card">
        <h2>비밀번호 변경</h2>
        <label>현재 비밀번호<input data-testid="password-current-input" type="password" value={cur} onChange={(e) => setCur(e.target.value)} autoComplete="current-password" /></label>
        <label>새 비밀번호 (8자 이상)<input data-testid="password-new-input" type="password" value={next} onChange={(e) => setNext(e.target.value)} autoComplete="new-password" /></label>
        <label>새 비밀번호 확인<input data-testid="password-confirm-input" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" /></label>
        <button type="button" className="primary" data-testid="password-change-button" onClick={changePassword}>변경</button>
        {pwMsg && <p className="ok" data-testid="password-message">{pwMsg}</p>}
        {pwErr && <p className="error" role="alert" data-testid="password-error">{pwErr}</p>}
      </div>
      <div className="card">
        <h2>장기 API 토큰</h2>
        <div className="row">
          <input data-testid="api-token-name-input" placeholder="토큰 별칭" value={name} onChange={(e) => setName(e.target.value)} />
          <button type="button" className="primary" data-testid="api-token-create-button" onClick={createToken}>토큰 발급</button>
        </div>
        {created && (
          <div className="card" data-testid="api-token-created-banner">
            <p>이 토큰은 지금 한 번만 표시됩니다. 안전한 곳에 복사하세요.</p>
            <code data-testid="api-token-created-value">{created}</code>{" "}
            <button type="button" data-testid="api-token-copy-button" onClick={() => void navigator.clipboard?.writeText(created)}>복사</button>{" "}
            <button type="button" data-testid="api-token-dismiss-button" onClick={() => setCreated(null)}>닫기</button>
          </div>
        )}
        <div className="table-wrap" style={{ marginTop: 14 }}>
          <table>
            <thead>
              <tr><th>별칭</th><th>접두어</th><th>생성 시각</th><th>최근 사용</th><th>상태</th></tr>
            </thead>
            <tbody>
              {tokens.map((t) => (
                <tr key={t.id} data-testid={`api-token-row-${t.id}`}>
                  <td><strong>{t.name}</strong></td>
                  <td className="muted"><code>{t.token_prefix}…</code></td>
                  <td className="muted">{t.created_at}</td>
                  <td className="muted">{t.last_used_at ?? "-"}</td>
                  <td>
                    {t.revoked_at ? (
                      <span className="badge">폐기됨</span>
                    ) : (
                      <button type="button" className="btn-xs danger" data-testid={`api-token-revoke-button-${t.id}`} onClick={() => revoke(t.id)}>폐기</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {tokErr && <p className="error" role="alert" data-testid="api-token-error">{tokErr}</p>}
      </div>
    </section>
  );
}
