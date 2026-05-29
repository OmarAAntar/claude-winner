#!/usr/bin/env python3
"""
search_market.py — Keyless web search for product pricing/competitor discovery.

Uses the DuckDuckGo HTML endpoint (no API key) and returns title + URL + snippet
for each result. Snippets frequently contain the price, which lets the winner
agents read a price range without fetching every page.

Unlike claude-ecom's competitor scan, marketplaces (Amazon, AliExpress, Noon...)
are KEPT by default here — for product validation they are the clearest global
price signal. Pass --exclude-marketplaces to drop them.

Usage:
    python search_market.py --query "magnetic phone mount" [--market "Lebanon"] \
        [--max 8] [--exclude-marketplaces]

Output: a single JSON object on stdout.
"""

import argparse
import json
import re
import sys
from urllib.parse import parse_qs, unquote, urlparse

import requests

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover
    BeautifulSoup = None

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}
ENDPOINT = "https://html.duckduckgo.com/html/"
TIMEOUT = 12
MARKETPLACES = ["amazon", "ebay", "noon", "aliexpress", "alibaba", "etsy",
                "walmart", "temu", "jumia", "souq", "1688"]


def _real_url(href: str) -> str:
    """DDG result links are redirects (/l/?uddg=...). Pull out the real target."""
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        q = parse_qs(parsed.query)
        if "uddg" in q:
            return unquote(q["uddg"][0])
    return href


def _domain(url: str) -> str:
    return re.sub(r"^www\.", "", urlparse(url).netloc.lower())


def _is_marketplace(domain: str) -> bool:
    return any(m in domain for m in MARKETPLACES)


def search(query: str, market: str = None, max_results: int = 8,
           exclude_marketplaces: bool = False) -> list:
    if BeautifulSoup is None:
        return []
    variants = [query, f"{query} price buy online"]
    if market:
        variants.append(f"{query} {market} price")
    results, seen = [], set()

    for q in variants:
        if len(results) >= max_results:
            break
        try:
            resp = requests.post(ENDPOINT, data={"q": q}, headers=HEADERS, timeout=TIMEOUT)
        except requests.RequestException:
            continue
        soup = BeautifulSoup(resp.text, "html.parser")
        for res in soup.select("div.result, div.web-result"):
            link = res.select_one("a.result__a")
            if not link:
                continue
            url = _real_url(link.get("href", ""))
            if not url.startswith("http"):
                continue
            dom = _domain(url)
            if dom in seen:
                continue
            if exclude_marketplaces and _is_marketplace(dom):
                continue
            snippet_el = res.select_one(".result__snippet")
            seen.add(dom)
            results.append({
                "title": link.get_text(strip=True),
                "url": url.split("?")[0],
                "domain": dom,
                "snippet": snippet_el.get_text(" ", strip=True)[:300] if snippet_el else "",
                "is_marketplace": _is_marketplace(dom),
                "query": q,
            })
            if len(results) >= max_results:
                break
    return results[:max_results]


def main():
    p = argparse.ArgumentParser(description="Keyless web search for product pricing")
    p.add_argument("--query", required=True, help="Product name or category")
    p.add_argument("--market", default=None, help="Optional locale, e.g. Lebanon")
    p.add_argument("--max", type=int, default=8, help="Max results (default 8)")
    p.add_argument("--exclude-marketplaces", action="store_true",
                   help="Drop Amazon/AliExpress/etc. (kept by default)")
    args = p.parse_args()

    results = search(args.query, args.market, args.max, args.exclude_marketplaces)
    print(json.dumps({
        "query": args.query,
        "market": args.market,
        "count": len(results),
        "results": results,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
