"use client";
import type { ReactNode } from "react";
import { AuthGuard } from "@/contexts/AuthContext";
import AppHeader from "./AppHeader";

export default function ProtectedShell({ children }: { children: ReactNode }) {
  return (
    <AuthGuard>
      <AppHeader />
      <main>{children}</main>
    </AuthGuard>
  );
}
