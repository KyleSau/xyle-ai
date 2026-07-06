"use client";

import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { ScreenLockSettings } from "@/components/security/ScreenLockSettings";
import type { ChatSession, AgentPermissionMode } from "@/lib/types";

type SettingsPanelProps = {
  session: ChatSession;
  onChange: (patch: Partial<ChatSession>) => void;
};

const MODELS = ["xyle-local", "qwen3.5:9b", "goekdenizguelmez/JOSIEFIED-Qwen3:8b-q4_k_m"];
const PROVIDERS = ["exile-ai", "ollama", "openai-compatible"];

export function SettingsPanel({ session, onChange }: SettingsPanelProps) {
  return (
    <div className="space-y-5 p-1">
      <section>
        <label className="mb-2 block text-xs font-medium uppercase tracking-wide text-zinc-500">Provider</label>
        <select
          className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100"
          value={session.provider}
          onChange={(e) => onChange({ provider: e.target.value })}
        >
          {PROVIDERS.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
      </section>

      <section>
        <label className="mb-2 block text-xs font-medium uppercase tracking-wide text-zinc-500">Model</label>
        <Input
          list="xyle-models"
          value={session.model}
          onChange={(e) => onChange({ model: e.target.value })}
          placeholder="Model name"
        />
        <datalist id="xyle-models">
          {MODELS.map((m) => (
            <option key={m} value={m} />
          ))}
        </datalist>
      </section>

      <section className="rounded-lg border border-zinc-800 px-3 py-3">
        <div className="text-sm text-zinc-200">Response tuning is automatic</div>
        <div className="mt-1 text-xs text-zinc-500">
          Xyle auto-detects the task type and response depth from your prompt and always
          reasons at high effort. No manual depth, mode, or effort settings needed.
        </div>
      </section>

      <section>
        <div className="mb-2 flex items-center justify-between">
          <label className="text-xs font-medium uppercase tracking-wide text-zinc-500">Temperature</label>
          <Badge variant="secondary">{session.temperature.toFixed(1)}</Badge>
        </div>
        <Slider
          min={0}
          max={1}
          step={0.1}
          value={session.temperature}
          onValueChange={(temperature) => onChange({ temperature })}
        />
      </section>

      <section className="flex items-center justify-between rounded-lg border border-zinc-800 px-3 py-3">
        <div>
          <div className="text-sm text-zinc-200">RAG</div>
          <div className="text-xs text-zinc-500">Search local knowledge base</div>
        </div>
        <Switch checked={session.ragEnabled} onCheckedChange={(ragEnabled) => onChange({ ragEnabled })} />
      </section>

      <section className="flex items-center justify-between rounded-lg border border-zinc-800 px-3 py-3">
        <div>
          <div className="text-sm text-zinc-200">Tools</div>
          <div className="text-xs text-zinc-500">Allow tool use during chat</div>
        </div>
        <Switch checked={session.toolsEnabled} onCheckedChange={(toolsEnabled) => onChange({ toolsEnabled })} />
      </section>

      <section className="flex items-center justify-between rounded-lg border border-zinc-800 px-3 py-3">
        <div>
          <div className="text-sm text-zinc-200">Developer mode</div>
          <div className="text-xs text-zinc-500">Show generation debug on each response</div>
        </div>
        <Switch checked={session.devMode} onCheckedChange={(devMode) => onChange({ devMode })} />
      </section>

      <section>
        <label className="mb-2 block text-xs font-medium uppercase tracking-wide text-zinc-500">Search web default</label>
        <div className="flex flex-wrap gap-2">
          {(["auto", "on", "off"] as const).map((mode) => (
            <button
              key={mode}
              type="button"
              onClick={() => onChange({ webSearchMode: mode })}
              className={`rounded-full px-3 py-1 text-xs capitalize ${
                session.webSearchMode === mode
                  ? "bg-zinc-700 text-zinc-100"
                  : "bg-zinc-800/80 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"
              }`}
            >
              {mode}
            </button>
          ))}
        </div>
      </section>

      <section>
        <label className="mb-2 block text-xs font-medium uppercase tracking-wide text-zinc-500">Agent permission mode</label>
        <select
          className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100"
          value={session.agentPermissionMode}
          onChange={(e) => onChange({ agentPermissionMode: e.target.value as AgentPermissionMode })}
        >
          <option value="read_only">Read only</option>
          <option value="workspace">Workspace</option>
          <option value="approval_required">Approval required</option>
          {session.devMode ? <option value="danger_full_access">Danger: full access</option> : null}
        </select>
      </section>

      <section>
        <label className="mb-2 block text-xs font-medium uppercase tracking-wide text-zinc-500">Agent max steps</label>
        <Input
          type="number"
          min={1}
          max={30}
          value={session.agentMaxSteps}
          onChange={(e) => onChange({ agentMaxSteps: Number(e.target.value) || 12 })}
        />
      </section>

      <ScreenLockSettings />
    </div>
  );
}
