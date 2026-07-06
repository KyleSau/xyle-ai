/**
 * Smoke test for response quality against the local Xyle backend.
 *
 * Usage:
 *   npx tsx scripts/test-response-quality.ts
 *
 * Requires backend at NEXT_PUBLIC_API_URL or http://127.0.0.1:8000
 */

const API_URL = process.env.NEXT_PUBLIC_API_URL || process.env.XYLE_API_URL || "http://127.0.0.1:8000";

const RECIPE_PROMPT =
  "Give me a detailed recipe for chipotle-style grilled chicken protein bowls.";

type GenerationMeta = {
  finish_reason?: string;
  char_count?: number;
};

type ChatResponse = {
  answer?: string;
  content?: string;
  generation?: GenerationMeta;
};

async function main(): Promise<void> {
  const payload = {
    message: RECIPE_PROMPT,
    reasoning_effort: "normal",
    tool_mode: "tools_off",
    stream: false,
    response_depth: "detailed",
    response_mode: "recipe",
    temperature: 0.6,
  };

  console.log(`POST ${API_URL}/api/chat`);
  const res = await fetch(`${API_URL}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Request failed (${res.status}): ${text.slice(0, 400)}`);
  }

  const data = (await res.json()) as ChatResponse;
  const text = (data.answer || data.content || "").trim();
  const lower = text.toLowerCase();
  const generation = data.generation || {};
  const finishReason = generation.finish_reason || "unknown";

  const checks: Array<{ name: string; pass: boolean }> = [
    { name: "length > 1500 chars", pass: text.length > 1500 },
    { name: 'contains "ingredients"', pass: lower.includes("ingredient") },
    { name: 'contains "marinade"', pass: lower.includes("marinad") },
    { name: 'contains "grill"', pass: lower.includes("grill") },
    {
      name: 'contains "storage" or "reheating"',
      pass: lower.includes("storage") || lower.includes("reheat"),
    },
    {
      name: 'finish_reason not "length" (unless very long)',
      pass: finishReason !== "length" || text.length > 3500,
    },
  ];

  console.log("\n--- Response quality smoke test ---");
  console.log(`Chars: ${text.length}`);
  console.log(`Finish reason: ${finishReason}`);
  console.log("");

  let failed = 0;
  for (const check of checks) {
    const status = check.pass ? "PASS" : "FAIL";
    console.log(`${status}  ${check.name}`);
    if (!check.pass) failed += 1;
  }

  if (failed > 0) {
    console.error(`\n${failed} check(s) failed.`);
    process.exit(1);
  }

  console.log("\nAll checks passed.");
}

main().catch((err) => {
  console.error(err instanceof Error ? err.message : err);
  process.exit(1);
});
