"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  fetchLockStatus,
  verifyLockPin,
  type LockStatus,
  type VerifyResult,
} from "@/lib/lock-api";
import { LockScreen } from "@/components/security/LockScreen";

const EXPIRY_KEY = "xyle.lock.expiry";
const ACTIVITY_EVENTS = ["mousemove", "mousedown", "keydown", "touchstart", "scroll", "wheel"] as const;

type LockContextValue = {
  status: LockStatus | null;
  isLockable: boolean;
  locked: boolean;
  lock: () => void;
  unlock: (pin: string) => Promise<VerifyResult>;
  refreshStatus: () => Promise<LockStatus | null>;
};

const LockContext = createContext<LockContextValue | null>(null);

export function useLock(): LockContextValue {
  const ctx = useContext(LockContext);
  if (!ctx) throw new Error("useLock must be used within <LockProvider>");
  return ctx;
}

function readExpiry(): number {
  if (typeof window === "undefined") return 0;
  const raw = window.localStorage.getItem(EXPIRY_KEY);
  const n = raw ? Number(raw) : 0;
  return Number.isFinite(n) ? n : 0;
}

function writeExpiry(ts: number): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(EXPIRY_KEY, String(ts));
}

export function LockProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<LockStatus | null>(null);
  const [locked, setLocked] = useState(false);
  const contentRef = useRef<HTMLDivElement | null>(null);

  const timeoutMsRef = useRef(900_000);
  const enabledRef = useRef(false);
  const lockedRef = useRef(false);
  const lastWriteRef = useRef(0);
  const initializedRef = useRef(false);

  useEffect(() => {
    lockedRef.current = locked;
  }, [locked]);

  const isLockable = !!(status?.enabled && status?.pin_set);

  const lock = useCallback(() => {
    if (!enabledRef.current) return;
    writeExpiry(0);
    setLocked(true);
  }, []);

  const bumpActivity = useCallback(() => {
    if (lockedRef.current || !enabledRef.current) return;
    const next = Date.now() + timeoutMsRef.current;
    // Throttle storage writes; the in-memory expiry still advances each tick.
    if (next - lastWriteRef.current > 2000) {
      writeExpiry(next);
      lastWriteRef.current = next;
    }
  }, []);

  const applyStatus = useCallback((s: LockStatus | null) => {
    setStatus(s);
    enabledRef.current = !!(s?.enabled && s?.pin_set);
    timeoutMsRef.current = Math.max(60, s?.lock_timeout_seconds ?? 900) * 1000;
    const firstRun = !initializedRef.current;
    initializedRef.current = true;

    if (!enabledRef.current) {
      setLocked(false);
      return;
    }
    // On the very first load, lock unless there is a still-valid unlock window.
    // Later refreshes (e.g. enabling the lock from settings) shouldn't kick an
    // already-active, unlocked user out — just (re)start the idle window.
    if (!firstRun && !lockedRef.current) {
      const next = Date.now() + timeoutMsRef.current;
      writeExpiry(next);
      lastWriteRef.current = next;
      return;
    }
    const expiry = readExpiry();
    if (!expiry || Date.now() >= expiry) {
      writeExpiry(0);
      setLocked(true);
    } else {
      setLocked(false);
    }
  }, []);

  const refreshStatus = useCallback(async () => {
    try {
      const s = await fetchLockStatus();
      applyStatus(s);
      return s;
    } catch {
      // If the backend is unreachable we fail open (no lock) so the UI is usable.
      applyStatus(null);
      return null;
    }
  }, [applyStatus]);

  const unlock = useCallback(async (pin: string): Promise<VerifyResult> => {
    const result = await verifyLockPin(pin);
    if (result.ok) {
      const next = Date.now() + timeoutMsRef.current;
      writeExpiry(next);
      lastWriteRef.current = next;
      setLocked(false);
    }
    return result;
  }, []);

  useEffect(() => {
    void refreshStatus();
  }, [refreshStatus]);

  // Idle watchdog: also catches sleep/wake since it checks wall-clock expiry.
  useEffect(() => {
    const interval = window.setInterval(() => {
      if (!enabledRef.current || lockedRef.current) return;
      const expiry = readExpiry();
      if (!expiry || Date.now() >= expiry) lock();
    }, 1000);
    return () => window.clearInterval(interval);
  }, [lock]);

  useEffect(() => {
    const handler = () => bumpActivity();
    for (const evt of ACTIVITY_EVENTS) {
      window.addEventListener(evt, handler, { passive: true });
    }
    const onVisible = () => {
      if (document.visibilityState !== "visible") return;
      if (!enabledRef.current || lockedRef.current) return;
      const expiry = readExpiry();
      if (!expiry || Date.now() >= expiry) lock();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      for (const evt of ACTIVITY_EVENTS) window.removeEventListener(evt, handler);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [bumpActivity, lock]);

  // Make everything behind the lock screen non-interactive and unfocusable.
  useEffect(() => {
    const el = contentRef.current;
    if (el) el.inert = locked;
    document.body.style.overflow = locked ? "hidden" : "";
    return () => {
      document.body.style.overflow = "";
    };
  }, [locked]);

  const value = useMemo<LockContextValue>(
    () => ({ status, isLockable, locked, lock, unlock, refreshStatus }),
    [status, isLockable, locked, lock, unlock, refreshStatus],
  );

  return (
    <LockContext.Provider value={value}>
      <div ref={contentRef}>{children}</div>
      {locked ? (
        <LockScreen
          onUnlock={unlock}
          cooldownSeconds={status?.cooldown_seconds ?? 0}
        />
      ) : null}
    </LockContext.Provider>
  );
}
