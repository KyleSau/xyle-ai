"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Delete, Lock } from "lucide-react";
import type { VerifyResult } from "@/lib/lock-api";

const PIN_LENGTH = 4;

type LockScreenProps = {
  onUnlock: (pin: string) => Promise<VerifyResult>;
  cooldownSeconds?: number;
};

export function LockScreen({ onUnlock, cooldownSeconds = 0 }: LockScreenProps) {
  const [pin, setPin] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [cooldown, setCooldown] = useState(cooldownSeconds);
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);

  useEffect(() => {
    setCooldown(cooldownSeconds);
  }, [cooldownSeconds]);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = window.setInterval(() => {
      setCooldown((c) => (c <= 1 ? 0 : c - 1));
    }, 1000);
    return () => window.clearInterval(t);
  }, [cooldown]);

  const submit = useCallback(
    async (candidate: string) => {
      if (submittingRef.current) return;
      submittingRef.current = true;
      setSubmitting(true);
      setError(null);
      try {
        const result = await onUnlock(candidate);
        if (!result.ok) {
          setPin("");
          if (result.cooldown_seconds > 0) {
            setCooldown(result.cooldown_seconds);
            setError("Too many attempts. Try again later.");
          } else {
            setError(
              result.attempts_remaining > 0
                ? `Incorrect PIN. ${result.attempts_remaining} attempt${
                    result.attempts_remaining === 1 ? "" : "s"
                  } left.`
                : "Incorrect PIN.",
            );
          }
        }
      } catch (err) {
        setPin("");
        setError(err instanceof Error ? err.message : "Could not verify PIN.");
      } finally {
        submittingRef.current = false;
        setSubmitting(false);
      }
    },
    [onUnlock],
  );

  const append = useCallback(
    (digit: string) => {
      if (cooldown > 0 || submittingRef.current) return;
      setError(null);
      setPin((prev) => {
        if (prev.length >= PIN_LENGTH) return prev;
        const next = prev + digit;
        if (next.length === PIN_LENGTH) void submit(next);
        return next;
      });
    },
    [cooldown, submit],
  );

  const backspace = useCallback(() => {
    if (submittingRef.current) return;
    setPin((prev) => prev.slice(0, -1));
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key >= "0" && e.key <= "9") {
        e.preventDefault();
        append(e.key);
      } else if (e.key === "Backspace") {
        e.preventDefault();
        backspace();
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [append, backspace]);

  const disabled = cooldown > 0 || submitting;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Screen locked"
      className="fixed inset-0 z-[2147483647] flex items-center justify-center bg-[#06060a] text-zinc-100"
      style={{ backdropFilter: "blur(24px)" }}
    >
      <div className="flex w-[20rem] max-w-[90vw] flex-col items-center gap-7 px-6 py-8">
        <div className="flex h-14 w-14 items-center justify-center rounded-full border border-zinc-700 bg-zinc-900">
          <Lock className="h-6 w-6 text-zinc-300" />
        </div>

        <div className="text-center">
          <h1 className="text-lg font-semibold tracking-wide">Xyle is locked</h1>
          <p className="mt-1 text-sm text-zinc-500">Enter your PIN to continue</p>
        </div>

        <div className="flex items-center gap-4" aria-hidden>
          {Array.from({ length: PIN_LENGTH }).map((_, i) => (
            <span
              key={i}
              className={`h-3.5 w-3.5 rounded-full border transition-colors ${
                i < pin.length ? "border-sky-400 bg-sky-400" : "border-zinc-600 bg-transparent"
              }`}
            />
          ))}
        </div>

        <div className="h-5 text-center text-xs">
          {cooldown > 0 ? (
            <span className="text-amber-400">Locked out — try again in {cooldown}s</span>
          ) : error ? (
            <span className="text-red-400">{error}</span>
          ) : null}
        </div>

        <div className="grid grid-cols-3 gap-3">
          {["1", "2", "3", "4", "5", "6", "7", "8", "9"].map((d) => (
            <KeypadButton key={d} label={d} onClick={() => append(d)} disabled={disabled} />
          ))}
          <div />
          <KeypadButton label="0" onClick={() => append("0")} disabled={disabled} />
          <KeypadButton
            label={<Delete className="h-5 w-5" />}
            onClick={backspace}
            disabled={submitting}
            ariaLabel="Delete"
          />
        </div>
      </div>
    </div>
  );
}

function KeypadButton({
  label,
  onClick,
  disabled,
  ariaLabel,
}: {
  label: React.ReactNode;
  onClick: () => void;
  disabled?: boolean;
  ariaLabel?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={ariaLabel}
      className="flex h-16 w-16 items-center justify-center rounded-full border border-zinc-700 bg-zinc-900/70 text-xl font-medium text-zinc-100 transition hover:bg-zinc-800 active:scale-95 disabled:cursor-not-allowed disabled:opacity-40"
    >
      {label}
    </button>
  );
}
