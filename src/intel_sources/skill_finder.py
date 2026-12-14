"""Skill Finder for EliLain Intel inspired by the open skills.sh CLI (`npx skills`).

Discovers, ranks, and verifies installable agent skills from digest entries and
curated high-reputation packages, returning shell-safe `npx skills` commands.
"""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass
from typing import Any

# Strict GitHub owner/repo@skill spec (blocks traversal '..', leading dots, & shell metacharacters)
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
_SEG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")
_PKG_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}@[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")
_SAFE_QUERY_RE = re.compile(r"[^A-Za-z0-9_ .+-]+")
_SKILLS_SH_PATH_RE = re.compile(
    r"^https://skills\.sh/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/([A-Za-z0-9][A-Za-z0-9_.-]{0,99})/([A-Za-z0-9][A-Za-z0-9_.-]{0,99})/?$"
)

TRUSTED_OWNERS = frozenset({
    "vercel-labs",
    "anthropics",
    "microsoft",
    "trailofbits",
    "cloudflare",
    "supabase",
})


@dataclass(frozen=True)
class SkillRecord:
    slug: str
    name: str
    owner: str
    repo: str
    category: str
    summary: str
    installs: int
    tags: tuple[str, ...]
    url: str

    @property
    def package_spec(self) -> str:
        return f"{self.owner}/{self.repo}@{self.slug}"

    @property
    def trust_tier(self) -> str:
        if self.owner.lower() in TRUSTED_OWNERS and self.installs >= 1000:
            return "verified-official"
        if self.installs >= 1000:
            return "community-popular"
        if self.installs >= 100:
            return "emerging"
        return "unverified"

    def install_command(self, global_install: bool = False) -> str:
        spec = self.package_spec
        if ".." in spec or not _PKG_RE.match(spec):
            raise ValueError(f"Unsafe skill package spec: {spec!r}")
        suffix = " -g -y" if global_install else ""
        return f"npx skills add {spec}{suffix}"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["tags"] = list(self.tags)
        data["package_spec"] = self.package_spec
        data["trust_tier"] = self.trust_tier
        data["install_cmd"] = self.install_command()
        data["install_global_cmd"] = self.install_command(global_install=True)
        return data


# High-reputation baseline catalog matching skills.sh leaderboard domains
BASELINE_SKILLS: tuple[SkillRecord, ...] = (
    SkillRecord(
        slug="find-skills",
        name="Find Skills",
        owner="vercel-labs",
        repo="skills",
        category="workflow",
        summary="Discover and install agent skills from the open skills.sh ecosystem.",
        installs=210000,
        tags=("skills", "discover", "cli", "npx", "ecosystem"),
        url="https://skills.sh/vercel-labs/skills/find-skills",
    ),
    SkillRecord(
        slug="react-best-practices",
        name="React Best Practices",
        owner="vercel-labs",
        repo="agent-skills",
        category="web",
        summary="React and Next.js performance, rendering, and architecture patterns.",
        installs=185000,
        tags=("react", "nextjs", "frontend", "typescript", "performance"),
        url="https://skills.sh/vercel-labs/agent-skills/react-best-practices",
    ),
    SkillRecord(
        slug="web-design-guidelines",
        name="Web Design Guidelines",
        owner="vercel-labs",
        repo="agent-skills",
        category="design",
        summary="Audit web interfaces for layout craft, contrast, typography, and accessibility.",
        installs=142000,
        tags=("ui", "ux", "design", "accessibility", "audit", "css"),
        url="https://skills.sh/vercel-labs/agent-skills/web-design-guidelines",
    ),
    SkillRecord(
        slug="frontend-design",
        name="Frontend Design",
        owner="anthropics",
        repo="skills",
        category="design",
        summary="Intentional typography, hierarchy, and non-generic web interface craft.",
        installs=160000,
        tags=("frontend", "design", "ui", "aesthetic", "css"),
        url="https://skills.sh/anthropics/skills/frontend-design",
    ),
    SkillRecord(
        slug="insecure-defaults",
        name="Insecure Defaults Audit",
        owner="trailofbits",
        repo="skills",
        category="security",
        summary="Detect weak authentication, open CORS, and unsafe default configurations.",
        installs=48000,
        tags=("security", "audit", "auth", "hardening", "owasp"),
        url="https://skills.sh/trailofbits/skills/insecure-defaults",
    ),
    SkillRecord(
        slug="static-analysis",
        name="Static Analysis",
        owner="trailofbits",
        repo="skills",
        category="security",
        summary="Run automated static code scanning and taint analysis across repositories.",
        installs=41000,
        tags=("security", "sast", "lint", "vulnerabilities", "audit"),
        url="https://skills.sh/trailofbits/skills/static-analysis",
    ),
    SkillRecord(
        slug="playwright-testing",
        name="Playwright E2E Testing",
        owner="microsoft",
        repo="agent-skills",
        category="testing",
        summary="Deterministic browser automation, visual checks, and end-to-end test gates.",
        installs=76000,
        tags=("testing", "playwright", "e2e", "browser", "qa"),
        url="https://skills.sh/microsoft/agent-skills/playwright-testing",
    ),
    SkillRecord(
        slug="workers-best-practices",
        name="Cloudflare Workers Best Practices",
        owner="cloudflare",
        repo="skills",
        category="devops",
        summary="Edge runtime safety, bindings, caching, and production Worker hardening.",
        installs=54000,
        tags=("cloudflare", "workers", "deploy", "edge", "devops"),
        url="https://skills.sh/cloudflare/skills/workers-best-practices",
    ),
    SkillRecord(
        slug="postgres-best-practices",
        name="Postgres Best Practices",
        owner="supabase",
        repo="agent-skills",
        category="backend",
        summary="Indexing, RLS policy design, query tuning, and safe schema migrations.",
        installs=89000,
        tags=("postgres", "sql", "supabase", "rls", "database", "backend"),
        url="https://skills.sh/supabase/agent-skills/postgres-best-practices",
    ),
)


def sanitize_query(query: str) -> str:
    """Strip shell metacharacters and normalize whitespace for `npx skills find`."""
    cleaned = _SAFE_QUERY_RE.sub(" ", query or "")
    return " ".join(cleaned.split())[:80]


def build_find_command(query: str, owner: str = "") -> str:
    """Return a shell-safe `npx skills find` command string."""
    clean_q = sanitize_query(query)
    parts = ["npx", "skills", "find"]
    if clean_q:
        parts.append(f'"{clean_q}"' if " " in clean_q else clean_q)
    raw_owner = (owner or "").strip()
    if raw_owner:
        if not _OWNER_RE.match(raw_owner):
            raise ValueError(f"Invalid GitHub owner for --owner filter: {raw_owner!r}")
        parts.extend(["--owner", raw_owner])
    return " ".join(parts)


def extract_skills_from_digest(entries: list[dict[str, Any]]) -> list[SkillRecord]:
    """Convert qualifying skills.sh digest entries into verified SkillRecord items."""
    out: list[SkillRecord] = []
    for item in entries or []:
        url = str(item.get("source_url") or "")
        match = _SKILLS_SH_PATH_RE.match(url)
        if not match:
            continue
        owner, repo, slug = match.groups()
        if not _PKG_RE.match(f"{owner}/{repo}@{slug}"):
            continue
        topics = tuple(str(t).lower() for t in (item.get("topics") or []) if isinstance(t, str))
        out.append(
            SkillRecord(
                slug=slug,
                name=str(item.get("name") or slug),
                owner=owner,
                repo=repo,
                category=str(item.get("category") or "skills"),
                summary=str(item.get("what") or "Skill tracked in daily digest."),
                installs=int(item.get("installs") or 1000),
                tags=topics or (slug.lower(), owner.lower()),
                url=url,
            )
        )
    return out


def search_skills(
    query: str = "",
    *,
    category: str = "",
    min_installs: int = 0,
    digest_entries: list[dict[str, Any]] | None = None,
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Rank matching skills by keyword overlap, official reputation, and installs."""
    by_spec: dict[str, SkillRecord] = {s.package_spec: s for s in BASELINE_SKILLS}
    for extra in extract_skills_from_digest(digest_entries or []):
        by_spec.setdefault(extra.package_spec, extra)

    tokens = [tok for tok in sanitize_query(query).lower().split() if tok]
    cat_filter = (category or "").strip().lower()
    scored: list[tuple[int, int, SkillRecord]] = []

    for skill in by_spec.values():
        if skill.installs < min_installs:
            continue
        if cat_filter and cat_filter != "all" and skill.category.lower() != cat_filter:
            continue

        haystack = " ".join(
            [skill.slug, skill.name, skill.owner, skill.repo, skill.category, skill.summary, *skill.tags]
        ).lower()
        if tokens and not all(tok in haystack for tok in tokens):
            # Allow partial multi-word matches when at least half the tokens hit
            hits = sum(1 for tok in tokens if tok in haystack)
            if hits == 0 or (len(tokens) > 1 and hits * 2 < len(tokens)):
                continue
        else:
            hits = len(tokens)

        rank = hits * 100
        if skill.slug.lower() in tokens:
            rank += 80
        if skill.trust_tier == "verified-official":
            rank += 40
        elif skill.trust_tier == "community-popular":
            rank += 20
        scored.append((rank, skill.installs, skill))

    scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return [row[2].to_dict() for row in scored[: max(1, min(limit, 50))]]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search installable skills.sh agent skills.")
    parser.add_argument("query", nargs="*", help="Keywords such as 'react performance' or 'security audit'")
    parser.add_argument("--category", default="", help="Filter by category (web, design, security, testing, devops, backend, workflow)")
    parser.add_argument("--owner", default="", help="Optional GitHub owner scope for the generated CLI command")
    parser.add_argument("--min-installs", type=int, default=0, help="Minimum install count threshold")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit structured JSON output")
    args = parser.parse_args(argv)

    query = " ".join(args.query).strip()
    matches = search_skills(query, category=args.category, min_installs=args.min_installs)
    payload = {
        "query": sanitize_query(query),
        "find_cmd": build_find_command(query, owner=args.owner),
        "count": len(matches),
        "results": matches,
    }
    if args.as_json:
        print(json.dumps(payload, indent=2))
        return 0

    print(f"Search command: {payload['find_cmd']}")
    if not matches:
        print("No matching skills found. Create one with: npx skills init")
        return 0
    for item in matches:
        print(f"- {item['name']} ({item['installs']:,} installs · {item['trust_tier']})")
        print(f"  {item['summary']}")
        print(f"  Install: {item['install_cmd']}")
        print(f"  Docs:    {item['url']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
