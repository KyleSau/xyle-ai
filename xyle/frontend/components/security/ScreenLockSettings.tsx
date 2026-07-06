"use client";

import { useState } from "react";
import { Lock, ShieldCheck } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { useLock } from "@/components/security/LockProvider";
import {
  changeLockPin,
  disableLock,
  setLockConfig,
  setLockPin,
} from "@/lib/lock-api";

const TIMEOUT_OPTIONS = [
  { label: "10 min", value: 600 },
  { label: "15 min", value: 900 },
  { label: "30 min", value: 1800 },
];

function isFourDigits(v: string): boolean {
  return /^\d{4}$/.test(v);
}

export function ScreenLockSettings() {
  const { status, lock, refreshStatus } = useLock();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Set / change PIN form
  const [currentPin, setCurrentPin] = useState("");
  const [newPin, setNewPin] = useState("");
  const [confirmPin, setConfirmPin] = useState("");

  const pinSet = !!status?.pin_set;
  const enabled = !!status?.enabled;
  const timeout = status?.lock_timeout_seconds ?? 900;

  async function run(action: () => Promise<unknown>, successMsg?: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
      await refreshStatus();
      if (successMsg) setNotice(successMsg);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSavePin() {
    if (!isFourDigits(newPin)) {
      setError("PIN must be exactly 4 digits.");
      return;
    }
    if (newPin !== confirmPin) {
      setError("PINs do not match.");
      return;
    }
    const apply = pinSet
      ? () => changeLockPin(currentPin, newPin)
      : () => setLockPin(newPin);
    await run(apply, pinSet ? "PIN changed." : "Screen lock enabled.");
    setCurrentPin("");
    setNewPin("");
    setConfirmPin("");
  }

  async function handleDisable() {
    if (!isFourDigits(currentPin)) {
      setError("Enter your current PIN to turn off the lock.");
      return;
    }
    await run(() => disableLock(currentPin), "Screen lock turned off.");
    setCurrentPin("");
    setNewPin("");
    setConfirmPin("");
  }

  return (
    <section className="space-y-3 rounded-lg border border-zinc-800 p-3">
      <div className="flex items-center gap-2">
        <Lock className="h-4 w-4 text-zinc-400" />
        <h3 className="text-xs font-medium uppercase tracking-wide text-zinc-400">Screen lock</h3>
        {pinSet ? (
          <span className="ml-auto inline-flex items-center gap-1 text-[11px] text-emerald-400">
            <ShieldCheck className="h-3.5 w-3.5" /> PIN set
          </span>
        ) : null}
      </div>

      <p className="text-xs text-zinc-500">
        Locks Xyle behind your 4-digit PIN after a period of inactivity. The PIN is hashed and
        verified on the server.
      </p>

      {pinSet ? (
        <>
          <div className="flex items-center justify-between rounded-md border border-zinc-800 px-3 py-2">
            <div>
              <div className="text-sm text-zinc-200">Auto-lock when idle</div>
              <div className="text-xs text-zinc-500">Lock automatically after inactivity</div>
            </div>
            <Switch
              checked={enabled}
              disabled={busy}
              onCheckedChange={(v) => run(() => setLockConfig({ enabled: v }))}
            />
          </div>

          <div>
            <label className="mb-1 block text-xs text-zinc-500">Lock after</label>
            <div className="flex flex-wrap gap-2">
              {TIMEOUT_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  disabled={busy}
                  onClick={() => run(() => setLockConfig({ lock_timeout_seconds: opt.value }))}
                  className={`rounded-full px-3 py-1 text-xs ${
                    timeout === opt.value
                      ? "bg-zinc-700 text-zinc-100"
                      : "bg-zinc-800/80 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <button
            type="button"
            disabled={busy}
            onClick={lock}
            className="w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-200 hover:bg-zinc-800 disabled:opacity-50"
          >
            Lock now
          </button>
        </>
      ) : null}

      <div className="space-y-2 border-t border-zinc-800 pt-3">
        <div className="text-xs font-medium text-zinc-400">
          {pinSet ? "Change PIN" : "Set a PIN"}
        </div>
        {pinSet ? (
          <Input
            type="password"
            inputMode="numeric"
            maxLength={4}
            placeholder="Current PIN"
            value={currentPin}
            onChange={(e) => setCurrentPin(e.target.value.replace(/\D/g, ""))}
          />
        ) : null}
        <Input
          type="password"
          inputMode="numeric"
          maxLength={4}
          placeholder={pinSet ? "New 4-digit PIN" : "4-digit PIN"}
          value={newPin}
          onChange={(e) => setNewPin(e.target.value.replace(/\D/g, ""))}
        />
        <Input
          type="password"
          inputMode="numeric"
          maxLength={4}
          placeholder="Confirm PIN"
          value={confirmPin}
          onChange={(e) => setConfirmPin(e.target.value.replace(/\D/g, ""))}
        />
        <div className="flex gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={handleSavePin}
            className="flex-1 rounded-md bg-sky-600 px-3 py-2 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
          >
            {pinSet ? "Update PIN" : "Enable lock"}
          </button>
          {pinSet ? (
            <button
              type="button"
              disabled={busy}
              onClick={handleDisable}
              className="rounded-md border border-red-900/60 bg-red-950/40 px-3 py-2 text-sm text-red-300 hover:bg-red-950/60 disabled:opacity-50"
            >
              Turn off
            </button>
          ) : null}
        </div>
      </div>

      {error ? <p className="text-xs text-red-400">{error}</p> : null}
      {notice ? <p className="text-xs text-emerald-400">{notice}</p> : null}
    </section>
  );
}
