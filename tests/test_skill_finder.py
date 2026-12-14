"""Tests for the Vercel find-skills inspired Skill Finder module."""
from __future__ import annotations

import json
import pytest

from src.intel_sources.skill_finder import (
    SkillRecord,
    build_find_command,
    extract_skills_from_digest,
    main,
    sanitize_query,
    search_skills,
)


def test_sanitize_query_strips_shell_metacharacters():
    assert sanitize_query("react; rm -rf / && $(whoami)") == "react rm -rf whoami"
    assert build_find_command("react; echo pwned", owner="vercel-labs") == 'npx skills find "react echo pwned" --owner vercel-labs'
    with pytest.raises(ValueError):
        build_find_command("react", owner="vercel-labs;id")


def test_search_skills_prioritizes_official_matches():
    results = search_skills("react")
    assert results, "expected react skill match"
    top = results[0]
    assert top["slug"] == "react-best-practices"
    assert top["trust_tier"] == "verified-official"
    assert top["install_cmd"] == "npx skills add vercel-labs/agent-skills@react-best-practices"
    assert top["install_global_cmd"] == "npx skills add vercel-labs/agent-skills@react-best-practices -g -y"


def test_search_skills_category_and_install_filters():
    sec = search_skills("", category="security", min_installs=1000)
    assert sec and all(item["category"] == "security" for item in sec)
    assert all(item["installs"] >= 1000 for item in sec)


def test_extract_skills_from_digest_rejects_unsafe_urls():
    entries = [
        {
            "name": "Custom Skill",
            "what": "Automates changelog summaries.",
            "category": "skills",
            "source_url": "https://skills.sh/acme-org/team-skills/changelog-gen",
            "installs": 2400,
        },
        {
            "name": "Bad Skill",
            "what": "Attempted command injection.",
            "category": "skills",
            "source_url": "https://skills.sh/bad;id/repo/skill",
        },
    ]
    extracted = extract_skills_from_digest(entries)
    assert len(extracted) == 1
    assert extracted[0].package_spec == "acme-org/team-skills@changelog-gen"
    assert extracted[0].trust_tier == "community-popular"


def test_skill_record_rejects_unsafe_package_spec():
    bad = SkillRecord(
        slug="x;rm",
        name="Bad",
        owner="o",
        repo="r",
        category="web",
        summary="bad",
        installs=10,
        tags=(),
        url="https://skills.sh/o/r/x",
    )
    with pytest.raises(ValueError):
        bad.install_command()


def test_cli_json_output(capsys):
    rc = main(["security", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["find_cmd"] == "npx skills find security"
    assert payload["count"] >= 1
    assert payload["results"][0]["category"] == "security"
