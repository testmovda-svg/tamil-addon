"""Fetch Tamil films (1950-today) from Wikidata SPARQL -> films.json"""
import json
import os
import re
import time
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SPARQL_URL = "https://query.wikidata.org/sparql"
UA = {"User-Agent": "NuvioTamilAddon/1.0 (personal media addon)"}

QUERY = """
SELECT ?film ?filmLabel ?inception ?image ?imdb ?description ?article WHERE {
  ?film wdt:P31/wdt:P279* wd:Q11424 .
  ?film wdt:P364 wd:Q5885 .
  ?film wdt:P577 ?inception .
  FILTER(YEAR(?inception) >= 1950 && YEAR(?inception) <= YEAR(NOW()))
  OPTIONAL { ?film wdt:P18 ?image }
  OPTIONAL { ?film wdt:P345 ?imdb }
  OPTIONAL {
    ?film schema:description ?description .
    FILTER(LANG(?description) = "en")
  }
  OPTIONAL {
    ?article schema:about ?film ;
             schema:isPartOf <https://en.wikipedia.org/> .
  }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}
ORDER BY DESC(?inception)
"""

# English keywords that suggest adult content (applied to name+description)
BLOCKED = re.compile(
    r"\b(porn|porno|erotic|erotica|adult film|xxx|softcore|hardcore|"
    r"blue film|sex film|nude|nudity)\b",
    re.IGNORECASE,
)


def sparql(query: str) -> list[dict]:
    params = urllib.parse.urlencode({"query": query, "format": "json"})
    url = f"{SPARQL_URL}?{params}"
    last = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.load(r)
            break
        except Exception as e:
            last = e
            wait = 20 * (attempt + 1)
            print(f"  SPARQL attempt {attempt + 1} failed: {e} (retry in {wait}s)")
            time.sleep(wait)
    else:
        raise last
    out = []
    for b in data["results"]["bindings"]:
        out.append({k: v["value"] for k, v in b.items()})
    return out


def main() -> None:
    print("Querying Wikidata for Tamil films 1950-2026 ...")
    rows = sparql(QUERY)
    print(f"Got {len(rows)} raw rows")

    films, seen = [], set()
    for row in rows:
        qid = row["film"].rsplit("/", 1)[-1]
        if qid in seen:
            continue
        seen.add(qid)

        name = row.get("filmLabel", "").strip()
        inception = row.get("inception", "")
        m = re.search(r"(\d{4})", inception)
        year = int(m.group(1)) if m else None
        if not name or not year:
            continue

        release_date = None
        dm = re.search(r"(\d{4})-(\d{2})-(\d{2})", inception)
        if dm:
            ry, rm, rd = map(int, dm.groups())
            if 1 <= rm <= 12 and 1 <= rd <= 31:
                release_date = f"{ry:04d}-{rm:02d}-{rd:02d}"

        desc = row.get("description", "")
        text = f"{name} {desc}"
        if BLOCKED.search(text):
            continue

        poster = None
        img = row.get("image")
        if img:
            fname = img.rsplit("/", 1)[-1]
            poster = (
                "https://commons.wikimedia.org/wiki/Special:FilePath/"
                + urllib.parse.quote(fname)
                + "?width=400"
            )

        imdb = None
        if "imdb" in row:
            imdb = row["imdb"].rstrip("/").rsplit("/", 1)[-1]

        article = None
        if "article" in row:
            article = row["article"].rsplit("/", 1)[-1]

        films.append({
            "id": qid,
            "imdb": imdb,
            "name": name,
            "year": year,
            "release_date": release_date,
            "poster": poster,
            "description": desc[:600],
            "article": article,
            "wikidata": row["film"],
        })

    # dedupe by normalized name+year (remakes/alternate titles collapse)
    films.sort(key=lambda f: (f["year"], f["name"].lower()), reverse=True)

    # keep last-known TMDB posters even if the TMDB step is skipped/fails
    posters_path = os.path.join(BASE_DIR, "tmdb_posters.json")
    if os.path.exists(posters_path):
        tmdb_posters = json.load(open(posters_path, encoding="utf-8"))
        for f in films:
            if f.get("imdb") in tmdb_posters:
                f["poster"] = tmdb_posters[f["imdb"]]

    out_path = os.path.join(BASE_DIR, "films.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(films, f, ensure_ascii=False, indent=1)
    print(f"Saved {len(films)} films to {out_path}")
    years = [f["year"] for f in films]
    if years:
        print(f"Range: {min(years)} - {max(years)}")


if __name__ == "__main__":
    main()
