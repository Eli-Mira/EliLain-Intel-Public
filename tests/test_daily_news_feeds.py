"""Batch 0 AI-news feeds (owner loop 2026-12-06): wiring, evidence, gates.

News candidates must flow through the same guarded fetch -> verified-link
-> digest-gate path as the portable defaults. The threshold itself stays
at 60; fresh verified news reaches it on recency + source-quality +
topic + consumed-feed API evidence + news priority, while stale news
cannot pass.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import httpx

from intel_sources.daily_digest import _check_gates, _score_item, build_digest
from intel_sources.daily_sources import fetch_candidates
from intel_sources.expanded_sources import fetch_official_feed
from intel_sources.settings import default_settings
from intel_sources.source_registry import registry_sources

NOW = datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)
NOW_ISO = NOW.isoformat()
BATCH0 = {
    "techcrunch-ai", "theverge-ai", "ars-technica-ai", "wired-ai",
    "mit-tech-review", "platformer-news", "simonwillison-atom",
}
FEED_URL = "https://techcrunch.com/category/artificial-intelligence/feed/"

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
<title>TechCrunch AI</title>
<item>
  <title>Example AI model launch with documented capabilities</title>
  <link>https://www.techcrunch.com/2026/12/06/example-ai-launch/?utm_source=test</link>
  <guid>techcrunch-example-1</guid>
  <pubDate>Sun, 06 Dec 2026 08:00:00 GMT</pubDate>
  <description>Documented launch with concrete capability claims and evidence links for verification.</description>
</item>
</channel></rss>"""


def _feed_response(text=RSS):
    return httpx.Response(
        200, headers={}, text=text,
        request=httpx.Request("GET", "https://techcrunch.com/category/artificial-intelligence/feed/"),
    )


def _news_candidate(**overrides):
    cand = {
        "id": "feed:techcrunch-ai:abc123",
        "name": "Example AI model launch with documented capabilities",
        "what": "Documented launch with concrete capability claims and evidence links for verification.",
        "category": "news",
        "source_id": "techcrunch-ai",
        "source_url": "https://www.techcrunch.com/2026/12/06/example-ai-launch/",
        "published_at": (NOW - timedelta(hours=2)).isoformat(),
        "date_kind": "published_at",
        "observed_at": NOW_ISO,
        "why": "Documents a concrete model launch with verifiable capability claims",
        "free": {"status": "unknown", "detail": "", "evidence_url": ""},
        "api": {"status": "available", "detail": "Machine-readable feed consumed this run via guarded GET, no auth",
                "evidence_url": FEED_URL},
        "topics": ["news"],
        "evidence_kind": "editorial_feed",
        "link_verification": {"status": "verified"},
    }
    cand.update(overrides)
    return cand


def test_portable_defaults_include_batch0_and_keep_threshold():
    settings = default_settings()
    by_id = {s["id"]: s for s in settings["sources"]}
    assert BATCH0 <= set(by_id)
    assert all(by_id[sid]["enabled"] is True for sid in BATCH0)
    assert settings["priorities"]["news"] == 5
    assert settings["min_score"] == 60


def test_registry_batch0_active_and_venturebeat_candidate():
    rows = {e["id"]: e for e in registry_sources()}
    for sid in BATCH0:
        assert rows[sid]["status"] == "ACTIVE_EXISTING", sid
        assert rows[sid]["enabled"] is True, sid
    assert rows["venturebeat-ai"]["status"] == "CANDIDATE"
    assert rows["venturebeat-ai"]["enabled"] is False


def test_fetch_official_feed_sets_consumed_feed_api_evidence():
    cfg = {"id": "techcrunch-ai", "name": "TechCrunch AI", "url": FEED_URL}
    with patch("intel_sources.daily_sources._safe_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = (_feed_response(), None)
        candidates, status = asyncio.run(fetch_official_feed(None, cfg, NOW_ISO))
    assert status["status"] == "ok"
    assert len(candidates) == 1
    cand = candidates[0]
    assert cand["source_id"] == "techcrunch-ai"
    assert cand["evidence_kind"] == "editorial_feed"
    assert cand["api"]["status"] == "available"
    assert cand["api"]["evidence_url"] == FEED_URL
    assert "techcrunch.com" in cand["source_url"]
    assert "utm_source" not in cand["source_url"]


def test_fetch_candidates_routes_batch0_news_feed():
    settings = default_settings()
    settings["sources"] = [{
        "id": "techcrunch-ai", "name": "TechCrunch AI",
        "adapter": "official_feed", "enabled": True, "url": FEED_URL,
    }]
    with patch("intel_sources.daily_sources._safe_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = (_feed_response(), None)
        result = asyncio.run(fetch_candidates(settings, NOW))
    statuses = {s["id"]: s for s in result["sources"]}
    assert statuses["techcrunch-ai"]["status"] == "ok"
    assert result["candidates"]
    assert all(c["source_id"] == "techcrunch-ai" for c in result["candidates"])


def test_fresh_verified_news_candidate_passes_gates_and_threshold():
    settings = default_settings()
    cand = _news_candidate()
    assert _check_gates(cand, settings, NOW) is None
    total, components = _score_item(
        cand, settings, NOW,
        {"techcrunch-ai": 10}, {"techcrunch-ai": 10},
    )
    assert components["api_available"] == 10
    assert components["category_priority"] == 10
    assert total >= 60


def test_stale_news_candidate_cannot_reach_threshold():
    settings = default_settings()
    cand = _news_candidate(published_at=(NOW - timedelta(days=6)).isoformat())
    total, components = _score_item(
        cand, settings, NOW,
        {"techcrunch-ai": 10}, {"techcrunch-ai": 10},
    )
    assert components["recency"] == 10
    assert total == 55
    assert total < settings["min_score"]


def test_lookalike_host_is_rejected_by_digest_gate():
    settings = default_settings()
    cand = _news_candidate(
        source_url="https://techcrunch.com.evil.example/2026/12/06/example-ai-launch/",
    )
    assert _check_gates(cand, settings, NOW) == "unapproved source host"


def _catalog_candidate(i):
    return {
        "id": f"openrouter:model-{i}",
        "name": f"Catalog model {i} with documented free tier access",
        "what": "Documented free-tier model record with public evidence for verification.",
        "category": "free-api",
        "source_id": "openrouter-models",
        "source_url": f"https://openrouter.ai/models/model-{i}",
        "published_at": NOW_ISO,
        "date_kind": "published_at",
        "observed_at": NOW_ISO,
        "why": "Documented free-tier model with public pricing evidence",
        "free": {"status": "free-tier", "detail": "Free tier documented",
                 "evidence_url": "https://openrouter.ai/models"},
        "api": {"status": "available", "detail": "Catalog API available",
                "evidence_url": "https://openrouter.ai/models"},
        "topics": ["free-api", "models"],
        "evidence_kind": "catalog",
        "link_verification": {"status": "verified"},
    }


def test_editorial_lane_guarantee_selects_best_news_item():
    settings = default_settings()
    candidates = [_catalog_candidate(i) for i in range(5)] + [_news_candidate()]
    digest = build_digest({"candidates": candidates, "sources": []}, settings, NOW)
    source_ids = [item["source_id"] for item in digest["items"]]
    assert len(digest["items"]) == settings["max_items"]
    assert source_ids.count("techcrunch-ai") == 1
    assert source_ids.count("openrouter-models") == settings["max_items"] - 1
    news_item = next(i for i in digest["items"] if i["source_id"] == "techcrunch-ai")
    assert news_item["score"] == 65


def test_sk_substring_in_url_slug_is_not_secret_evidence():
    settings = default_settings()
    cand = _news_candidate(
        source_url="https://www.techcrunch.com/2026/12/06/risk-management-ai-security-tools-launch/",
    )
    assert _check_gates(cand, settings, NOW) is None


def test_standalone_sk_token_in_api_detail_is_secret_evidence():
    settings = default_settings()
    fake_key = "sk-" + ("x" * 32)
    cand = _news_candidate()
    cand["api"] = {"status": "available", "detail": f"leaked credential {fake_key} in text",
                   "evidence_url": FEED_URL}
    assert _check_gates(cand, settings, NOW) == "secret evidence"
