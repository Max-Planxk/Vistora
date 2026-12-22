"""Deterministic, explainable English preference parsing.

This is rule-based NLP (not a trained language model). It turns supported phrases
into typed constraints; the existing ML recommenders still perform ranking.
"""
from dataclasses import dataclass
import re

from .engine import RecommendationEngine, Recommendation

# Map everyday wording to the actual MovieLens genre columns.
GENRE_ALIASES = {
    "sci_fi": ("science fiction", "sci-fi", "sci fi", "scifi"),
    "film_noir": ("film noir", "film-noir", "noir"),
    "action": ("action",),
    "adventure": ("adventure", "adventures"),
    "animation": ("animation", "animated", "cartoons"),
    "childrens": ("children's", "children", "kids", "kid-friendly"),
    "comedy": ("comedy", "comedies", "funny"),
    "crime": ("crime",),
    "documentary": ("documentary", "documentaries"),
    "drama": ("drama", "dramas"),
    "fantasy": ("fantasy",),
    "horror": ("horror", "scary"),
    "musical": ("musical", "musicals"),
    "mystery": ("mystery", "mysteries"),
    "romance": ("romance", "romantic"),
    "thriller": ("thriller", "thrillers", "suspense"),
    "war": ("war", "war movies"),
    "western": ("western", "westerns"),
}
_ALIASES = {phrase: genre for genre, phrases in GENRE_ALIASES.items() for phrase in phrases}
_GENRE = re.compile(r"\b(?:" + "|".join(re.escape(p) for p in sorted(_ALIASES, key=len, reverse=True)) + r")\b")
_NEG = re.compile(r"\b(?:no|not|without|avoid|exclude|except|anything but|don't want|don't like|do not want|do not like)\s+(?:any\s+)?$")
_CONTINUE = re.compile(r"\s*(?:(?:,\s*)?(?:or|and|nor)\s*|,\s*)$")
_MOODS = (
    (r"\b(?:bored|boring|something exciting)\b", "bored", ("action", "adventure", "comedy", "thriller")),
    (r"\b(?:binge(?:[ -]?watch(?:ing)?)?|movie marathon)\b", "binge", ("action", "adventure", "comedy", "thriller")),
    (r"\b(?:relax(?:ing)?|feel good|feel-good|lighthearted|cheer me up)\b", "relax", ("comedy", "animation", "romance")),
    (r"\b(?:date night|date-night)\b", "date_night", ("romance", "comedy")),
)
_MODEL_ALIASES = {
    "popularity": r"\b(?:popular|trending|most watched|most rated)\b",
    "weighted": r"\b(?:top rated|top-rated|highest rated|highly rated|best rated)\b",
    "content": r"\b(?:content based|content-based|genre based|genre-based)\b",
    "user_knn": r"\b(?:user knn|user-knn|user based|user-based)\b",
    "item_knn": r"\b(?:item knn|item-knn|item based|item-based)\b",
    "als": r"\b(?:als|matrix factorization|personalized|personalised)\b",
}
_YEAR = r"(?:18|19|20)\d{2}"


@dataclass(frozen=True)
class Preferences:
    query: str
    model: str
    k: int
    genres: tuple[str, ...] = ()
    any_genres: tuple[str, ...] = ()
    exclude_genres: tuple[str, ...] = ()
    min_year: int | None = None
    max_year: int | None = None
    mood: str | None = None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class QueryResult:
    preferences: Preferences
    recommendations: tuple[Recommendation, ...]


def parse_preferences(query: str, *, user_id: int | None = None,
                      default_k: int = 10, model: str | None = None) -> Preferences:
    """Parse supported phrases and make assumptions observable in notes."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Enter a non-empty movie request.")
    text = query.lower().replace("’", "'").replace("–", "-").replace("—", "-")
    notes = []
    # Explicit count: never confuse years, durations or user IDs with top-K.
    number = re.search(r"\b(?:top|recommend|suggest|give me|show me)\s+(\d{1,3})\b|\b(\d{1,3})\s+(?:movies|films|recommendations)\b", text)
    k = int(number.group(1) or number.group(2)) if number else default_k
    RecommendationEngine._check_k(k)

    positive, negative, connectors = [], [], []
    previous_end = None
    previous_negative = False
    for match in _GENRE.finditer(text):
        genre = _ALIASES[match.group()]
        gap = text[previous_end:match.start()] if previous_end is not None else ""
        explicit_negation = bool(_NEG.search(text[:match.start()]))
        inherited = previous_negative and bool(_CONTINUE.fullmatch(gap))
        if explicit_negation or inherited:
            negative.append(genre)
            previous_negative = True
        else:
            if positive:
                connectors.append("or" if re.fullmatch(r"\s+or\s+", gap) else "and")
            positive.append(genre)
            previous_negative = False
        previous_end = match.end()

    positive = tuple(dict.fromkeys(positive))
    negative = tuple(dict.fromkeys(negative))
    if set(positive) & set(negative):
        raise ValueError("A genre is both requested and excluded. Please clarify.")
    if "or" in connectors and "and" in connectors:
        raise ValueError("Mixed AND/OR genre requests are not supported yet. Use only 'and' or only 'or'.")
    required = () if "or" in connectors else positive
    any_genres = positive if "or" in connectors else ()

    mood = None
    for pattern, name, options in _MOODS:
        if re.search(pattern, text):
            mood = name
            if not positive:
                any_genres = tuple(g for g in options if g not in negative)
                if any_genres:
                    notes.append(f"Mood '{name}' mapped to genres: {', '.join(any_genres)} (heuristic).")
                else:
                    notes.append("All mood-associated genres were excluded; using the remaining catalogue.")
            else:
                notes.append("Explicit genres take priority over mood suggestions.")
            break
    if mood == "binge":
        notes.append("MovieLens has no runtime or series metadata; binge suitability is only a genre suggestion.")

    # Parse release boundaries. Multiple constraints intersect.
    low, high = [], []
    for a, b in re.findall(rf"\b(?:between\s+)?({_YEAR})\s*(?:-|to|and)\s*({_YEAR})\b", text):
        if int(a) > int(b):
            raise ValueError("Year range is reversed.")
        low.append(int(a)); high.append(int(b))
    for year in re.findall(rf"\b(?:after|later than)\s+({_YEAR})\b", text):
        low.append(int(year) + 1)
    for year in re.findall(rf"\b(?:since|from|at least)\s+({_YEAR})\b(?!\s*(?:-|to|and)\s*{_YEAR})", text):
        low.append(int(year))
    for year in re.findall(rf"\b(?:before|earlier than)\s+({_YEAR})\b", text):
        high.append(int(year) - 1)
    for year in re.findall(rf"\b(?:until|through|up to)\s+({_YEAR})\b", text):
        high.append(int(year))
    for decade in re.findall(r"\b((?:19|20)\d0|[1-9]0)'?s\b", text):
        start = int(decade) if len(decade) == 4 else 1900 + int(decade)
        low.append(start); high.append(start + 9)
    for year in re.findall(rf"\b(?:released in|from the year|in the year|in)\s+({_YEAR})\b", text):
        low.append(int(year)); high.append(int(year))
    min_year, max_year = max(low, default=None), min(high, default=None)
    if min_year is not None and max_year is not None and min_year > max_year:
        raise ValueError("Release-year constraints conflict.")
    # Avoid presenting historical popularity as live trends or inferring unavailable metadata.
    if re.search(r"\b(?:latest|newest|new releases?|recent|trending|modern)\b", text):
        notes.append("MovieLens 100K is historical; current releases or live trends cannot be verified.")
    if re.search(r"\b(?:minutes?|hours?|short movies?|long movies?|runtime|netflix|prime video|disney)\b", text):
        notes.append("Runtime and streaming availability are not available and were not used as filters.")
    if re.search(r"\b(?:similar to|like the movie|like the film)\b", text):
        notes.append("Title similarity is handled by the search and similar commands, not this parser.")

    if model is None:
        matched = [name for name, pattern in _MODEL_ALIASES.items() if re.search(pattern, text)]
        if len(matched) > 1:
            notes.append("Multiple ranking methods mentioned; using the first recognized method.")
        model = matched[0] if matched else ("als" if user_id is not None else "popularity")
    if model not in RecommendationEngine.MODELS:
        raise ValueError(f"Unknown model {model!r}.")
    if not (required or any_genres or negative or low or high or mood):
        notes.append("No supported genre, mood or year constraint detected; using the selected ranking.")

    return Preferences(query.strip(), model, k, required, any_genres, negative,
                       min_year, max_year, mood, tuple(notes))


def recommend_from_query(engine: RecommendationEngine, query: str, *,
                         user_id=None, default_k=10, model=None) -> QueryResult:
    preferences = parse_preferences(query, user_id=user_id, default_k=default_k, model=model)
    recs = engine.recommend(user_id=user_id, model=preferences.model, k=preferences.k,
                            genres=preferences.genres, min_year=preferences.min_year,
                            max_year=preferences.max_year, any_genres=preferences.any_genres,
                            exclude_genres=preferences.exclude_genres)
    return QueryResult(preferences, tuple(recs))
