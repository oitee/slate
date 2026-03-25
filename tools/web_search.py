"""
tools/web_search.py — Tavily Web Search
========================================

Wraps the Tavily search and extract APIs for use by the research agent.
Searches are biased toward Indian legal sources via domain filtering.

WHY TAVILY OVER GOOGLE?
  Tavily is purpose-built for AI agents — it returns clean, structured results
  (title, URL, snippet) without needing to scrape HTML. It also supports
  domain filtering so we can prioritise Indian legal databases.
"""

import os
from typing import Optional

from dotenv import load_dotenv
from tavily import TavilyClient

load_dotenv()

# Domains prioritised for Indian legal research
# Tavily will prefer results from these sources
LEGAL_DOMAINS: list[str] = [
    "indiankanoon.org",
    "livelaw.in",
    "barandbench.com",
    "scconline.com",
    "supremecourtofindia.nic.in",
    "sci.gov.in",
    "main.sci.gov.in",
    "latestlaws.com",
    "lawmin.gov.in",
]

_client: Optional[TavilyClient] = None


def _get_client() -> TavilyClient:
    """Lazily initialise the Tavily client (only once per run)."""
    global _client
    if _client is None:
        api_key = os.getenv("TAVILY_API_KEY")
        if not api_key:
            raise ValueError(
                "TAVILY_API_KEY is not set. "
                "Please add it to your .env file and run again."
            )
        _client = TavilyClient(api_key=api_key)
    return _client


def web_search(query: str, max_results: int = 5) -> list[dict]:
    """
    Search for Indian legal content using Tavily.

    Args:
        query:       The search query string.
                     Good queries are specific, e.g.:
                     "right to privacy Article 21 India Supreme Court"
                     "Maneka Gandhi v Union of India holding"
        max_results: Maximum number of results to return (default 5).

    Returns:
        A list of result dicts, each containing:
          - title (str): page title
          - url   (str): source URL
          - content (str): snippet / summary of the page
          - score  (float): Tavily relevance score
        Returns an empty list on failure (so one failed search
        doesn't crash the whole pipeline).
    """
    try:
        client = _get_client()
        response = client.search(
            query=query,
            max_results=max_results,
            search_depth="advanced",
            include_domains=LEGAL_DOMAINS,
        )
        results = response.get("results", [])
        return results
    except Exception as e:
        # Log but don't crash — a missing search result leads to YELLOW grade,
        # not a pipeline failure.
        print(f"   [WARNING] Search failed for '{query[:60]}...': {e}")
        return []


def extract_url_content(url: str) -> str:
    """
    Fetch and extract the full text content of a specific URL.

    Useful when a search result looks highly relevant and you want
    the full article text rather than just the snippet.

    Args:
        url: The URL to extract.

    Returns:
        Raw text content, or empty string on failure.
    """
    try:
        client = _get_client()
        result = client.extract(urls=[url])
        if result and result.get("results"):
            return result["results"][0].get("raw_content", "")
    except Exception as e:
        print(f"   [WARNING] URL extraction failed for '{url}': {e}")
    return ""
