"""Live recent company recruitment intelligence retrieval from real online sources."""
from __future__ import annotations

import email.utils
import os
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Any

import feedparser
import requests
from bs4 import BeautifulSoup

RECRUITMENT_KEYWORDS = {
    "placement": "Placement Drive",
    "campus": "Placement Drive",
    "drive": "Placement Drive",
    "online assessment": "Online Assessment",
    "coding test": "Online Assessment",
    "oa": "Online Assessment",
    "hackerrank": "Online Assessment",
    "interview": "Interview Experience",
    "eligibility": "Eligibility & Process",
    "cgpa": "Eligibility & Process",
    "hiring": "Hiring Update",
    "recruit": "Hiring Update",
    "intern": "Hiring Update",
    "fresher": "Hiring Update",
    "software engineer": "Hiring Update",
    "graduate": "Hiring Update",
}


def _classify_article(text: str) -> str:
    lower = text.lower()
    for kw, label in RECRUITMENT_KEYWORDS.items():
        if kw in lower:
            return label
    return "Recruitment Update"


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    soup = BeautifulSoup(raw, "html.parser")
    text = " ".join(soup.get_text(" ").split())
    return text[:260] + ("..." if len(text) > 260 else "")


def _parse_pub_date(raw_date: str | None) -> datetime | None:
    if not raw_date:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        try:
            dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            return None


def _fetch_google_news_rss(company: str, days: int, cutoff: datetime) -> list[dict[str, Any]]:
    query = (
        f'"{company}" (placement OR hiring OR recruitment OR interview OR '
        f'"online assessment" OR internship OR campus OR eligibility) when:{days}d'
    )
    url = (
        "https://news.google.com/rss/search?"
        f"q={urllib.parse.quote(query)}&hl=en-IN&gl=IN&ceid=IN:en"
    )
    resp = requests.get(url, timeout=10, headers={"User-Agent": "RecruitTrack/1.0"})
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)

    items = []
    for entry in feed.entries[:20]:
        pub_dt = _parse_pub_date(entry.get("published") or entry.get("updated"))
        if pub_dt and pub_dt < cutoff:
            continue

        raw_title = entry.get("title", "").strip()
        source_name = ""
        if hasattr(entry, "source") and isinstance(entry.source, dict):
            source_name = entry.source.get("title", "")
        if not source_name and " - " in raw_title:
            parts = raw_title.rsplit(" - ", 1)
            raw_title, source_name = parts[0].strip(), parts[1].strip()

        link = entry.get("link", "").strip()
        if not raw_title or not link:
            continue

        snippet = _strip_html(entry.get("summary", ""))
        if snippet.lower() == raw_title.lower():
            snippet = ""

        items.append(
            {
                "title": raw_title,
                "url": link,
                "source": source_name or "Google News",
                "published_at": pub_dt.isoformat() if pub_dt else None,
                "published_display": pub_dt.strftime("%d %b %Y") if pub_dt else None,
                "category": _classify_article(f"{raw_title} {snippet}"),
                "snippet": snippet,
                "provider": "Google News RSS",
            }
        )
    return items


def _fetch_bing_news_rss(company: str, cutoff: datetime) -> list[dict[str, Any]]:
    query = f'"{company}" (hiring OR placement OR interview OR recruitment OR internship)'
    url = f"https://www.bing.com/news/search?q={urllib.parse.quote(query)}&format=rss"
    resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)

    items = []
    for entry in feed.entries[:15]:
        pub_dt = _parse_pub_date(entry.get("published") or entry.get("updated"))
        if pub_dt and pub_dt < cutoff:
            continue
        title = (entry.get("title") or "").strip()
        link = (entry.get("link") or "").strip()
        if not title or not link:
            continue
        snippet = _strip_html(entry.get("summary", ""))
        source_name = entry.get("news_source") or "Bing News"
        items.append(
            {
                "title": title,
                "url": link,
                "source": source_name,
                "published_at": pub_dt.isoformat() if pub_dt else None,
                "published_display": pub_dt.strftime("%d %b %Y") if pub_dt else None,
                "category": _classify_article(f"{title} {snippet}"),
                "snippet": snippet,
                "provider": "Bing News RSS",
            }
        )
    return items


def _fetch_serper(company: str, days: int, cutoff: datetime) -> list[dict[str, Any]]:
    api_key = os.getenv("SERPER_API_KEY", "").strip()
    if not api_key:
        return []
    tbs = "qdr:m3" if days <= 95 else "qdr:y"
    payload = {
        "q": f'"{company}" (placement drive OR online assessment OR interview experience OR campus hiring)',
        "num": 10,
        "tbs": tbs,
    }
    resp = requests.post(
        "https://google.serper.dev/news",
        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
        json=payload,
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    items = []
    for entry in data.get("news", []):
        title = (entry.get("title") or "").strip()
        link = (entry.get("link") or "").strip()
        if not title or not link:
            continue
        raw_date = entry.get("date")
        pub_dt = _parse_pub_date(raw_date)
        if pub_dt and pub_dt < cutoff:
            continue
        snippet = (entry.get("snippet") or "").strip()
        items.append(
            {
                "title": title,
                "url": link,
                "source": entry.get("source") or "Web Search",
                "published_at": pub_dt.isoformat() if pub_dt else None,
                "published_display": pub_dt.strftime("%d %b %Y") if pub_dt else raw_date,
                "category": _classify_article(f"{title} {snippet}"),
                "snippet": snippet,
                "provider": "Serper News API",
            }
        )
    return items


def search_recent_company_intel(company_name: str, days: int = 90) -> dict[str, Any]:
    company = (company_name or "").strip()
    if not company:
        return {
            "company": "",
            "window_days": days,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "verification_notice": "External online results are unverified and separated from RecruitTrack institutional records.",
            "results": [],
            "errors": ["Company name is required."],
        }

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    raw_results: list[dict[str, Any]] = []
    errors: list[str] = []

    for label, fetcher in [
        ("Serper", lambda: _fetch_serper(company, days, cutoff)),
        ("Google News RSS", lambda: _fetch_google_news_rss(company, days, cutoff)),
        ("Bing News RSS", lambda: _fetch_bing_news_rss(company, cutoff)),
    ]:
        try:
            raw_results.extend(fetcher())
        except Exception as exc:
            errors.append(f"{label} retrieval unavailable: {exc.__class__.__name__}")

    # Filter for relevance to company name and deduplicate by title/url
    company_lower = company.lower()
    company_tokens = [tok for tok in company_lower.split() if len(tok) > 2]
    deduped: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    seen_urls: set[str] = set()

    for item in raw_results:
        haystack = f"{item['title']} {item.get('snippet', '')}".lower()
        if company_lower not in haystack and not any(tok in haystack for tok in company_tokens):
            continue
        tkey = item["title"].lower()
        ukey = item["url"].lower()
        if tkey in seen_titles or ukey in seen_urls:
            continue
        seen_titles.add(tkey)
        seen_urls.add(ukey)
        deduped.append(item)

    deduped.sort(key=lambda x: x.get("published_at") or "", reverse=True)

    return {
        "company": company,
        "window_days": days,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "verification_notice": (
            "Unverified external online information retrieved live from public news feeds "
            f"(last {days} days). Always cross-check against RVCE verified institutional records."
        ),
        "results": deduped[:12],
        "errors": errors if not deduped else [],
    }
