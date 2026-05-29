#!/usr/bin/env python3
"""
fetch_product.py — Best-effort product extractor for a pasted product link.

Handles three kinds of links the /winner skill is given:
  * Own Shopify store  — tries the public `<product-url>.json` endpoint (reliable).
  * AliExpress / Alibaba / generic — parses og: meta tags and JSON-LD from static HTML.

Marketplaces like AliExpress and Alibaba render prices with JavaScript and
aggressively bot-block, so static extraction frequently comes back partial. When
that happens the script sets `"needs_manual": true` and the skill simply asks the
user for the title and cost instead of pretending it scraped them.

Usage:
    python fetch_product.py <url> [--json]

Output: a single JSON object on stdout.
"""

import argparse
import json
import re
import sys
import time
from urllib.parse import urlparse, urlsplit, urlunsplit

import requests
from requests.exceptions import RequestException

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover
    BeautifulSoup = None

DESKTOP_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
TIMEOUT = 15
ALLOWED_SCHEMES = {"http", "https"}
HEADERS = {
    "User-Agent": DESKTOP_UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def validate_url(url: str) -> str:
    """Validate and normalize a URL. Raises ValueError (basic SSRF guard)."""
    if not url:
        raise ValueError("URL is required")
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme not in ALLOWED_SCHEMES:
        raise ValueError(f"Scheme {parsed.scheme!r} not allowed")
    host = parsed.hostname or ""
    blocked = ["localhost", "127.", "10.", "192.168.", "172.16.",
               "169.254.", "::1", "0.0.0.0"]
    for b in blocked:
        if host.startswith(b) or host == b.rstrip("."):
            raise ValueError(f"Private/internal addresses not allowed: {host}")
    return url


def source_of(host: str) -> str:
    host = host.lower()
    if "aliexpress" in host:
        return "aliexpress"
    if "alibaba" in host or "1688" in host:
        return "alibaba"
    if "amazon" in host:
        return "amazon"
    if "temu" in host:
        return "temu"
    return "store"


def _first_number(text):
    if not text:
        return None
    m = re.search(r"\d[\d,]*\.?\d*", str(text).replace(" ", ""))
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


def try_shopify_json(url: str, session) -> dict:
    """If this looks like a Shopify product URL, hit the `.json` endpoint."""
    parts = urlsplit(url)
    if "/products/" not in parts.path:
        return {}
    clean_path = parts.path.rstrip("/")
    if clean_path.endswith(".json"):
        json_url = urlunsplit((parts.scheme, parts.netloc, clean_path, "", ""))
    else:
        json_url = urlunsplit((parts.scheme, parts.netloc, clean_path + ".json", "", ""))
    try:
        resp = session.get(json_url, headers=HEADERS, timeout=TIMEOUT)
        if resp.status_code != 200 or "application/json" not in resp.headers.get("content-type", ""):
            return {}
        product = resp.json().get("product")
        if not product:
            return {}
        variants = product.get("variants") or []
        price = _first_number(variants[0].get("price")) if variants else None
        images = [img.get("src") for img in (product.get("images") or []) if img.get("src")]
        return {
            "title": product.get("title"),
            "price": price,
            "currency_hint": None,
            "images": images[:5],
            "vendor": product.get("vendor"),
            "platform": "shopify",
            "source_endpoint": "shopify_json",
        }
    except (RequestException, ValueError):
        return {}


def _extract_jsonld(soup):
    out = {}
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "{}")
        except (ValueError, TypeError):
            continue
        candidates = data if isinstance(data, list) else [data]
        if isinstance(data, dict) and "@graph" in data:
            candidates = data["@graph"]
        for node in candidates:
            if not isinstance(node, dict):
                continue
            t = node.get("@type", "")
            t = t if isinstance(t, str) else ",".join(t)
            if "Product" not in t:
                continue
            out.setdefault("title", node.get("name"))
            img = node.get("image")
            if isinstance(img, list):
                out.setdefault("images", [i for i in img if isinstance(i, str)][:5])
            elif isinstance(img, str):
                out.setdefault("images", [img])
            offers = node.get("offers") or {}
            if isinstance(offers, list) and offers:
                offers = offers[0]
            if isinstance(offers, dict):
                out.setdefault("price", _first_number(offers.get("price")))
                out.setdefault("currency_hint", offers.get("priceCurrency"))
    return out


def _extract_meta(soup):
    out = {}

    def meta(attr, val):
        el = soup.find("meta", attrs={attr: val})
        return el.get("content") if el and el.get("content") else None

    out["title"] = meta("property", "og:title") or (soup.title.string.strip() if soup.title and soup.title.string else None)
    img = meta("property", "og:image")
    if img:
        out["images"] = [img]
    price = (meta("property", "og:price:amount") or meta("property", "product:price:amount")
             or meta("itemprop", "price"))
    out["price"] = _first_number(price)
    out["currency_hint"] = meta("property", "og:price:currency") or meta("property", "product:price:currency")
    return out


def fetch_product(url: str) -> dict:
    url = validate_url(url)
    host = urlparse(url).hostname or ""
    result = {
        "url": url,
        "source": source_of(host),
        "title": None,
        "price": None,
        "currency_hint": None,
        "images": [],
        "platform": None,
        "status_code": None,
        "needs_manual": True,
        "note": "",
    }

    session = requests.Session()

    # Shopify own-store fast path.
    shop = try_shopify_json(url, session)
    if shop.get("title") or shop.get("price"):
        result.update({k: v for k, v in shop.items() if v})
        result["needs_manual"] = result.get("price") is None
        result["note"] = "Extracted via Shopify product JSON."
        return result

    start = time.monotonic()
    try:
        resp = session.get(url, headers=HEADERS, timeout=TIMEOUT)
        result["status_code"] = resp.status_code
        result["load_time_ms"] = int((time.monotonic() - start) * 1000)
        html = resp.text or ""
    except RequestException as e:
        result["note"] = f"Fetch failed: {e}. Ask the user for product name + cost."
        return result

    if result["status_code"] and result["status_code"] >= 400:
        result["note"] = (f"Site returned {result['status_code']} "
                          f"(bot-blocked is common on {result['source']}). "
                          "Ask the user for product name + cost.")
        return result

    if BeautifulSoup is None:
        result["note"] = "beautifulsoup4 not installed; cannot parse HTML."
        return result

    soup = BeautifulSoup(html, "html.parser")
    data = _extract_meta(soup)
    for k, v in _extract_jsonld(soup).items():
        if v and not data.get(k):
            data[k] = v

    for k in ("title", "price", "currency_hint", "images"):
        if data.get(k):
            result[k] = data[k]

    if "shopify" in html.lower() or "cdn.shopify.com" in html.lower():
        result["platform"] = "shopify"

    result["needs_manual"] = not (result["title"] and result["price"])
    if result["needs_manual"]:
        missing = [k for k in ("title", "price") if not result[k]]
        result["note"] = (f"Could not extract {', '.join(missing)} from static HTML "
                          f"(common on {result['source']} — prices load via JavaScript). "
                          "Ask the user to confirm product name + their unit cost.")
    else:
        result["note"] = "Extracted from page metadata."
    return result


def main():
    p = argparse.ArgumentParser(description="Best-effort product extractor from a link")
    p.add_argument("url", help="Product URL (AliExpress / Alibaba / Shopify / generic)")
    args = p.parse_args()
    try:
        print(json.dumps(fetch_product(args.url), ensure_ascii=False, indent=2))
    except ValueError as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
