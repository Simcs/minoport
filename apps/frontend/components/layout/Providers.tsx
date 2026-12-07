"use client";
import type { ReactNode } from "react";
import { AuthProvider } from "@/contexts/AuthContext";
import { PrivacyProvider } from "@/contexts/PrivacyContext";

export default function Providers({ children }: { children: ReactNode }) {
  return (
    <AuthProvider>
      <PrivacyProvider>{children}</PrivacyProvider>
    </AuthProvider>
  );
}
