# Phase 06 — Natural-language preferences

Vistora now has a deterministic English query interpreter sitting between the user
and the trained recommendation engine.

```text
User query → regex/phrase extraction → Preferences → catalogue eligibility mask
                → selected ML model ranking → recommendations + interpretation
```

The parser is rule-based NLP, not a trained classifier or an LLM. No internet,
API key, additional dependency or retraining is required. Its rules make it easy
to inspect why a request produced its results.

## Try it

From the project root with the existing virtual environment active:

```bash
python -m vistora ask "I'm bored, suggest 5 movies" --user 1
python -m vistora ask "Top 5 sci-fi comedy movies from the 90s" --user 1
python -m vistora ask "Action or comedy, no horror"
python -m vistora ask "Binge watch some adventure movies" --user 1
python -m vistora ask "Top rated dramas before 1980"
python -m vistora --json ask "Top 3 action movies before 1990" --user 1
python -m unittest discover -s tests -v
```

The CLI prints the interpreted preferences, then matching unseen movies.
An explicit query count takes priority over the default `--k`.
The model defaults to ALS for a specified user and popularity without one.
Recognized ranking phrases or an explicit `--model` can override the default.

- Multiple explicit genres normally mean AND; a simple OR list matches any.
- Negated genres exclude films from all rankings and fallbacks.
- Release-year filters are inclusive internally; "before" and "after" are strict.
- Mood phrases infer an OR genre list only when explicit genres are absent.
- If no movies match, the engine returns no results instead of silently relaxing constraints.

## Python API

```python
from vistora import RecommendationEngine, recommend_from_query

engine = RecommendationEngine()
result = recommend_from_query(engine, "Top 5 sci-fi movies before 1995", user_id=1)
print(result.preferences)
for movie in result.recommendations:
    print(movie.title)
```

## Limitations

MovieLens 100K contains older films and genre flags, not runtime, streaming
availability, current trends, detailed plot descriptions or real mood labels.
A phrase such as "binge watch" maps to approximate genre preferences, not measured
binge suitability. Unsupported metadata is explained; no synthetic data is invented.
This parser handles common English patterns, not all natural language, complex
negation, mixed AND/OR expressions or arbitrary titles. For title similarity, use
`search` and `similar`. It is not a conversational chatbot or a learned NLP model.
