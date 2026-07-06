# Response quality manual eval prompts

Use these prompts to manually verify Xyle produces full, helpful answers.

Recommended settings:
- Response depth: **detailed** or **deep_dive**
- Task mode: match the prompt (or leave on **general** to test auto-detection)
- Developer mode: **on** (inspect finish reason, token limits, auto-detected mode)

---

## 1. Chipotle-style grilled chicken protein bowls

**Prompt**

> Give me a detailed recipe for chipotle-style grilled chicken protein bowls.

**Expected coverage**

- Marinade with amounts
- Grill temperature
- Internal chicken temperature
- Visual cues
- Rice
- Beans
- Fajita veggies
- Assembly
- Storage
- Reheating
- Common mistakes

---

## 2. Derived tables in SQL

**Prompt**

> Explain derived tables in SQL.

**Expected coverage**

- Simple definition
- Example query
- Why use one
- Comparison to CTE / subquery / temp table
- Common mistakes

---

## 3. Short local LLM answers

**Prompt**

> Help me debug why my local LLM gives short answers even with max_tokens 4096.

**Expected coverage**

- max_tokens vs actual generation explanation
- Stop sequences
- Chat template
- Provider mapping
- Frontend streaming bugs
- Model variant
- System prompt
- Logging steps

---

## 4. RAG architecture

**Prompt**

> Design a RAG architecture for a local ChatGPT-like assistant.

**Expected coverage**

- Ingestion
- Parsing
- Chunking
- Embeddings
- Vector store
- Retrieval
- Reranking
- Context packing
- Answer synthesis
- Citations
- Evals

---

## 5. High-protein meal plan

**Prompt**

> Make me a 7-day high-protein meal plan.

**Expected coverage**

- Meals by day
- Protein estimates
- Grocery list
- Prep instructions
- Storage notes
- Substitutions

---

## Automated smoke test

Run from repo root (backend must be running on `http://127.0.0.1:8000`):

```bash
npx tsx scripts/test-response-quality.ts
```

Or with Node 18+:

```bash
node --experimental-strip-types scripts/test-response-quality.ts
```
