"""Collect revision-attributed Chinese Wikipedia plaintext extracts."""

import argparse
import json
import logging
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

import httpx

from aviation_kg.config import DATA_DIR, Settings

WIKI_DIR = DATA_DIR / "raw" / "wikipedia"
API_URL = "https://zh.wikipedia.org/w/api.php"
LOG = logging.getLogger(__name__)
WIKI_ARTICLE_CATALOG = {
    "alliance": ["星空联盟", "天合联盟", "寰宇一家"],
    "airline": [
        "中国国际航空", "中国东方航空", "中国南方航空", "海南航空", "国泰航空", "厦门航空",
        "深圳航空", "四川航空", "汉莎航空", "美国联合航空", "新加坡航空", "全日本空输",
    ],
    "aircraft": [
        "波音787", "波音777", "波音747", "波音737", "空中客车A350", "空中客车A330",
        "空中客车A380", "空中客车A320系列", "空中客车A320neo系列", "中国商飞C919",
        "中国商飞C909", "庞巴迪CRJ", "巴西航空工业E系列",
    ],
    "engine": [
        "通用电气GEnx", "罗尔斯·罗伊斯瑞达1000", "罗尔斯·罗伊斯瑞达XWB", "通用电气GE90",
        "CFM国际LEAP", "普惠PW1000G", "CFM56", "罗尔斯·罗伊斯瑞达700",
    ],
    "airport": [
        "北京首都国际机场", "上海浦东国际机场", "广州白云国际机场",
        "香港国际机场", "法兰克福机场", "新加坡樟宜机场",
    ],
}


def write_json(path: Path, data: object) -> None:
    """Publish only complete files, including when a worker is interrupted."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    tmp.replace(path)


def _query(client: httpx.Client, **params: str) -> dict:
    for attempt in range(4):
        time.sleep(0.35)
        response = client.get(API_URL, params={
            "action": "query", "format": "json", "formatversion": "2",
            "variant": "zh-cn", **params,
        })
        if attempt < 3 and (response.status_code == 429 or response.is_server_error):
            retry = response.headers.get("Retry-After", "")
            time.sleep(max(2 ** attempt, int(retry) if retry.isdigit() else 0))
            continue
        response.raise_for_status()
        data = response.json()
        if "error" in data:
            raise RuntimeError(f"MediaWiki: {data['error']}")
        return data["query"]
    raise RuntimeError("MediaWiki retries exhausted")


def _page(client: httpx.Client, title: str) -> dict:
    result = _query(
        client, titles=title, prop="extracts|info|revisions", explaintext="1",
        exsectionformat="plain", inprop="url", rvprop="ids|timestamp",
        redirects="1", converttitles="1",
    )
    return result["pages"][0]


def fetch_article(client: httpx.Client, title: str, category: str) -> dict | None:
    page = _page(client, title)
    if page.get("missing"):
        hits = _query(client, list="search", srsearch=title, srnamespace="0", srlimit="1")["search"]
        if not hits:
            return None
        page = _page(client, hits[0]["title"])
        if page.get("missing"):
            return None
        LOG.info("Search resolved %s -> %s", title, page["title"])
    text = page.get("extract", "")
    if not text.strip() or not page.get("revisions"):
        return None
    revision = page["revisions"][0]
    return {
        "requested_title": title, "title": page["title"], "category": category,
        "pageid": page["pageid"], "url": page["fullurl"], "revid": revision["revid"],
        "rev_timestamp": revision["timestamp"], "char_count": len(text), "text": text,
    }


def collect(force: bool = False) -> None:
    articles_path = WIKI_DIR / "articles.json"
    manifest_path = WIKI_DIR / "manifest.json"
    if not force and articles_path.exists() and manifest_path.exists():
        LOG.info("Using %s; pass --force to refresh", articles_path)
        return
    agent = Settings().wikipedia_user_agent
    articles, skipped = [], []
    with httpx.Client(timeout=30, headers={
        "User-Agent": agent, "Accept-Language": "zh-CN,zh;q=0.9",
    }) as client:
        for category, titles in WIKI_ARTICLE_CATALOG.items():
            for title in titles:
                article = fetch_article(client, title, category)
                if article is None:
                    skipped.append(title)
                    LOG.warning("No usable article: %s", title)
                else:
                    articles.append(article)
    manifest = {
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(), "user_agent": agent,
        "license": "CC BY-SA 4.0", "requested": len(articles) + len(skipped),
        "fetched": len(articles), "skipped": len(skipped), "skipped_titles": skipped,
        "by_category": Counter(a["category"] for a in articles),
        "total_chars": sum(a["char_count"] for a in articles),
    }
    write_json(articles_path, articles)
    write_json(manifest_path, manifest)
    LOG.info("Saved %d articles to %s", len(articles), articles_path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Refresh existing snapshot")
    collect(**vars(parser.parse_args()))
