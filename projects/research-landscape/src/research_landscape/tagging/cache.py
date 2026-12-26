"""Run a tagger only on papers it hasn't tagged yet.

Model-based taggers (embedding, Claude) are slow or cost money, so their tags are
cached in the application state under the tagger's id. A new id (different model, prompt,
thresholds or version) naturally misses the cache and re-tags everything.
"""

from collections.abc import Sequence

from lab_publications import Publication

from research_landscape.state import LandscapeState
from research_landscape.tagging import PaperTags, Tagger


def tag_with_cache(
    tagger: Tagger, papers: Sequence[Publication], state: LandscapeState
) -> dict[str, PaperTags]:
    """Tags for every paper: cached ones from the state, the rest freshly computed."""
    cached = state.get_tags(tagger.id, (p.id for p in papers))
    missing = [p for p in papers if p.id not in cached]
    fresh = tagger.tag(missing) if missing else {}
    if fresh:
        state.put_tags(fresh)
    return {**cached, **fresh}
