def keyword_key(name: str) -> str:
    """Compare Robot keyword names without changing their display spelling."""
    return "".join(name.casefold().replace("_", "").split())
