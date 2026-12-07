"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { api, setUnauthorizedHandler } from "@/lib/api";
import { TokenStore } from "@/lib/auth";
import { clearStoredDisplayMode } from "@/contexts/PrivacyContext";
import type { SetupStatus } from "@/lib/types";

interface AuthState {
  loading: boolean;
  needsSetup: boolean;
  isAuthenticated: boolean;
  sessionExpired: boolean;
  signIn: (token: string) => void;
  logout: () => void;
  refreshSetupStatus: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [needsSetup, setNeedsSetup] = useState(false);
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [sessionExpired, setSessionExpired] = useState(false);

  const refreshSetupStatus = useCallback(async () => {
    try {
      const s = await api.get<SetupStatus>("/api/auth/setup-status");
      setNeedsSetup(s.needs_setup);
    } catch {
      /* backend unreachable: keep previous value */
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setIsAuthenticated(TokenStore.hasToken());
    void refreshSetupStatus();
  }, [refreshSetupStatus]);

  useEffect(() => {
    setUnauthorizedHandler((hadToken) => {
      clearStoredDisplayMode();
      setIsAuthenticated(false);
      if (hadToken) setSessionExpired(true);
      router.replace("/login");
    });
    return () => setUnauthorizedHandler(null);
  }, [router]);

  const signIn = useCallback((token: string) => {
    TokenStore.setToken(token);
    setIsAuthenticated(true);
    setSessionExpired(false);
    setNeedsSetup(false);
  }, []);
  const logout = useCallback(() => {
    TokenStore.clear();
    clearStoredDisplayMode();
    setIsAuthenticated(false);
    setSessionExpired(false);
    router.replace("/login");
  }, [router]);

  const value = useMemo(
    () => ({ loading, needsSetup, isAuthenticated, sessionExpired, signIn, logout, refreshSetupStatus }),
    [loading, needsSetup, isAuthenticated, sessionExpired, signIn, logout, refreshSetupStatus],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}

/** Protected route wrapper: redirects to /setup or /login as needed. */
export function AuthGuard({ children }: { children: ReactNode }) {
  const { loading, needsSetup, isAuthenticated } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (loading) return;
    if (needsSetup) router.replace("/setup");
    else if (!isAuthenticated) router.replace("/login");
  }, [loading, needsSetup, isAuthenticated, router, pathname]);

  if (loading || needsSetup || !isAuthenticated) {
    return <main data-testid="auth-guard-loading"><p className="muted">확인 중...</p></main>;
  }
  return <>{children}</>;
}
