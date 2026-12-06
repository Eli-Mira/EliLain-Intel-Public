# INTEL loop log — 2026-12-06 (owner-directed, autonomous)

Branch: `loop/phase1-20261206` · Rollback: `loop/backup-20261206` @ `1e89e8e`
(synced origin/main before any loop change; the pre-loop "66 dirty files"
were verified 100% CRLF/LF noise — `--ignore-cr-at-eol` diff empty — and
frozen to scratch patch+hashes before the fast-forward sync).

Owner decisions applied: subagent route live-compared and pinned to
`auto:vex-code-elite` on FreeLLMAPI2 (provider `1`, 127.0.0.1:31415);
Public tree canonical; replace.so used as reference + design + gated
adapter track; githubskills = GitHub repos containing SKILL.md (4A, not
yet built — Cycle 4 candidate); sends to owner's existing channels after
tests (5B now, paid subscriber system deferred until demand is proven);
curated free-only source list (6A). Service stays 100% free: free
feeds/APIs, free hosting tiers, no paid fallback anywhere.

## 1. Challenge: assumptions and blind spots (tested this loop)

1. **"Add all sources" ≠ a better digest.** Live probe: 105 news
   candidates fetched, 58 passed every gate + the 60 threshold, yet
   **zero** were selected — catalog items (73–78) fill the global top-5.
   Selection-pool design, not feed count, is the product. Fix shipped:
   a one-slot editorial lane guarantee (see Cycle 2).
2. **"Perfect state" is not an endpoint.** Exit criteria below define
   done; beyond them, marginal polish trades against live-source reality
   (feeds change daily). The loop stops when criteria hold with no new
   P0/P1 findings — not at an imaginary zero.
3. **Scoring weights are values, not math.** News could *never* reach 60
   (cap ≈47–57: no free/API evidence). We did not lower the threshold
   and did not fake evidence: the consumed feed itself is the API
   evidence (+10, truthful), and the *news category priority* rose
   1→5 so fresh verified news can reach 60 while stale news (recency
   ≤10 → max 55) still cannot. `test_stale_news_candidate_cannot_reach_threshold`
   pins this.
4. **Free ≠ zero-cost.** Rate limits and ToS are the real budget:
   VentureBeat probe returned HTTP 429 and stays a disabled CANDIDATE;
   Ars Technica is 20/20 link-unverified under the deliberate
   "never re-probe 401/403" verification policy, so its lane is
   currently dark by policy, not by accident. X (paid API) is excluded.
5. **Mocked green ≠ live useful.** Every Cycle 1 test passed offline,
   yet the live run exposed three real defects (lane starvation,
   secret-regex false positive on a "risk-management" slug, Ars
   unverified lane). Live bounded probes are part of the loop, forever.
6. **Subagent route verdict is n=1.** vex-code-elite won the code task
   (3.0s PASS vs best-free-pool 120s timeout) and matches the fleet
   ladders, but its reasoning models burn completion budget producing
   traces. First real subagent batch after a Hermes restart is the
   confirmation test — if it underperforms, delegation falls back
   through the existing chain.

## 2. Concepts / frameworks worth examining

- **Tiered evidence:** primary (official vendor/release) > reputable
  editorial > community. Corroboration across tiers (evidence.py
  grouping) beats raw volume for FOMO-killing.
- **Lane/family quotas in ranking:** one global top-N across unlike
  families guarantees starvation of lower-scoring families. One
  guaranteed editorial slot now; per-family quotas are the next
  design question if the digest grows past 5 items.
- **Credential shapes, not substrings:** guards must match token
  shapes (standalone `sk-…` with opaque body), never substrings
  inside ordinary words/URLs. Same principle for URL allowlists:
  exact hosts only, no wildcards.
- **Fail-closed public boundary:** every new source passes the same
  gates (verified link, dated, described, non-generic why, secret
  scan) before it can be selected; registry enablement stays
  ACTIVE-only.
- **robots.txt is a floor, not a license:** replace.so allows `/`
  and publishes sitemaps (adapter candidate: factual fields + links
  only); skills.sh allows `/` but disallows `/api/` and `/search`
  (stay on HTML pages). Republish rights still need care per source.

## 3. Core argument (structure, in the owner's voice)

Problem: AI signal is scattered across free feeds, and checking all of
them every day is exactly the FOMO tax. Pillars: (1) collect the free
machine-readable feeds that matter — vendor primaries, reputable news
sections, research, skills/trending; (2) filter ruthlessly with
verifiable gates and explainable scores, recent first; (3) publish a
small digest that always carries breadth (models *and* news), not
just whatever scores highest; (4) deliver to existing channels for
free, and only build paid/subscriber layers when real demand proves
people want them. Proof instead of promises: per-source fetch/verify
counts, rejection reasons, and green suites on the exact bytes shipped.

## Cycle log

| Cycle | Work | Evidence |
|---|---|---|
| 0 | Freeze dirty-66 (CRLF noise), ff-sync to `1e89e8e`, backup branch, scratch venv from pinned lock | Focused baseline **145 passed** |
| 1 | Batch 0 AI-news wiring: settings defaults (+7 feeds), registry rows/promotions, daily adapter routing via `fetch_official_feed`, digest+delivery allowlists (exact hosts), consumed-feed API evidence, news priority 1→5 (threshold unchanged at 60) | Focused **254 passed, 4 skipped** |
| 2 | Live audit → fixes: editorial lane guarantee in `build_digest`; credential-shape `sk-` lookbehind (slug false positive). Live re-probe: selected = 4 catalog + 1 TechCrunch news (65); secret-evidence rejections 1→0 | Focused+security **282 passed** after 1 short-key regression fixed (lookbehind kept, length floor restored); rerun subset **77 passed** |
| 3 | Full suite + security review: diff credential-shape scan clean (only hit is the pre-existing pattern itself), no `.env` touched, no new endpoints beyond the 7 feeds, SSRF/guarded transport untouched, VentureBeat stays disabled CANDIDATE | Full suite **1562 passed, 1 failed, 7 skipped** in 147.8s; the 1 failure is scratch-venv setup (`tracker_core` not editable-installed) and **passes** with the documented install path on PYTHONPATH (1 passed) |

Exit criteria status: focused + full suites green in the documented
setup ✓ · security negatives green (m7/m8, redaction, boundary) ✓ ·
live per-source counts disclosed ✓ · rollback branch + per-cycle
commits ✓ · no live sends/publication performed (opt-in unchanged) ✓.

## Known remaining issues (honest list)

- Ars Technica lane is dark: 20/20 HEAD-unverified under the
  never-re-probe-403 policy. Owner decision needed before any
  GET-fallback experiment for editorial items.
- VentureBeat: 429 on probe; disabled CANDIDATE until fetcher-level retest.
- Broad feeds (The Verge, MIT Tech Review) rely on scoring/gates for
  AI relevance; most entries correctly die as too-old/below-threshold.
- Subagents could not spawn this session (delegate backend cached at
  app startup; one-shot gateway `session.create` unanswered). Route is
  pinned in config and takes effect after a Hermes restart; the next
  batch is the route confirmation test.
- replace.so live adapter and GitHub SKILL.md search source are
  Cycle 4 candidates (robots-checked, not yet built).
- 409 deprecation warnings on Python 3.14 (pydantic `utcnow`) — hygiene
  item, not a failure.
