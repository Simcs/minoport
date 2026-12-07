"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export type DisplayMode = "masked" | "obfuscated" | "visible";

/** 공유(Obfuscate) 모드 기준 총 평가금: 1,000만 원 */
export const OBFUSCATE_TARGET_KRW = 10_000_000;

export const PRIVACY_STORAGE_KEY = "minoport:privacy_display_mode";
const PRIVACY_RESET_EVENT = "minoport:privacy-reset";

function readStoredDisplayMode(): DisplayMode {
  if (typeof window === "undefined") return "masked";
  try {
    const raw = window.sessionStorage.getItem(PRIVACY_STORAGE_KEY);
    if (raw === "visible" || raw === "obfuscated" || raw === "masked") return raw;
  } catch {
    // sessionStorage 접근 불가 환경에서는 기본 가림 모드 사용
  }
  return "masked";
}

function writeStoredDisplayMode(mode: DisplayMode): void {
  if (typeof window === "undefined") return;
  try {
    if (mode === "masked") {
      window.sessionStorage.removeItem(PRIVACY_STORAGE_KEY);
    } else {
      window.sessionStorage.setItem(PRIVACY_STORAGE_KEY, mode);
    }
  } catch {
    // ignore storage errors
  }
}

export function clearStoredDisplayMode(): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.removeItem(PRIVACY_STORAGE_KEY);
  } catch {
    // ignore storage errors
  }
  window.dispatchEvent(new CustomEvent(PRIVACY_RESET_EVENT));
}

interface PrivacyState {
  hydrated: boolean;
  displayMode: DisplayMode;
  isMasked: boolean;
  isObfuscated: boolean;
  scaleFactor: number;
  realTotalEvalKrw: number | null;
  revealedIds: Set<string>;
  toggleGlobalMask: () => void;
  setGlobalMask: (masked: boolean) => void;
  setDisplayMode: (mode: DisplayMode) => void;
  toggleObfuscate: () => void;
  setRealTotalEvalKrw: (totalEval: number | null) => void;
  scaleNumber: (value: number | string | null | undefined, fallbackTotalEval?: number | null) => number;
  toggleItemReveal: (id: string) => void;
}

const PrivacyContext = createContext<PrivacyState | null>(null);

export function PrivacyProvider({ children }: { children: ReactNode }) {
  const [hydrated, setHydrated] = useState(false);
  const [displayMode, setDisplayModeState] = useState<DisplayMode>("masked");
  const [realTotalEvalKrw, setRealTotalEvalKrwState] = useState<number | null>(null);
  const [revealedIds, setRevealedIds] = useState<Set<string>>(new Set());

  useEffect(() => {
    setDisplayModeState(readStoredDisplayMode());
    setHydrated(true);

    const onReset = () => {
      setDisplayModeState("masked");
      setRevealedIds(new Set());
    };
    window.addEventListener(PRIVACY_RESET_EVENT, onReset);
    return () => window.removeEventListener(PRIVACY_RESET_EVENT, onReset);
  }, []);

  const setDisplayMode = useCallback((mode: DisplayMode) => {
    setDisplayModeState(mode);
    writeStoredDisplayMode(mode);
    if (mode === "masked") setRevealedIds(new Set());
  }, []);

  const toggleGlobalMask = useCallback(() => {
    setDisplayModeState((prev) => {
      const next: DisplayMode = prev === "masked" ? "visible" : "masked";
      writeStoredDisplayMode(next);
      if (next === "masked") setRevealedIds(new Set());
      return next;
    });
  }, []);

  const setGlobalMask = useCallback((masked: boolean) => {
    const next: DisplayMode = masked ? "masked" : "visible";
    setDisplayModeState(next);
    writeStoredDisplayMode(next);
    if (masked) setRevealedIds(new Set());
  }, []);

  const toggleObfuscate = useCallback(() => {
    setDisplayModeState((prev) => {
      const next: DisplayMode = prev === "obfuscated" ? "masked" : "obfuscated";
      writeStoredDisplayMode(next);
      if (next === "masked") setRevealedIds(new Set());
      return next;
    });
  }, []);

  const setRealTotalEvalKrw = useCallback((totalEval: number | null) => {
    if (totalEval !== null && Number.isFinite(totalEval) && totalEval > 0) {
      setRealTotalEvalKrwState(totalEval);
    }
  }, []);

  const toggleItemReveal = useCallback((id: string) => {
    setRevealedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  const isMasked = displayMode === "masked";
  const isObfuscated = displayMode === "obfuscated";
  const scaleFactor =
    isObfuscated && realTotalEvalKrw && realTotalEvalKrw > 0
      ? OBFUSCATE_TARGET_KRW / realTotalEvalKrw
      : 1;

  const scaleNumber = useCallback(
    (value: number | string | null | undefined, fallbackTotalEval?: number | null): number => {
      const n = Number(value ?? 0);
      if (!Number.isFinite(n)) return 0;
      if (!isObfuscated) return n;
      const base =
        realTotalEvalKrw && realTotalEvalKrw > 0
          ? realTotalEvalKrw
          : fallbackTotalEval && fallbackTotalEval > 0
            ? fallbackTotalEval
            : null;
      if (!base) return n;
      return n * (OBFUSCATE_TARGET_KRW / base);
    },
    [isObfuscated, realTotalEvalKrw]
  );

  const value = useMemo(
    () => ({
      hydrated,
      displayMode,
      isMasked,
      isObfuscated,
      scaleFactor,
      realTotalEvalKrw,
      revealedIds,
      toggleGlobalMask,
      setGlobalMask,
      setDisplayMode,
      toggleObfuscate,
      setRealTotalEvalKrw,
      scaleNumber,
      toggleItemReveal,
    }),
    [
      hydrated,
      displayMode,
      isMasked,
      isObfuscated,
      scaleFactor,
      realTotalEvalKrw,
      revealedIds,
      toggleGlobalMask,
      setGlobalMask,
      setDisplayMode,
      toggleObfuscate,
      setRealTotalEvalKrw,
      scaleNumber,
      toggleItemReveal,
    ]
  );

  return <PrivacyContext.Provider value={value}>{children}</PrivacyContext.Provider>;
}

export function usePrivacy(): PrivacyState {
  const ctx = useContext(PrivacyContext);
  if (!ctx) throw new Error("usePrivacy must be used within PrivacyProvider");
  return ctx;
}
