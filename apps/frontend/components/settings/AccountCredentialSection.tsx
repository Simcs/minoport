"use client";
import { useCallback, useEffect, useState } from "react";
import { Edit3 } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { Account, AccountType, Credential, Provider, SyncMode, VerifyResult } from "@/lib/types";

const PROVIDERS: { v: Provider; l: string }[] = [
  { v: "KIS_REAL", l: "KIS 실전" }, { v: "KIS_PAPER", l: "KIS 모의투자" }, { v: "UPBIT", l: "업비트" },
];
const STATUS_LABEL = { SUCCESS: "성공", FAILED: "실패", UNVERIFIED: "미검증" } as const;
const ACCOUNT_TYPES: AccountType[] = ["BROKERAGE", "ISA", "PENSION", "CMA", "GOLD_SPOT", "CRYPTO"];
const MODES: SyncMode[] = ["FULL_AUTO", "SYNC_ONLY", "MANUAL"];

export default function AccountCredentialSection() {
  const [creds, setCreds] = useState<Credential[]>([]);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [verifying, setVerifying] = useState<number | null>(null);
  const [verifyMsg, setVerifyMsg] = useState<Record<number, string>>({});

  const [provider, setProvider] = useState<Provider>("KIS_REAL");
  const [label, setLabel] = useState("");
  const [appKey, setAppKey] = useState("");
  const [appSecret, setAppSecret] = useState("");

  const [accName, setAccName] = useState("");
  const [institution, setInstitution] = useState("");
  const [accType, setAccType] = useState<AccountType>("BROKERAGE");
  const [syncMode, setSyncMode] = useState<SyncMode>("MANUAL");
  const [credId, setCredId] = useState("");
  const [accNumber, setAccNumber] = useState("");

  // 기존 계좌 수정 모달 상태
  const [editingAccount, setEditingAccount] = useState<Account | null>(null);
  const [editName, setEditName] = useState("");
  const [editInstitution, setEditInstitution] = useState("");
  const [editType, setEditType] = useState<AccountType>("BROKERAGE");
  const [editSyncMode, setEditSyncMode] = useState<SyncMode>("MANUAL");
  const [editCredId, setEditCredId] = useState("");
  const [editAccNumber, setEditAccNumber] = useState("");
  const [editActive, setEditActive] = useState(true);
  const [savingEdit, setSavingEdit] = useState(false);

  const load = useCallback(async () => {
    try {
      const [c, a] = await Promise.all([api.get<Credential[]>("/api/credentials"), api.get<Account[]>("/api/accounts")]);
      setCreds(c); setAccounts(a);
    } catch (e) { setError(e instanceof ApiError ? e.message : "조회 실패"); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const needsCred = syncMode !== "MANUAL";
  const isKisSelected = creds.find((c) => String(c.id) === credId)?.provider.startsWith("KIS") ?? false;

  const editNeedsCred = editSyncMode !== "MANUAL";
  const editIsKisSelected = creds.find((c) => String(c.id) === editCredId)?.provider.startsWith("KIS") ?? false;

  async function saveCredential() {
    setError(null); setNotice(null);
    if (!label.trim() || !appKey || !appSecret) { setError("별칭, App Key, App Secret을 모두 입력하세요."); return; }
    try {
      await api.post("/api/credentials", { provider, label: label.trim(), app_key: appKey, app_secret: appSecret });
      setLabel(""); setAppKey(""); setAppSecret("");
      setNotice("자격증명이 암호화되어 저장되었습니다.");
      await load();
    } catch (e) { setError(e instanceof ApiError ? e.message : "저장 실패"); }
  }
  async function verify(id: number) {
    setVerifying(id);
    try {
      const r = await api.post<VerifyResult>(`/api/credentials/${id}/verify`);
      setVerifyMsg((m) => ({ ...m, [id]: `${r.success ? "성공" : "실패"}${r.message ? `: ${r.message}` : ""}` }));
      await load();
    } catch (e) { setVerifyMsg((m) => ({ ...m, [id]: `실패: ${e instanceof ApiError ? e.message : "오류"}` })); }
    finally { setVerifying(null); }
  }
  async function deleteCredential(id: number) {
    setError(null); setNotice(null);
    try { await api.del(`/api/credentials/${id}`); await load(); } catch (e) { setError(e instanceof ApiError ? e.message : "삭제 실패"); }
  }
  async function saveAccount() {
    setError(null); setNotice(null);
    if (!accName.trim() || !institution.trim()) { setError("계좌명과 금융기관명을 입력하세요."); return; }
    if (needsCred && !credId) { setError("자동/조회 모드는 자격증명을 선택해야 합니다."); return; }
    if (needsCred && isKisSelected && !accNumber.trim()) { setError("KIS 계좌번호를 입력하세요."); return; }
    try {
      await api.post("/api/accounts", {
        name: accName.trim(), institution_name: institution.trim(), account_type: accType, sync_mode: syncMode,
        credential_id: needsCred ? Number(credId) : null,
        account_number: needsCred && isKisSelected ? accNumber.trim() : null,
      });
      setAccName(""); setInstitution(""); setAccNumber("");
      setNotice("계좌가 추가되었습니다.");
      await load();
    } catch (e) { setError(e instanceof ApiError ? e.message : "저장 실패"); }
  }
  function openEditAccount(a: Account) {
    setError(null); setNotice(null);
    setEditingAccount(a);
    setEditName(a.name);
    setEditInstitution(a.institution_name);
    setEditType(a.account_type);
    setEditSyncMode(a.sync_mode);
    setEditCredId(a.credential_id ? String(a.credential_id) : "");
    setEditAccNumber("");
    setEditActive(a.is_active);
  }
  async function saveEditAccount() {
    if (!editingAccount) return;
    setError(null); setNotice(null);
    if (!editName.trim() || !editInstitution.trim()) { setError("계좌명과 금융기관명을 입력하세요."); return; }
    if (editNeedsCred && !editCredId) { setError("자동/조회 모드는 자격증명을 선택해야 합니다."); return; }
    if (editNeedsCred && editIsKisSelected && !editAccNumber.trim() && !editingAccount.account_number_masked) {
      setError("KIS 계좌번호를 입력하세요.");
      return;
    }
    setSavingEdit(true);
    try {
      const payload: Record<string, unknown> = {
        name: editName.trim(),
        institution_name: editInstitution.trim(),
        account_type: editType,
        sync_mode: editSyncMode,
        credential_id: editNeedsCred ? Number(editCredId) : null,
        is_active: editActive,
      };
      if (editNeedsCred && editIsKisSelected && editAccNumber.trim()) {
        payload.account_number = editAccNumber.trim();
      }
      await api.put(`/api/accounts/${editingAccount.id}`, payload);
      setEditingAccount(null);
      setNotice("계좌 설정이 저장되었습니다. 상단 '수동 동기화'를 눌러 즉시 잔고를 동기화할 수 있습니다.");
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "계좌 수정 실패");
    } finally {
      setSavingEdit(false);
    }
  }
  async function deleteAccount(a: Account) {
    setError(null); setNotice(null);
    try { await api.del(`/api/accounts/${a.id}`); await load(); }
    catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setError("하위 종목이 연결된 계좌는 삭제할 수 없습니다. '비활성화'로 전환하세요.");
      } else setError(e instanceof ApiError ? e.message : "삭제 실패");
    }
  }
  async function toggleActive(a: Account) {
    setError(null); setNotice(null);
    try { await api.put(`/api/accounts/${a.id}`, { is_active: !a.is_active }); await load(); }
    catch (e) { setError(e instanceof ApiError ? e.message : "상태 변경 실패"); }
  }

  const credLabelById = (id: number | null) =>
    id ? (creds.find((c) => c.id === id)?.label ?? `#${id}`) : "-";

  return (
    <section data-testid="account-credential-section">
      <div className="card">
        <h2>브로커 자격증명</h2>
        <div className="row">
          <select data-testid="credential-provider-select" value={provider} onChange={(e) => setProvider(e.target.value as Provider)}>
            {PROVIDERS.map((p) => <option key={p.v} value={p.v}>{p.l}</option>)}
          </select>
          <input data-testid="credential-label-input" placeholder="별칭 (예: 내 업비트)" value={label} onChange={(e) => setLabel(e.target.value)} />
          <input data-testid="credential-app-key-input" placeholder="App Key / Access Key" value={appKey} onChange={(e) => setAppKey(e.target.value)} autoComplete="off" />
          <input data-testid="credential-app-secret-input" type="password" placeholder="App Secret / Secret Key" value={appSecret} onChange={(e) => setAppSecret(e.target.value)} autoComplete="off" />
          <button type="button" className="primary" data-testid="credential-save-button" onClick={saveCredential}>저장</button>
        </div>
        <div className="table-wrap" style={{ marginTop: 14 }}>
          <table>
            <thead>
              <tr><th>별칭</th><th>브로커</th><th>마스킹 키</th><th>상태</th><th>작업</th></tr>
            </thead>
            <tbody>
              {creds.map((c) => (
                <tr key={c.id} data-testid={`credential-row-${c.id}`}>
                  <td><strong>{c.label}</strong></td>
                  <td><span className="badge">{c.provider}</span></td>
                  <td className="muted">{c.masked_app_key}</td>
                  <td data-testid={`credential-status-${c.id}`}>
                    <span className={`badge ${c.last_verify_status === "SUCCESS" ? "badge-ok" : c.last_verify_status === "FAILED" ? "badge-err" : ""}`}>
                      {STATUS_LABEL[c.last_verify_status] ?? "미검증"}
                    </span>
                  </td>
                  <td>
                    <div className="row-nowrap">
                      <button type="button" className="btn-xs" disabled={verifying === c.id} data-testid={`credential-verify-button-${c.id}`} onClick={() => verify(c.id)}>
                        {verifying === c.id ? "확인 중..." : "연동 테스트"}
                      </button>
                      <button type="button" className="btn-xs danger" data-testid={`credential-delete-button-${c.id}`} onClick={() => deleteCredential(c.id)}>삭제</button>
                      {verifyMsg[c.id] && <span className="muted" style={{ fontSize: 12 }} data-testid={`credential-verify-message-${c.id}`}>{verifyMsg[c.id]}</span>}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <h2>계좌</h2>
        <div className="row">
          <input data-testid="account-name-input" placeholder="계좌명" value={accName} onChange={(e) => setAccName(e.target.value)} />
          <input data-testid="account-institution-input" placeholder="금융기관명" value={institution} onChange={(e) => setInstitution(e.target.value)} />
          <select data-testid="account-type-select" value={accType} onChange={(e) => setAccType(e.target.value as AccountType)}>
            {ACCOUNT_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
          <select data-testid="account-sync-mode-select" value={syncMode} onChange={(e) => setSyncMode(e.target.value as SyncMode)}>
            {MODES.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
          {needsCred && (
            <select data-testid="account-credential-select" value={credId} onChange={(e) => setCredId(e.target.value)}>
              <option value="">자격증명 선택</option>
              {creds.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
            </select>
          )}
          {needsCred && isKisSelected && (
            <input data-testid="account-number-input" placeholder="계좌번호 (10자리)" value={accNumber} onChange={(e) => setAccNumber(e.target.value)} autoComplete="off" />
          )}
          <button type="button" className="primary" data-testid="account-save-button" onClick={saveAccount}>저장</button>
        </div>
        <div className="table-wrap" style={{ marginTop: 14 }}>
          <table>
            <thead>
              <tr><th>계좌명</th><th>금융기관</th><th>연동 모드</th><th>연결 자격증명</th><th>계좌번호</th><th>상태</th><th>작업</th></tr>
            </thead>
            <tbody>
              {accounts.map((a) => (
                <tr key={a.id} data-testid={`account-row-${a.id}`}>
                  <td><strong>{a.name}</strong></td>
                  <td className="muted">{a.institution_name}</td>
                  <td>
                    <span className={`badge ${a.sync_mode === "FULL_AUTO" ? "badge-manual" : a.sync_mode === "SYNC_ONLY" ? "badge-ok" : ""}`}>
                      {a.sync_mode}
                    </span>
                  </td>
                  <td className="muted">{credLabelById(a.credential_id)}</td>
                  <td className="muted">{a.account_number_masked ?? "-"}</td>
                  <td><span className={`badge ${a.is_active ? "badge-ok" : ""}`}>{a.is_active ? "활성" : "비활성"}</span></td>
                  <td>
                    <div className="row-nowrap">
                      <button type="button" className="btn-xs" data-testid={`account-edit-button-${a.id}`} onClick={() => openEditAccount(a)}>
                        <Edit3 size={12} />
                        <span>수정</span>
                      </button>
                      <button type="button" className="btn-xs" data-testid={`account-deactivate-button-${a.id}`} onClick={() => toggleActive(a)}>
                        {a.is_active ? "비활성화" : "활성화"}
                      </button>
                      <button type="button" className="btn-xs danger" data-testid={`account-delete-button-${a.id}`} onClick={() => deleteAccount(a)}>삭제</button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {notice && <p className="ok">{notice}</p>}
      {error && <p className="error" role="alert" data-testid="account-credential-error">{error}</p>}

      {editingAccount && (
        <div className="modal-backdrop">
          <div className="modal-card" data-testid="account-edit-modal">
            <h3 style={{ marginTop: 0 }}>계좌 수정 — {editingAccount.name}</h3>
            <label>
              계좌명 (표시 별칭)
              <input data-testid="account-edit-name-input" value={editName} onChange={(e) => setEditName(e.target.value)} />
            </label>
            <label>
              금융기관명
              <input data-testid="account-edit-institution-input" value={editInstitution} onChange={(e) => setEditInstitution(e.target.value)} />
            </label>
            <label>
              계좌 유형
              <select data-testid="account-edit-type-select" value={editType} onChange={(e) => setEditType(e.target.value as AccountType)}>
                {ACCOUNT_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </label>
            <label>
              연동 모드
              <select data-testid="account-edit-sync-mode-select" value={editSyncMode} onChange={(e) => setEditSyncMode(e.target.value as SyncMode)}>
                <option value="MANUAL">MANUAL (수동 관리)</option>
                <option value="SYNC_ONLY">SYNC_ONLY (잔고 자동 조회만)</option>
                <option value="FULL_AUTO">FULL_AUTO (자동 조회 + 자동 주문)</option>
              </select>
            </label>
            {editNeedsCred && (
              <label>
                연결할 자격증명
                <select data-testid="account-edit-credential-select" value={editCredId} onChange={(e) => setEditCredId(e.target.value)}>
                  <option value="">자격증명 선택</option>
                  {creds.map((c) => <option key={c.id} value={c.id}>{c.label} ({c.provider})</option>)}
                </select>
              </label>
            )}
            {editNeedsCred && editIsKisSelected && (
              <label>
                KIS 계좌번호 (10자리)
                <input
                  data-testid="account-edit-number-input"
                  placeholder={editingAccount.account_number_masked ? `변경 시 입력 (현재 ${editingAccount.account_number_masked})` : "계좌번호 10자리"}
                  value={editAccNumber}
                  onChange={(e) => setEditAccNumber(e.target.value)}
                  autoComplete="off"
                />
              </label>
            )}
            <div className="row" style={{ justifyContent: "flex-end", marginTop: 16 }}>
              <button type="button" onClick={() => setEditingAccount(null)} disabled={savingEdit}>취소</button>
              <button type="button" className="primary" data-testid="account-edit-save-button" disabled={savingEdit} onClick={() => void saveEditAccount()}>
                {savingEdit ? "저장 중..." : "변경 저장"}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
