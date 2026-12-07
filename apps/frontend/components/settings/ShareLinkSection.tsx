"use client";
import { useCallback, useEffect, useState } from "react";
import { Copy, ExternalLink, Link2, ShieldCheck, Trash2 } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { formatKstTime } from "@/lib/format";
import type { ShareLinkCreated, ShareLinkItem } from "@/lib/types";

export default function ShareLinkSection() {
  const [links, setLinks] = useState<ShareLinkItem[]>([]);
  const [name, setName] = useState("");
  const [expiresDays, setExpiresDays] = useState<string>("7");
  const [createdToken, setCreatedToken] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setLinks(await api.get<ShareLinkItem[]>("/api/share-links"));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "공유 링크 목록 조회 실패");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function createLink() {
    setError(null);
    setCopied(false);
    if (!name.trim()) {
      setError("공유 링크 별칭을 입력하세요 (예: 친구 공유용).");
      return;
    }
    setLoading(true);
    try {
      const days = expiresDays ? Number(expiresDays) : null;
      const res = await api.post<ShareLinkCreated>("/api/share-links", {
        name: name.trim(),
        expires_in_days: days,
      });
      setCreatedToken(res.token);
      setName("");
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "공유 링크 생성 실패");
    } finally {
      setLoading(false);
    }
  }

  async function revokeLink(id: number) {
    setError(null);
    try {
      await api.del(`/api/share-links/${id}`);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "공유 링크 폐기 실패");
    }
  }

  const shareUrl =
    createdToken && typeof window !== "undefined"
      ? `${window.location.origin}/share/${createdToken}`
      : createdToken
        ? `/share/${createdToken}`
        : null;

  const handleCopy = async () => {
    if (!shareUrl) return;
    try {
      await navigator.clipboard?.writeText(shareUrl);
      setCopied(true);
    } catch {
      // clipboard unavailable
    }
  };

  return (
    <section className="card" data-testid="share-link-section">
      <h2>읽기 전용 외부 공유 링크</h2>
      <div className="card card-banner" style={{ padding: "10px 14px", marginBottom: 16 }}>
        <ShieldCheck size={16} style={{ flexShrink: 0 }} />
        <span>
          공유 링크는 <strong>로그인 없이</strong> 열람 가능하며, <strong>서버 단에서부터 총 평가금 1,000만 원 기준으로 환산</strong>되고
          투자금 · 매수단가 · 수익금 · 수익률 · 계좌정보 · 설정/매매는 응답 자체에서 완전히 제거됩니다.
        </span>
      </div>

      <div className="row" style={{ gap: 8 }}>
        <input
          data-testid="share-link-name-input"
          placeholder="링크 별칭 (예: 친구 포트폴리오 공유)"
          value={name}
          onChange={(e) => setName(e.target.value)}
          style={{ minWidth: 220 }}
        />
        <select
          data-testid="share-link-expires-select"
          value={expiresDays}
          onChange={(e) => setExpiresDays(e.target.value)}
        >
          <option value="1">1일 후 만료</option>
          <option value="7">7일 후 만료</option>
          <option value="30">30일 후 만료</option>
          <option value="">만료 없음 (직접 폐기 전까지)</option>
        </select>
        <button
          type="button"
          className="primary"
          data-testid="share-link-create-button"
          disabled={loading}
          onClick={() => void createLink()}
        >
          <Link2 size={15} />
          <span>{loading ? "발급 중..." : "공유 링크 발급"}</span>
        </button>
      </div>

      {shareUrl && (
        <div
          className="card"
          data-testid="share-link-created-banner"
          style={{ marginTop: 14, background: "var(--ok-soft)", borderColor: "var(--ok-border)" }}
        >
          <div style={{ fontWeight: 600, color: "var(--ok)", marginBottom: 8 }}>
            새 공유 링크가 발급되었습니다 (전체 주소는 지금 한 번만 표시됩니다).
          </div>
          <div className="row" style={{ gap: 8 }}>
            <code
              data-testid="share-link-created-url"
              style={{
                background: "#fff",
                padding: "6px 10px",
                borderRadius: 6,
                border: "1px solid var(--bd)",
                fontSize: 12.5,
                wordBreak: "break-all",
                flex: 1,
              }}
            >
              {shareUrl}
            </code>
            <button type="button" className="btn-sm primary" data-testid="share-link-copy-button" onClick={() => void handleCopy()}>
              <Copy size={14} />
              <span>{copied ? "복사됨" : "복사"}</span>
            </button>
            <a href={shareUrl} target="_blank" rel="noreferrer" className="btn btn-sm">
              <ExternalLink size={14} />
              <span>열어보기</span>
            </a>
          </div>
        </div>
      )}

      {error && <p className="error" style={{ marginTop: 10 }}>{error}</p>}

      <div className="table-wrap" style={{ marginTop: 16 }}>
        <table>
          <thead>
            <tr>
              <th>별칭</th>
              <th>접두어</th>
              <th>기준액</th>
              <th>생성 시각</th>
              <th>만료 시각</th>
              <th>최근 열람</th>
              <th>상태</th>
              <th>작업</th>
            </tr>
          </thead>
          <tbody>
            {links.length === 0 ? (
              <tr>
                <td colSpan={8} className="muted" style={{ textAlign: "center", padding: 24 }}>
                  발급된 공유 링크가 없습니다.
                </td>
              </tr>
            ) : (
              links.map((lk) => {
                const isExpired = lk.expires_at ? new Date(lk.expires_at).getTime() <= Date.now() : false;
                const active = !lk.revoked_at && !isExpired;
                return (
                  <tr key={lk.id} data-testid={`share-link-row-${lk.id}`}>
                    <td><strong>{lk.name}</strong></td>
                    <td className="muted"><code>{lk.token_prefix}…</code></td>
                    <td className="muted">1,000만 원</td>
                    <td className="muted">{formatKstTime(lk.created_at)}</td>
                    <td className="muted">{lk.expires_at ? formatKstTime(lk.expires_at) : "무기한"}</td>
                    <td className="muted">{formatKstTime(lk.last_accessed_at)}</td>
                    <td>
                      <span className={`badge ${active ? "badge-ok" : ""}`}>
                        {lk.revoked_at ? "폐기됨" : isExpired ? "만료됨" : "활성"}
                      </span>
                    </td>
                    <td>
                      {!lk.revoked_at && (
                        <button
                          type="button"
                          className="btn-xs danger"
                          data-testid={`share-link-revoke-button-${lk.id}`}
                          onClick={() => void revokeLink(lk.id)}
                        >
                          <Trash2 size={12} />
                          <span>폐기</span>
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
