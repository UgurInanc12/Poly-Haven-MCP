"""Poly Haven's public catalog, with bounded in-process metadata caching."""

import re
from functools import lru_cache
from time import monotonic
from typing import Annotated, Literal

import httpx
from pydantic import Field

SOURCE = "https://polyhaven.com"
HEADERS = {"User-Agent": "Poly-Haven-MCP/0.1 (+https://github.com/UgurInanc12/Poly-Haven-MCP)"}
TYPES = ("hdris", "textures", "models")
Kind = Literal["all", "hdris", "textures", "models"]
AssetId = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,128}$")]
Limit = Annotated[int, Field(ge=1, le=50)]
Offset = Annotated[int, Field(ge=0)]


def request(url: str) -> httpx.Response:
    try:
        response = httpx.get(url, headers=HEADERS, timeout=30)
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise ValueError(f"Poly Haven returned HTTP {exc.response.status_code} for {url}") from exc
    except httpx.RequestError as exc:
        raise ValueError(f"Cannot reach Poly Haven: {exc}") from exc
    return response


@lru_cache(maxsize=32)
def _fetch(path: str, interval: int) -> dict:
    result = request(f"https://api.polyhaven.com/{path}").json()
    if not isinstance(result, dict):
        raise TypeError("Unexpected Poly Haven API response")
    return result


def fetch(path: str) -> dict:
    return _fetch(path, int(monotonic() // 300))


def page(items: list, limit: int, offset: int) -> dict:
    return {
        "source": SOURCE,
        "total": len(items),
        "offset": offset,
        "items": items[offset : offset + limit],
    }


def search_assets(
    query: str = "", kind: Kind = "all", category: str = "", limit: Limit = 10, offset: Offset = 0
) -> dict[str, object]:
    """Search Poly Haven by English name, ID, tags or category. All words must match."""
    words = re.findall(r"[^\W_]+", query.casefold())
    matches: list[dict] = []
    for key, info in fetch("assets").items():
        if info.get("type") not in range(len(TYPES)):
            continue
        group = TYPES[info["type"]]
        if kind != "all" and group != kind:
            continue
        categories = info.get("categories") or []
        if category and category.casefold() not in [c.casefold() for c in categories]:
            continue
        name = info["name"]
        text = " ".join([key, name, *categories, *(info.get("tags") or [])]).casefold()
        if all(word in text for word in words):
            matches.append(
                {
                    "id": key,
                    "name": name,
                    "kind": group,
                    "categories": categories,
                    "url": f"{SOURCE}/a/{key}",
                    "thumbnail": info.get("thumbnail_url"),
                }
            )
    matches.sort(key=lambda item: (item["id"] != query, item["name"].casefold()))
    return page(matches, limit, offset)
