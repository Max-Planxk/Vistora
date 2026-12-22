"""Optional, isolated poster lookup. Recommendation scores are never affected."""
import csv
import json
import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import URLError

MANIFEST = Path(__file__).resolve().parent / "web" / "artwork" / "manifest.csv"
with MANIFEST.open(encoding="utf-8", newline="") as f:
    LOCAL_ART = {int(r["movie_id"]): {**r, "movie_id": int(r["movie_id"])} for r in csv.DictReader(f)}


def clean_title(title):
    title = re.sub(r"\s*\(\d{4}\)\s*$", "", title).strip()
    match = re.match(r"^(.*), (The|A|An)$", title, re.IGNORECASE)
    return f"{match[2]} {match[1]}" if match else title


def normalized(title):
    text = unicodedata.normalize("NFKD", title).casefold()
    return "".join(c for c in text if c.isalnum())


def tmdb_enabled():
    return bool(os.environ.get("TMDB_READ_TOKEN", "").strip())


@lru_cache(maxsize=2048)
def remote_poster(movie_id, title, year):
    """Find a matching title/year; never guess a poster for an ambiguous film.

    Only public catalogue names and years are sent, not user prompts or IDs.
    The access token remains on the server.
    """
    token = os.environ.get("TMDB_READ_TOKEN", "").strip()
    if not token or year is None:
        return None
    name = clean_title(title)
    params = urlencode({"query": name, "year": year, "include_adult": "false", "language": "en-US"})
    req = Request("https://api.themoviedb.org/3/search/movie?" + params,
                  headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
    try:
        with urlopen(req, timeout=5) as response:
            data = json.load(response)
    except (URLError, OSError, ValueError):
        return None
    for row in data.get("results", []):
        if str(row.get("release_date", ""))[:4] != str(year):
            continue
        if normalized(name) not in {normalized(row.get("title", "")), normalized(row.get("original_title", ""))}:
            continue
        path = row.get("poster_path")
        tid = row.get("id")
        if isinstance(path, str) and re.fullmatch(r"/[A-Za-z0-9_-]+\.jpg", path) and isinstance(tid, int):
            return {"movie_id": movie_id, "title": title, "url": "https://image.tmdb.org/t/p/w500" + path,
                    "source": f"https://www.themoviedb.org/movie/{tid}", "credit": "TMDB poster"}
    return None


def artwork_for(movie_id, title, year):
    return LOCAL_ART.get(movie_id) or remote_poster(movie_id, title, year)
