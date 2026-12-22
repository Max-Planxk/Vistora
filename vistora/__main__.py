"""Run Vistora at the command line: python -m vistora --help."""
import argparse
import json
from dataclasses import asdict

from .engine import RecommendationEngine
from .preferences import recommend_from_query


def main(argv=None):
    parser = argparse.ArgumentParser(description="Vistora movie recommender")
    parser.add_argument("--data-dir", help="Path to processed data (default: datasets/processed)")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    commands = parser.add_subparsers(dest="command", required=True)
    recommend = commands.add_parser("recommend", help="Get personalized or anonymous recommendations")
    recommend.add_argument("--user", type=int)
    recommend.add_argument("--model", choices=RecommendationEngine.MODELS, default="als")
    recommend.add_argument("--k", type=int, default=10)
    recommend.add_argument("--genre", action="append", default=[], help="Repeat to require multiple genres")
    recommend.add_argument("--min-year", type=int)
    recommend.add_argument("--max-year", type=int)
    search = commands.add_parser("search", help="Find original movie IDs by title")
    search.add_argument("query")
    search.add_argument("--k", type=int, default=10)
    similar = commands.add_parser("similar", help="Find genre-similar movies from a movie ID")
    similar.add_argument("movie_id", type=int)
    similar.add_argument("--k", type=int, default=10)
    similar.add_argument("--genre", action="append", default=[])
    ask = commands.add_parser("ask", help="Recommend movies from an English preference request")
    ask.add_argument("query")
    ask.add_argument("--user", type=int)
    ask.add_argument("--model", choices=RecommendationEngine.MODELS)
    ask.add_argument("--k", type=int, default=10, help="Default result count; explicit query count takes priority")
    commands.add_parser("genres", help="List available genre filters")
    args = parser.parse_args(argv)
    try:
        engine = RecommendationEngine(args.data_dir)
        if args.command == "genres":
            print(", ".join(engine.genres))
            return
        if args.command == "recommend":
            rows = engine.recommend(args.user, args.model, args.k, args.genre, args.min_year, args.max_year)
        elif args.command == "ask":
            result = recommend_from_query(engine, args.query, user_id=args.user, default_k=args.k, model=args.model)
            if args.json:
                print(json.dumps(asdict(result), indent=2, allow_nan=False))
                return
            prefs = asdict(result.preferences)
            print("Interpreted preferences:")
            for key, value in prefs.items():
                if key not in ("query", "notes") and value is not None and value != ():
                    print(f"  {key}: {value}")
            for note in result.preferences.notes:
                print("  Note:", note)
            print()
            rows = result.recommendations
        elif args.command == "search":
            rows = engine.search(args.query, args.k)
        else:
            rows = engine.similar(args.movie_id, args.k, args.genre)
    except (FileNotFoundError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps([asdict(row) for row in rows], indent=2, allow_nan=False))
    elif not rows:
        print("No films match these preferences.")
    else:
        for rank, row in enumerate(rows, 1):
            print(f"{rank:2}. [{row.movie_id:4}] {row.title} | {', '.join(row.genres)} | "
                  f"{row.score_type}={row.score:.3f} | {row.source}")


if __name__ == "__main__":
    main()
