"use client";
import { useState } from "react";
import ProtectedShell from "@/components/layout/ProtectedShell";
import PortfolioConfigSection from "@/components/settings/PortfolioConfigSection";
import AccountCredentialSection from "@/components/settings/AccountCredentialSection";
import SheetImportSection from "@/components/settings/SheetImportSection";
import SecurityTokenSection from "@/components/settings/SecurityTokenSection";
import BackupExportSection from "@/components/settings/BackupExportSection";
import ShareLinkSection from "@/components/settings/ShareLinkSection";

const TABS = [
  { key: "portfolios", label: "포트폴리오" },
  { key: "accounts", label: "계좌·자격증명" },
  { key: "import", label: "시트 이관" },
  { key: "share", label: "외부 공유" },
  { key: "export", label: "백업 내보내기" },
  { key: "security", label: "보안·토큰" },
] as const;
type TabKey = (typeof TABS)[number]["key"];

export default function SettingsPage() {
  const [tab, setTab] = useState<TabKey>("portfolios");
  return (
    <ProtectedShell>
      <h1>설정</h1>
      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} data-testid={`settings-tab-${t.key}`} onClick={() => setTab(t.key)}>
            {t.label}
          </button>
        ))}
      </div>
      {tab === "portfolios" && <PortfolioConfigSection />}
      {tab === "accounts" && <AccountCredentialSection />}
      {tab === "import" && <SheetImportSection />}
      {tab === "share" && <ShareLinkSection />}
      {tab === "export" && <BackupExportSection />}
      {tab === "security" && <SecurityTokenSection />}
    </ProtectedShell>
  );
}
