"""TinyFish research client.

Implements the PRD section 8.5 research process against TinyFish's public APIs:

    Search  GET  https://api.search.tinyfish.ai   -> ranked results with URLs
    Fetch   POST https://api.fetch.tinyfish.ai    -> page text for the top results

Flow: search for the topic, take the top results, fetch their page text so the
model has real source material to ground a quote or statistic in, then return
ResearchSource records. A result without a usable URL is discarded, because
section 8.6 forbids using a claim that cannot be attributed.

Both endpoints authenticate with an `X-API-Key` header. Search and Fetch are
free on TinyFish's pricing; only Agent and Browser consume credits.

Hosts and paths stay overridable through environment variables so the service
can be pointed at a proxy or a future API version without a code change.
"""

from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any

import httpx

from ..config import settings
from ..errors import InvalidCredentialsError, TinyFishError, TinyFishTimeoutError, redact
from ..models import ResearchSource

logger = logging.getLogger(__name__)

# How many search hits to pull page text for. Fetch accepts up to 10 URLs, but
# each one adds latency to an interactive request.
_FETCH_TOP_N = 3
# Characters of page text handed back per source. Enough for the model to pull
# an accurate quote or figure; short enough to keep the tool result small.
_TEXT_BUDGET = 2200

_DOMAIN_TYPE = {
    "fact": "web",
    "quote": "news",
    "statistic": "research_paper",
    "example": "web",
    "image": "web",
}

_WHITESPACE = re.compile(r"\s+")


def _tidy(text: str, limit: int) -> str:
    cleaned = _WHITESPACE.sub(" ", (text or "").strip())
    return cleaned[:limit].strip()


class TinyFishClient:
    def __init__(self, api_key: str, project_id: str | None = None) -> None:
        if not api_key or not api_key.strip():
            raise InvalidCredentialsError("A TinyFish API key is required.")
        self._api_key = api_key.strip()
        # Not used by Search/Fetch, but accepted so accounts that scope requests
        # by project keep working if TinyFish adds the header later.
        self._project_id = (project_id or "").strip() or None

    def _headers(self) -> dict[str, str]:
        headers = {"X-API-Key": self._api_key, "Accept": "application/json"}
        if self._project_id:
            headers["X-Project-Id"] = self._project_id
        return headers

    # -- transport -------------------------------------------------------

    @staticmethod
    def _network_error(url: str, exc: Exception) -> TinyFishError:
        host = httpx.URL(url).host
        return TinyFishError(
            f"Could not reach TinyFish at {host}. This is a connection problem, not a "
            "rejected key — check network access to that host, or set TINYFISH_SEARCH_URL "
            "if your account uses a different endpoint.",
            detail=type(exc).__name__,
        )

    def _check_status(self, response: httpx.Response, what: str) -> None:
        if response.status_code in (401, 403):
            raise InvalidCredentialsError(
                "TinyFish rejected this API key. Check it at agent.tinyfish.ai/api-keys."
            )
        if response.status_code == 429:
            raise TinyFishError("TinyFish is rate-limiting this key. Try again shortly.")
        if response.status_code >= 400:
            raise TinyFishError(
                f"TinyFish {what} failed (HTTP {response.status_code}).",
                detail=redact(response.text[:200]),
            )

    async def _search(self, client: httpx.AsyncClient, params: dict[str, Any]) -> list[dict[str, Any]]:
        url = settings.tinyfish_search_url
        try:
            response = await client.get(url, headers=self._headers(), params=params)
        except httpx.TimeoutException:
            raise TinyFishTimeoutError(
                "TinyFish search timed out. Continuing with transcript-based hooks."
            ) from None
        except httpx.HTTPError as exc:
            raise self._network_error(url, exc) from None

        self._check_status(response, "search")
        try:
            payload = response.json()
        except ValueError:
            raise TinyFishError("TinyFish search returned a non-JSON response.") from None

        results = payload.get("results")
        return [r for r in results if isinstance(r, dict)] if isinstance(results, list) else []

    async def _fetch(
        self, client: httpx.AsyncClient, urls: list[str], purpose: str, want_images: bool
    ) -> dict[str, dict[str, Any]]:
        """Fetch page text. Returns {url: result}. Never raises — fetch is an
        enrichment step, and search snippets are a usable fallback."""
        if not urls:
            return {}

        body: dict[str, Any] = {
            "urls": urls[:_FETCH_TOP_N],
            "format": "markdown",
            "purpose": purpose[:2000],
            "links": False,
            "image_links": want_images,
            "per_url_timeout_ms": 20000,
        }
        try:
            response = await client.post(
                settings.tinyfish_fetch_url, headers=self._headers(), json=body
            )
            if response.status_code in (401, 403):
                raise InvalidCredentialsError("TinyFish rejected this API key.")
            if response.status_code >= 400:
                logger.info("TinyFish fetch returned HTTP %s; using snippets.", response.status_code)
                return {}
            payload = response.json()
        except InvalidCredentialsError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            logger.info("TinyFish fetch unavailable (%s); using snippets.", type(exc).__name__)
            return {}

        out: dict[str, dict[str, Any]] = {}
        for row in payload.get("results") or []:
            if not isinstance(row, dict):
                continue
            for key in (row.get("url"), row.get("final_url")):
                if isinstance(key, str) and key:
                    out[key] = row
        return out

    # -- public ----------------------------------------------------------

    async def validate(self) -> str:
        """Credential check: a minimal search. Search is free, so this costs nothing."""
        async with httpx.AsyncClient(timeout=settings.tinyfish_timeout, follow_redirects=True) as client:
            await self._search(client, {"query": "tinyfish", "page": 0})
        return "TinyFish connection verified"

    async def research(
        self,
        topic: str,
        hook_type: str = "fact",
        search_context: str = "",
        learner_level: str = "General learner",
        preferred_source_type: str = "",
    ) -> list[ResearchSource]:
        topic = (topic or "").strip()
        if not topic:
            return []

        purpose = (
            f"Find a verifiable {hook_type} to open learning content for a "
            f"{learner_level}. {search_context}".strip()
        )
        params: dict[str, Any] = {
            "query": topic,
            "purpose": purpose[:2000],
            "domain_type": _DOMAIN_TYPE.get(hook_type, "web"),
        }
        if preferred_source_type.strip():
            params["purpose"] = f"{params['purpose']} Prefer {preferred_source_type.strip()} sources."[:2000]

        today = date.today().isoformat()

        async with httpx.AsyncClient(timeout=settings.tinyfish_timeout, follow_redirects=True) as client:
            hits = await self._search(client, params)
            if not hits:
                return []

            urls = [h["url"] for h in hits[:_FETCH_TOP_N] if isinstance(h.get("url"), str)]
            pages = await self._fetch(client, urls, purpose, want_images=hook_type == "image")

        sources: list[ResearchSource] = []
        for hit in hits[:_FETCH_TOP_N]:
            url = hit.get("url")
            if not isinstance(url, str) or not url.lower().startswith(("http://", "https://")):
                continue

            page = pages.get(url, {})
            page_text = page.get("text") if isinstance(page.get("text"), str) else ""

            if hook_type == "image":
                images = page.get("image_links") or []
                image_url = next((i for i in images if isinstance(i, str) and i.startswith("http")), "")
                if image_url:
                    url = image_url

            authors = hit.get("authors")
            speaker = ""
            if isinstance(authors, list) and authors:
                speaker = str(authors[0])
            elif isinstance(page.get("author"), str):
                speaker = page["author"]

            # Prefer real page text; fall back to the search snippet.
            content = _tidy(page_text, _TEXT_BUDGET) or _tidy(str(hit.get("snippet") or ""), _TEXT_BUDGET)
            if not content:
                continue

            sources.append(
                ResearchSource(
                    content_type=hook_type,
                    content=content,
                    exact_quote="",
                    speaker=speaker,
                    source_title=str(hit.get("title") or page.get("title") or "").strip(),
                    publisher=str(hit.get("publisher") or hit.get("site_name") or "").strip(),
                    source_url=url,
                    publication_date=str(hit.get("date") or page.get("published_date") or "").strip(),
                    retrieved_date=today,
                    # Search returns results ranked; convert position to a rough
                    # confidence rather than inventing a score.
                    confidence=round(max(0.4, 1.0 - 0.15 * (len(sources))), 2),
                )
            )

        return sources
