"""Optional, read-only discovery. Unmapped repositories are links, not executable packages."""
import json
import re

from rf_rag.index.url_source import MARKETSQUARE, download
from .profiles import REPOSITORIES


def marketsquare_projects():
    known = {}
    for name, repo in REPOSITORIES.items():
        known.setdefault(repo.casefold(), []).append(name)
    repos = {}
    for page in range(1, 6):
        data = json.loads(download(MARKETSQUARE, require_suffix=False, market_page=page))
        if not isinstance(data, list) or len(data) > 100:
            raise ValueError("Invalid repository list.")
        for item in data:
            if not isinstance(item, dict) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", str(item.get("name"))):
                raise ValueError("Invalid repository name.")
            slug = item["name"]
            if slug in (".", "..") or item.get("full_name", "").casefold() != ("MarketSquare/" + slug).casefold():
                raise ValueError("Invalid repository owner.")
            repos[slug] = dict(name=slug, libraries=known.get(("MarketSquare/" + slug).casefold(), []),
                               archived=item.get("archived") is True)
        if len(data) < 100:
            return sorted(repos.values(), key=lambda row: row["name"].casefold())
    raise ValueError("Repository list exceeds the configured limit.")
