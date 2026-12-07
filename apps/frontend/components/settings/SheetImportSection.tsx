"use client";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { ImportMode, SheetImportResult, SheetPreview } from "@/lib/types";

export default function SheetImportSection() {
  const [file, setFile] = useState<File | null>(null);
  const [mode, setMode] = useState<ImportMode>("REPLACE");
  const [preview, setPreview] = useState<SheetPreview | null>(null);
  const [importing, setImporting] = useState(false);
  const [result, setResult] = useState<SheetImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  function form(): FormData {
    const fd = new FormData();
    if (file) fd.append("file", file);
    return fd;
  }
  async function runPreview() {
    if (!file) { setError("파일을 선택하세요."); return; }
    setError(null); setResult(null);
    try { setPreview(await api.upload<SheetPreview>("/api/data/sheet-import/preview", form())); }
    catch (e) { setPreview(null); setError(e instanceof ApiError ? e.message : "미리보기 실패"); }
  }
  async function runImport() {
    if (!file) return;
    setImporting(true); setError(null);
    const fd = form(); fd.append("mode", mode);
    try { setResult(await api.upload<SheetImportResult>("/api/data/sheet-import/execute", fd)); }
    catch (e) { setError(e instanceof ApiError ? e.message : "이관 실패"); }
    finally { setImporting(false); }
  }
  const hasErrors = (preview?.errors?.length ?? 0) > 0;

  return (
    <section className="card" data-testid="sheet-import-section">
      <h2>구글 시트 이관</h2>
      <div className="row">
        <input data-testid="sheet-import-file-input" type="file" accept=".xlsx,.csv" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setPreview(null); setResult(null); }} />
        <button type="button" data-testid="sheet-import-preview-button" onClick={runPreview}>미리보기 분석</button>
      </div>
      {preview && (
        <div data-testid="sheet-import-preview" style={{ marginTop: 14 }}>
          <div className="table-wrap">
            <table>
              <thead><tr><th>포트폴리오</th><th>자산군 세팅비중</th></tr></thead>
              <tbody>
                {(preview.portfolios ?? []).map((p, i) => (
                  <tr key={i}><td><strong>{p.name}</strong></td><td>{(p.asset_classes ?? []).map((c) => `${c.name} ${c.target_weight_pct}%`).join(", ")}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>월별 스냅샷: {preview.snapshot_count ?? 0}건</p>
          {(preview.warnings ?? []).map((w, i) => <p key={i} className="muted">경고: {w}</p>)}
          {(preview.errors ?? []).map((w, i) => <p key={i} className="error">오류: {w}</p>)}
          <div className="row">
            <select data-testid="sheet-import-mode-select" value={mode} onChange={(e) => setMode(e.target.value as ImportMode)}>
              <option value="REPLACE">초기화 후 덮어쓰기 (과거 매매이력 보존)</option>
              <option value="UPSERT">병합 갱신</option>
            </select>
            <button type="button" className="primary" disabled={hasErrors || importing} data-testid="sheet-import-execute-button" onClick={runImport}>이관 실행</button>
          </div>
        </div>
      )}
      {result && <pre data-testid="sheet-import-result">{JSON.stringify(result.summary ?? result, null, 2)}</pre>}
      {error && <p className="error" role="alert" data-testid="sheet-import-error">{error}</p>}
    </section>
  );
}
