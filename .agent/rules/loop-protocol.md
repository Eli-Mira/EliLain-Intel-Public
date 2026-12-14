# Multi-Model Loop Protocol (HarnessXGate Free-Only Edition)

## Core Guardrails
1. **State on Disk Only**: Never rely on long chat history. Read and write every stage artifact to `.ai-loop/` (git-ignored):
   - `.ai-loop/context-brief.md` (Stage 1)
   - `.ai-loop/plan-a.md` (Stage 2A)
   - `.ai-loop/plan-b.md` (Stage 2B)
   - `.ai-loop/SPEC.md` (Stage 2C merged blueprint)
   - `.ai-loop/gates.json` (Stage 3 deterministic lint/type/test/build results)
   - `.ai-loop/review.json` (Stage 4 strict JSON critique)
   - `.ai-loop/ITERATION_LOG.md` (append-only iteration ledger)
   - `.ai-loop/BLOCKED.md` (written only if circuit breaker trips)
2. **Free-Model Mandate (Zero Paid Quota Burn)**:
   - Route ALL automated loop stages through **HarnessXGate v2 (`engine="freellmapi"`)**.
   - Never burn primary Antigravity / Claude / paid API quota on automated loop planning, research, or review passes.
3. **Model Family Diversity Rule (Enforced in Code)**:
   - The Stage 4 Adversarial Reviewer MUST belong to a strictly different model family than Stage 3 Implementation (and Stage 2A ≠ Stage 2B):
     - **Family Qwen:** `qwen3-coder-480b-a35b-instruct` (Primary Architect / Plan A / Implementer)
     - **Family GLM:** `glm-4.7` (Divergent Planner B / Primary Adversarial Reviewer)
     - **Family GPT-OSS:** `gpt-oss-120b` (Spec Synthesizer 2C / Secondary Adversarial Reviewer)
     - **Family Llama:** `llama-3.3-70b-instruct` (Fast Context & Research Brief Stage 1)
4. **Skill Loading**: Before Stage 2 or Stage 3, load matching skills from `C:/Users/Mira-Lyra/.agents/skills/` (`ponytail`, `frontend-design`, `high-end-visual-design`, `code-review-and-quality`, `security-and-hardening`).
5. **Deterministic Gates First**: Always execute the repository's real linter, type-checker, compiler, and test suite (`pytest`, `cargo test`, `tsc`, `vitest`, Playwright) BEFORE invoking Stage 4 LLM review. Pass the exact gate output to the reviewer.
6. **Circuit Breaker**: Maximum **3 to 5 fix iterations** per atomic task (default `3`, configurable up to `5`). If any blocking issue or deterministic gate failure persists at the cap, halt immediately, write root cause + logs to `.ai-loop/BLOCKED.md`, and escalate to the human owner.
7. **Strict Reviewer JSON Output**: Stage 4 reviewers MUST return raw JSON matching:
   ```json
   {
     "verdict": "PASS" | "FAIL",
     "iteration": 1,
     "reviewer_model": "...",
     "blocking_issues": [{"severity": "CRITICAL|REQUIRED", "file": "path:line", "issue": "...", "fix": "..."}],
     "non_blocking": ["..."],
     "ponytail_check": "PASS|FAIL"
   }
   ```
   Zero markdown prose or conversational filler outside the JSON object.
8. **Commit Hygiene**: Never commit `.ai-loop/`, never mention AI/model names in commits or code comments, and verify zero regressions before any push.
