"""Сбор сырых новостей по GEO через Google News RSS (без API-ключей)."""
from __future__ import annotations

import datetime as dt
import urllib.parse
from dataclasses import dataclass

import feedparser
import requests

# Google News отдаёт RSS только «человеческим» клиентам; без UA — пустой ответ/виснет.
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; GEOInfoMonitor/0.1)"}
_FEED_TIMEOUT = 15  # сек на один фид; битые/медленные пропускаем

GOOGLE_NEWS_TOP = "https://news.google.com/rss?hl={lang}&gl={country}&ceid={country}:{lang}"
GOOGLE_NEWS_SEARCH = (
    "https://news.google.com/rss/search?q={q}&hl={lang}&gl={country}&ceid={country}:{lang}"
)


@dataclass
class Article:
    title: str
    link: str
    published: str
    source: str
    summary: str = ""
    query: str = ""
    source_type: str = "Google News"  # тип источника (СМИ/таблоид/соцсеть)

    def key(self) -> str:
        return self.title.strip().lower()


def _parse_feed(url: str, query: str, days: int) -> list[Article]:
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=_FEED_TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException:
        return []  # фид недоступен/завис — просто пропускаем
    feed = feedparser.parse(resp.content)
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    out: list[Article] = []
    for e in feed.entries:
        pub = ""
        keep = True
        if getattr(e, "published_parsed", None):
            pub_dt = dt.datetime(*e.published_parsed[:6], tzinfo=dt.timezone.utc)
            pub = pub_dt.strftime("%Y-%m-%d")
            keep = pub_dt >= cutoff
        if not keep:
            continue
        src = ""
        if getattr(e, "source", None):
            src = getattr(e.source, "title", "") or e.source.get("title", "")
        out.append(
            Article(
                title=getattr(e, "title", "").strip(),
                link=getattr(e, "link", ""),
                published=pub,
                source=src or "Google News",
                summary=getattr(e, "summary", "")[:400],
                query=query,
            )
        )
    return out


X_SEARCH = "https://api.x.com/2/tweets/search/recent"


def fetch_x(
    geo: dict,
    topics: list[str],
    days: int,
    limit: int,
    bearer: str,
    min_likes: int = 0,
) -> list[Article]:
    """Свежие вирусные твиты по GEO через официальный X API v2 (recent search,
    охватывает последние ~7 дней). Требует Bearer-токен платного тарифа.
    Тихо возвращает [] при отсутствии доступа — пайплайн не падает."""
    if not bearer:
        return []
    # запрос: (тема OR тема ...) на языке GEO, без ретвитов
    terms = " OR ".join(f'"{t}"' if " " in t else t for t in topics)
    query = f"({terms}) lang:{geo['lang']} -is:retweet -is:reply"
    params = {
        "query": query[:500],
        "max_results": str(max(10, min(limit, 100))),
        "tweet.fields": "created_at,public_metrics,lang",
        "expansions": "author_id",
        "user.fields": "username,name",
    }
    headers = {"Authorization": f"Bearer {bearer}", "User-Agent": _HEADERS["User-Agent"]}
    try:
        r = requests.get(X_SEARCH, headers=headers, params=params, timeout=20)
        r.raise_for_status()
        data = r.json()
    except requests.RequestException:
        return []

    users = {u["id"]: u for u in data.get("includes", {}).get("users", [])}
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    out: list[Article] = []
    for t in data.get("data", []):
        metrics = t.get("public_metrics", {})
        if metrics.get("like_count", 0) < min_likes:
            continue
        pub = ""
        if t.get("created_at"):
            try:
                pdt = dt.datetime.fromisoformat(t["created_at"].replace("Z", "+00:00"))
                if pdt < cutoff:
                    continue
                pub = pdt.strftime("%Y-%m-%d")
            except ValueError:
                pass
        u = users.get(t.get("author_id"), {})
        handle = u.get("username", "?")
        likes = metrics.get("like_count", 0)
        rts = metrics.get("retweet_count", 0)
        text = t.get("text", "").replace("\n", " ").strip()
        out.append(
            Article(
                title=text[:200],
                link=f"https://x.com/{handle}/status/{t['id']}",
                published=pub,
                source=f"@{handle} (X · ❤{likes}/🔁{rts})",
                summary=text[:400],
                query="x",
                source_type="соцсеть (X)",
            )
        )
    # сортируем по вовлечённости (вирусность)
    out.sort(key=lambda a: a.source, reverse=True)
    return out[:limit]


def fetch_geo(geo: dict, topics: list[str], days: int, limit: int) -> list[Article]:
    """Тянет топ-новости страны + тематические запросы, дедуплицирует."""
    lang, country = geo["lang"], geo["country"]
    seen: dict[str, Article] = {}

    # топ-новости страны
    top_url = GOOGLE_NEWS_TOP.format(lang=lang, country=country)
    for a in _parse_feed(top_url, "top", days):
        seen.setdefault(a.key(), a)

    # тематические запросы
    for topic in topics:
        q = urllib.parse.quote(topic)
        url = GOOGLE_NEWS_SEARCH.format(q=q, lang=lang, country=country)
        for a in _parse_feed(url, topic, days):
            seen.setdefault(a.key(), a)
        if len(seen) >= limit * 2:
            break

    articles = list(seen.values())[:limit]
    return articles
