"use client";
import { useState } from "react";
import { Download, FileSpreadsheet, ShieldCheck } from "lucide-react";
import { ApiError, api } from "@/lib/api";

export default function BackupExportSection() {
  const [downloading, setDownloading] = useState<"json" | "csv" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const handleDownload = async (format: "json" | "csv") => {
    setDownloading(format);
    setError(null);
    setNotice(null);
    try {
      if (format === "json") {
        await api.downloadFile("/api/data/export?format=json", "minoport-backup.json");
        setNotice("JSON 전체 백업 파일 다운로드가 완료되었습니다.");
      } else {
        await api.downloadFile("/api/data/export?format=csv&target=all", "minoport-backup-csv.zip");
        setNotice("CSV 백업 ZIP 파일 다운로드가 완료되었습니다.");
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "백업 다운로드 중 오류가 발생했습니다.");
    } finally {
      setDownloading(null);
    }
  };

  return (
    <section className="card" data-testid="backup-export-section">
      <h2>전체 데이터 백업 내보내기</h2>
      <div className="card card-banner" style={{ padding: "10px 14px", marginBottom: 16 }}>
        <ShieldCheck size={16} style={{ flexShrink: 0 }} />
        <span>암호화된 증권사/거래소 API 키와 계좌번호 원문은 백업 파일에 포함되지 않습니다.</span>
      </div>
      <div className="row" style={{ gap: 10 }}>
        <button
          type="button"
          className="primary"
          data-testid="settings-export-json-btn"
          disabled={downloading !== null}
          onClick={() => void handleDownload("json")}
        >
          <Download size={15} />
          <span>{downloading === "json" ? "내보내는 중..." : "JSON 전체 백업 다운로드"}</span>
        </button>
        <button
          type="button"
          data-testid="settings-export-csv-btn"
          disabled={downloading !== null}
          onClick={() => void handleDownload("csv")}
        >
          <FileSpreadsheet size={15} />
          <span>{downloading === "csv" ? "내보내는 중..." : "CSV 백업 다운로드"}</span>
        </button>
      </div>
      {notice && <p className="ok" style={{ marginTop: 10 }}>{notice}</p>}
      {error && <p className="error" style={{ marginTop: 10 }}>{error}</p>}
    </section>
  );
}
