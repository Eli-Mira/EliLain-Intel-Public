# /master-loop — 5-Stage HarnessXGate Free-Model Pipeline

Run via:
```powershell
python D:\MIRA_HUB\02_SKILLS_AND_CONFIGS\multi-model-loop\run_master_loop.py --repo <REPO_PATH> --task "<TASK>" --stage all
```

## Stage 1 — Context & Research Brief (`.ai-loop/context-brief.md`)
- Model: `freellmapi / llama-3.3-70b-instruct`
- Inputs: real directory tree, manifest files (`pyproject.toml`, `package.json`, `Cargo.toml`), baseline test status, and reference notes.
- Output: concise factual brief (stack, bottlenecks, existing tests, non-negotiable invariants).

## Stage 2A & 2B — Parallel Divergent Plans (`.ai-loop/plan-a.md`, `.ai-loop/plan-b.md`)
- Run simultaneously in two worker threads:
  - **Plan A (`qwen3-coder-480b-a35b-instruct`):** Performance, systems/Rust/backend optimization, minimal diff (`ponytail` discipline).
  - **Plan B (`glm-4.7`):** UI/UX craft, security/edge cases, failure recovery, maintainability.

## Stage 2C — Blueprint Synthesis (`.ai-loop/SPEC.md`)
- Model: `freellmapi / gpt-oss-120b`
- Merges the strongest elements of Plan A and Plan B into one tight, ordered implementation spec with exact target files and deterministic verification commands.

## Stage 3 — Atomic Implementation + Deterministic Gates (`.ai-loop/gates.json`)
- Implement one atomic slice following `SPEC.md` and `ponytail` minimalism.
- Run deterministic gates first (`pytest`, `cargo test`, `tsc`, `vitest`, Playwright) and save pass/fail exit codes + summaries to `.ai-loop/gates.json`.

## Stage 4 — Cross-Family Adversarial Review (`.ai-loop/review.json`)
- Model MUST be a different family from Stage 3 (`glm-4.7` or `gpt-oss-120b` reviewing Qwen/human code; alternates each iteration).
- Receives `git diff --stat`, compact diff excerpt (<16 KB), and `.ai-loop/gates.json`.
- Outputs **strict raw JSON only**.

## Stage 5 — Iteration Loop & Circuit Breaker (`.ai-loop/ITERATION_LOG.md` / `.ai-loop/BLOCKED.md`)
- If `gates.json` is all green AND `review.json.verdict == "PASS"` with zero `blocking_issues` -> **DONE**.
- Otherwise fix verified blocking issues (false-positive check first!) and repeat Stage 3 -> 4 up to `max_iters` (3-5).
- If still failing after `max_iters`, write `.ai-loop/BLOCKED.md` and stop cleanly.
