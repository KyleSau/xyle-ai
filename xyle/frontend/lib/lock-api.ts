import { API_URL } from "@/lib/chat-api";

export type LockStatus = {
  pin_set: boolean;
  enabled: boolean;
  lock_timeout_seconds: number;
  cooldown_seconds: number;
};

export type VerifyResult = {
  ok: boolean;
  cooldown_seconds: number;
  attempts_remaining: number;
};

const BASE = `${API_URL}/api/security/lock`;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  const text = await res.text();
  let body: unknown = undefined;
  try {
    body = text ? JSON.parse(text) : undefined;
  } catch {
    body = undefined;
  }
  if (!res.ok) {
    const detail =
      body && typeof body === "object" && "detail" in body
        ? String((body as { detail: unknown }).detail)
        : `Request failed (${res.status})`;
    throw new Error(detail);
  }
  return body as T;
}

export function fetchLockStatus(): Promise<LockStatus> {
  return request<LockStatus>("/status");
}

export function verifyLockPin(pin: string): Promise<VerifyResult> {
  return request<VerifyResult>("/verify", {
    method: "POST",
    body: JSON.stringify({ pin }),
  });
}

export function setLockPin(pin: string, currentPin?: string): Promise<LockStatus> {
  return request<LockStatus>("/set-pin", {
    method: "POST",
    body: JSON.stringify({ pin, current_pin: currentPin ?? null }),
  });
}

export function changeLockPin(currentPin: string, newPin: string): Promise<LockStatus> {
  return request<LockStatus>("/change-pin", {
    method: "POST",
    body: JSON.stringify({ current_pin: currentPin, new_pin: newPin }),
  });
}

export function setLockConfig(opts: {
  enabled?: boolean;
  lock_timeout_seconds?: number;
  current_pin?: string;
}): Promise<LockStatus> {
  return request<LockStatus>("/config", {
    method: "POST",
    body: JSON.stringify({
      enabled: opts.enabled ?? null,
      lock_timeout_seconds: opts.lock_timeout_seconds ?? null,
      current_pin: opts.current_pin ?? null,
    }),
  });
}

export function disableLock(currentPin: string): Promise<LockStatus> {
  return request<LockStatus>("/disable", {
    method: "POST",
    body: JSON.stringify({ current_pin: currentPin }),
  });
}
