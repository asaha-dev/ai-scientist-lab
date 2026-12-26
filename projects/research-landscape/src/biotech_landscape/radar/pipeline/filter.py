from biotech_landscape.radar.fetchers.base import Item


def passes(item: Item, axis_config: dict) -> bool:
    """
    Keyword filter on title + text. If no keywords are configured for this
    axis, every item passes (the fetcher config is already specific enough).
    """
    keywords = axis_config.get("keywords", [])
    if not keywords:
        return True
    haystack = (item.title + " " + item.text).lower()
    return any(kw.lower() in haystack for kw in keywords)


def apply(items: list[Item], axes_config: dict) -> list[Item]:
    return [item for item in items if passes(item, axes_config.get(item.axis, {}))]
