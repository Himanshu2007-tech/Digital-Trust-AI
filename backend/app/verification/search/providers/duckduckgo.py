import html
import logging
import re
import xml.etree.ElementTree as ET
from typing import List
from urllib.parse import quote, urlparse
import httpx

from app.verification.search.base import SearchProvider
from app.verification.search.models import NormalizedSearchResult
from app.verification.search.normalizer import validate_and_normalize_result

logger = logging.getLogger(__name__)


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    unescaped = html.unescape(raw)
    cleaned = re.sub(r"<[^>]+>", " ", unescaped)
    return re.sub(r"\s+", " ", cleaned).strip()


class DuckDuckGoSearchProvider(SearchProvider):
    """
    Zero-API-key live search provider combining Google News RSS, Wikipedia search API,
    and DDGS web search so verification remains fast, accurate, and resilient.
    """

    @property
    def provider_name(self) -> str:
        return "duckduckgo"

    def is_configured(self) -> bool:
        return True

    def _search_google_news_rss(
        self, query: str, max_results: int = 5, edition: tuple = ("en-IN", "IN", "IN:en")
    ) -> List[NormalizedSearchResult]:
        results: List[NormalizedSearchResult] = []
        url = "https://news.google.com/rss/search"
        hl, gl, ceid = edition
        params = {"q": query, "hl": hl, "gl": gl, "ceid": ceid}
        try:
            with httpx.Client(timeout=7.0, follow_redirects=True) as client:
                resp = client.get(url, params=params, headers={"User-Agent": "Mozilla/5.0 TruthLensAI/1.0"})
                if resp.status_code != 200 or not resp.text:
                    return results
                root = ET.fromstring(resp.text)
                for item in root.findall(".//item")[:max_results]:
                    raw_title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    pub_date = (item.findtext("pubDate") or "").strip() or None
                    desc = _strip_html(item.findtext("description") or "")
                    source_el = item.find("source")
                    publisher_name = (source_el.text or "").strip() if source_el is not None and source_el.text else None
                    source_root_url = source_el.attrib.get("url", "") if source_el is not None else ""
                    domain_override = urlparse(source_root_url).netloc if source_root_url else None

                    clean_title = raw_title
                    if publisher_name and clean_title.endswith(f" - {publisher_name}"):
                        clean_title = clean_title[: -(len(publisher_name) + 3)].strip()

                    snippet = desc if desc and desc.lower() != raw_title.lower() else clean_title

                    norm = validate_and_normalize_result(
                        title=clean_title,
                        url=link,
                        snippet=snippet,
                        query=query,
                        provider="google_news_rss",
                        published_at=pub_date,
                        publisher_override=publisher_name,
                        domain_override=domain_override,
                    )
                    if norm:
                        results.append(NormalizedSearchResult(**norm))
        except Exception as exc:
            logger.warning(f"Google News RSS search skipped for '{query}': {exc}")
        return results

    def _search_wikipedia(self, query: str, max_results: int = 3) -> List[NormalizedSearchResult]:
        results: List[NormalizedSearchResult] = []
        url = "https://en.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": max_results,
            "format": "json",
        }
        try:
            with httpx.Client(timeout=6.0) as client:
                resp = client.get(url, params=params, headers={"User-Agent": "TruthLensAI/1.0"})
                if resp.status_code != 200:
                    return results
                items = resp.json().get("query", {}).get("search", [])
                for item in items:
                    title = (item.get("title") or "").strip()
                    snippet = _strip_html(item.get("snippet") or "")
                    if not title:
                        continue
                    slug = quote(title.replace(" ", "_"))
                    wiki_url = f"https://en.wikipedia.org/wiki/{slug}"
                    # Fetch clean lead extract via REST summary API to avoid citation fragments
                    try:
                        sum_resp = client.get(
                            f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}",
                            headers={"User-Agent": "TruthLensAI/1.0"},
                        )
                        if sum_resp.status_code == 200:
                            extract = (sum_resp.json().get("extract") or "").strip()
                            if extract:
                                snippet = extract[:600]
                    except Exception:
                        pass
                    if not snippet:
                        continue
                    norm = validate_and_normalize_result(
                        title=f"{title} - Wikipedia",
                        url=wiki_url,
                        snippet=snippet,
                        query=query,
                        provider="wikipedia",
                        publisher_override="Wikipedia",
                        domain_override="en.wikipedia.org",
                    )
                    if norm:
                        results.append(NormalizedSearchResult(**norm))
        except Exception as exc:
            logger.warning(f"Wikipedia API search skipped for '{query}': {exc}")
        return results

    def search(self, query: str, max_results: int = 5) -> List[NormalizedSearchResult]:
        results: List[NormalizedSearchResult] = []
        seen_urls = set()

        news_quota = max(2, (max_results + 1) // 2)
        wiki_quota = max(1, max_results // 3)

        # 1. Google News RSS (fresh reporting & fact-checks across global/India editions)
        news_results = self._search_google_news_rss(query, max_results=news_quota, edition=("en-IN", "IN", "IN:en"))
        if len(news_results) < news_quota:
            us_news = self._search_google_news_rss(query, max_results=news_quota, edition=("en-US", "US", "US:en"))
            news_results.extend(us_news)

        # 2. Wikipedia search API (fast, reliable factual context & historical dates)
        wiki_results = self._search_wikipedia(query, max_results=wiki_quota)

        # Interleave news + encyclopedia results
        max_len = max(len(news_results), len(wiki_results))
        for idx in range(max_len):
            for bucket in (news_results, wiki_results):
                if idx < len(bucket):
                    item = bucket[idx]
                    if item.canonical_url not in seen_urls:
                        seen_urls.add(item.canonical_url)
                        results.append(item)
                        if len(results) >= max_results:
                            return results

        # 3. Supplement with DDGS web search only if still below max_results,
        # bounded by a strict 4s wall-clock cap so UI verification never hangs on slow scrapers.
        if len(results) < max_results:
            from concurrent.futures import ThreadPoolExecutor

            remaining = max_results - len(results)

            def _run_ddgs():
                try:
                    from ddgs import DDGS
                except ImportError:
                    from duckduckgo_search import DDGS
                return list(
                    DDGS(timeout=3).text(
                        query,
                        max_results=remaining,
                        backend="brave",
                    )
                )

            try:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    raw_results = pool.submit(_run_ddgs).result(timeout=4.0)
                for item in raw_results:
                    norm = validate_and_normalize_result(
                        title=item.get("title", ""),
                        url=item.get("href", ""),
                        snippet=item.get("body", ""),
                        query=query,
                        provider=self.provider_name
                    )
                    if norm and norm["canonical_url"] not in seen_urls:
                        seen_urls.add(norm["canonical_url"])
                        results.append(NormalizedSearchResult(**norm))
            except Exception as exc:
                logger.info(f"DDGS supplement skipped/timed out for '{query}': {exc}")

        return results[:max_results]
