<div align="center">

# EliLain Intel — AI/Tech News Tracker

**Pulls, scores, and exports daily AI/tech developments from GitHub, Reddit, Hacker News, arXiv, and tech news sites into a single offline-first HTML report.**

![License](https://img.shields.io/github/license/Eli-Mira/EliLain-Intel-Public)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Tests](https://img.shields.io/github/actions/workflow/status/Eli-Mira/EliLain-Intel-Public/news-tracker-daily.yml?branch=main&label=tests)

[Quickstart](#quickstart) · [Architecture](#architecture) · [Features](#features) · [Commands](#commands) · [Testing](#testing) · [License](#license)

</div>

---

## Purpose

A standalone tracker that fetches AI and tech news from multiple public sources, deduplicates and scores the results, and publishes a sanitized, self-contained HTML report. No external dependencies at runtime — the report works offline once generated.

## Who This Is For

- Engineers and researchers who want a daily snapshot of AI/tech developments without visiting five different sites
- Teams that need an auditable, source-attributed feed for internal briefings
- Anyone who wants a reproducible, open-source alternative to closed aggregator services

---

## Quickstart

```bash
# 1. Clone and enter the repo
git clone https://github.com/Eli-Mira/EliLain-Intel-Public.git
cd EliLain-Intel-Public

# 2. Create a virtual environment and install locked dependencies
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pip install -e ./src/tracker-core --no-deps
python -m pip install -e . --no-deps

# 3. Copy the example environment file and fill in any credentials you want
cp .env.example .env
# Edit .env to add GITHUB_TOKEN, REDDIT_CLIENT_ID/SECRET, etc. (all optional)

# 4. Run the daily scan and produce the public HTML export
python main.py daily --data-dir ./data --public-dir ./public
python scripts/gate_daily_nonempty.py --data-dir ./data --public-dir ./public
python scripts/verify_pages_report.py --public-dir ./public --preflight-only

# 5. Open ./public/index.html in a browser — that's your report
```

> **Note:** The daily command above produces a sanitized public export. For the full internal report with provider status and tool inventory, run `python main.py run` then `python main.py report`.

---

## Architecture

```mermaid
flowchart LR
    subgraph Sources["External Sources"]
        GH["GitHub Releases"]
        RD["Reddit RSS"]
        HN["Hacker News / Algolia"]
        AX["arXiv API"]
        RSS["Tech News RSS"]
    end

    subgraph Pipeline["Collection Pipeline"]
        AD["Adapters<br/>(per source)"]
        DF["Dedup &<br/>Relevance Filter"]
        SM["Summarizer<br/>(optional, opt-in)"]
        SC["Scoring &<br/>Categorization"]
    end

    subgraph Storage["Local State"]
        SQ["SQLite<br/>(news.db)"]
        IS["Intel State<br/>(intel_state.json)"]
        HL["Health Tracker<br/>(health.json)"]
    end

    subgraph Output["Report Generation"]
        RP["HTML Reporter<br/>(Lain theme)"]
        PUB["Public Export<br/>(public/index.html)"]
        INT["Internal Report<br/>(reports/latest.html)"]
    end

    GH --> AD
    RD --> AD
    HN --> AD
    AX --> AD
    RSS --> AD
    AD --> DF
    DF --> SM
    SM --> SC
    SC --> SQ
    SC --> IS
    SC --> HL
    SQ --> RP
    IS --> RP
    HL --> RP
    RP --> PUB
    RP --> INT

    style Sources fill:#1a1a1a,stroke:#d4a574
    style Pipeline fill:#0a0a0a,stroke:#d4a574
    style Storage fill:#1a1a1a,stroke:#d4a574
    style Output fill:#0a0a0a,stroke:#d4a574
```

**Data flow:**
1. Adapters fetch raw items from each source with individual timeouts and circuit breakers
2. Deduplication removes exact-URL and near-duplicate-title items; relevance filter keeps AI/tech topics
3. Optional summarizer runs only when explicitly enabled with valid credentials
4. Scoring combines recency, source quality, free-tier availability, and topic match
5. Results persist to SQLite (news), JSON (intel state), and health trackers
6. HTML reporter renders two outputs: a full internal report and a sanitized public export

---

## Features

| Capability | Description |
|------------|-------------|
| **Multi-source collection** | GitHub releases, Reddit (r/MachineLearning, r/LocalLLaMA, r/artificial, r/OpenAI, r/ChatGPT, r/GenerativeAI), Hacker News via Algolia, arXiv (cs.AI, cs.CL, cs.LG, cs.CV, cs.NE), RSS feeds from TechCrunch AI, The Verge AI, VentureBeat AI, company blogs |
| **Circuit breakers** | Per-source failure tracking with cooldown; unhealthy sources skip automatically |
| **Deduplication** | Exact URL match + fuzzy title similarity; preserves highest-scored variant |
| **Relevance filter** | Keyword-based; configurable allowlist/blocklist |
| **Scoring model** | Recency, source reliability, free-tier availability, topic match — all weights documented in code |
| **Optional AI summaries** | Requires three env vars + `--enable-ai-summary` flag; zero requests by default |
| **Provider tracking** | Free LLM provider status (Cloudflare, Groq, Cohere, Mistral, Google, Zhipu, HF, OpenRouter, NVIDIA, Cerebras) with probe evidence |
| **Tool discovery** | GitHub trending, OpenRouter models, Skills.sh, UnoRouter pricing — merged into intel state |
| **Two report themes** | `default` (clean) and `lain` (dark, amber-gold accent) |
| **Public export** | Single self-contained `index.html` with no external dependencies, sanitized for public hosting |
| **Notification channels** | Telegram, Discord, email (SMTP), file — all opt-in via env vars |
| **GitHub Actions workflow** | Scheduled daily at 10:00 Africa/Cairo; manual dispatch with publish gate |

---

## Commands

All commands run via `python main.py <action>`:

| Action | Purpose | Key Flags |
|--------|---------|-----------|
| `daily` | Run the daily intel scan and write `public/index.html` | `--data-dir`, `--public-dir` |
| `run` | Full news tracking cycle (fetch → process → store) | `--date`, `--data-dir` |
| `report` | Generate internal HTML report from stored data | `--date`, `--theme`, `--reports-dir` |
| `list` | Print recent news items to console | `--days` |
| `today` | Run cycle + generate report for today | — |
| `health` | Show per-source health table | — |
| `summary` | Weekly category breakdown | `--weeks` |
| `providers` | Load and display free LLM provider status | `--freellmapi-db`, `--freellmapi-url` |
| `probe` | Probe all enabled providers and update status | — |
| `discover` | Refresh model/provider/skill/tool inventory | — |
| `audit` | Full audit: load providers → probe → discover → report | — |
| `export-public` | Build sanitized public export from saved state only | `--data-dir`, `--public-dir` |
| `publish` | Export + verify Pages deployment + notify (opt-in) | `--public-dir`, `--no-export` |

**Common options:**
- `--data-dir ./data` — where SQLite, JSON state, and health files live
- `--reports-dir ./reports` — where internal HTML reports are written
- `--public-dir ./public` — where the sanitized `index.html` lands
- `--theme lain|default` — report theme (default: lain)
- `--freellmapi-db`, `--freellmapi-url` — local provider DB and service URL
- `--enable-ai-summary` — explicitly allow summarizer requests (requires `SUMMARIZER_API_KEY`, `SUMMARIZER_MODEL`, `SUMMARIZER_API_URL` in env)

**Utility scripts (run directly):**
```bash
# Gate: fail if public export is empty or malformed
python scripts/gate_daily_nonempty.py --data-dir ./data --public-dir ./public

# Preflight: verify public export structure before deploy
python scripts/verify_pages_report.py --public-dir ./public --preflight-only

# Full verification against live Pages URL (requires PUBLIC_REPORT_URL)
python scripts/verify_pages_report.py --public-dir ./public
```

---

## Testing

```bash
# Install Playwright Chromium (required for browser tests)
python -m playwright install chromium

# Run unit and integration tests (excludes browser tests)
python -m pytest tests -q --ignore=tests/test_public_dashboard.py --ignore=tests/test_release_decision_first.py

# Run all tests including browser tests (requires Chromium)
python -m pytest tests -q

# Run a specific test module
python -m pytest tests/test_daily_automation.py -v
```

**Test layout:**
- `tests/test_*_automation.py` — daily pipeline integration
- `tests/test_*_sources.py` — adapter fetching and verification
- `tests/test_*_digest.py` — scoring, gating, sanitization
- `tests/test_intel_*.py` — intel state, tools, decisions, recommendations
- `tests/test_provider_*.py` — free LLM provider tracking
- `tests/test_release_*.py` — public export contracts and Pages deployment
- `tests/test_*_browser*.py`, `tests/test_*_dashboard*.py` — Playwright browser verification

---

## Configuration

Environment variables (see `.env.example`):

| Variable | Required | Purpose |
|----------|----------|---------|
| `GITHUB_TOKEN` | No | Higher GitHub API rate limits |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_USER_AGENT` | No | PRAW access (falls back to RSS if absent) |
| `YOUTUBE_API_KEY` | No | YouTube Data API v3 fallback |
| `SUMMARIZER_API_KEY`, `SUMMARIZER_MODEL`, `SUMMARIZER_API_URL` | No | AI summaries (opt-in via `--enable-ai-summary`) |
| `NOTIFICATION_CHANNEL` | No | `telegram`, `discord`, `email`, `file`, `none` |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | No | Telegram notifications |
| `DISCORD_BOT_TOKEN`, `DISCORD_CHANNEL_ID` | No | Discord notifications |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USER`, `EMAIL_PASSWORD`, `EMAIL_FROM`, `EMAIL_TO` | No | SMTP email notifications |
| `PUBLIC_REPORT_URL` | No | Your Cloudflare Pages production root for hosted verification |
| `PUBLIC_REPORT_ATTACHMENT` | No | `true` to attach HTML to notifications (default: `false`) |
| `PRIVATE_REPOSITORIES` | No | Comma-separated owner/repo pairs excluded from exports |
| `FREELLMAPI_DB_PATH`, `FREELLMAPI_URL` | No | Local provider DB and service URL |
| `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_PAGES_PROJECT` | No | Cloudflare Pages deployment (CI secrets) |

**Settings file:** `config/sources.json` (optional) — overrides the four built-in daily adapters. See `docs/INTEL_V3_SOURCE_REGISTRY.md` for schema.

---

## Sanitization Guarantees

The public export (`public/index.html`) enforces:
- No private paths (`/home/...`, `C:\Users\...`, `/tmp/...`, `/var/log/...`, `/etc/...`, `/root/...`, `/usr/local/...`)
- No secrets (API keys, tokens, passwords, connection strings)
- No local file:// or javascript: URLs
- No control characters or boilerplate filler text
- Source URLs preserved only when they are public HTTPS
- All claims traceable to a source line in the stored state

---

## License

MIT License — see [LICENSE](LICENSE) for source code. Third-party artwork and fonts are not covered; see [THIRD-PARTY-NOTICE.md](THIRD-PARTY-NOTICE.md) before forking or redistributing.

---

*Built by Eli + Lain — 2026*
