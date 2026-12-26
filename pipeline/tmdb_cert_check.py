"""Fetch Indian certification (U/UA/A/S) from TMDB for each film.

For every film with an IMDb id: /find -> tmdb id -> /movie/{id}/release_dates
-> IN certifications. Writes tmdb_certs.json {qid: "U"|"UA"|"A"|"S"|...}.
Resumable via tmdb_done.json. Key read from tmdb_key.txt or TMDB_API_KEY env.
"""
import json
import os
import time
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
API = "https://api.themoviedb.org/3"
UA = {"User-Agent": "NuvioTamilAddon/1.0"}
SLEEP = 0.12


def load_key():
    env = os.environ.get("TMDB_API_KEY")
    if env:
        return env.strip()
    p = os.path.join(BASE_DIR, "tmdb_key.txt")
    if os.path.exists(p):
        return open(p, encoding="utf-8").read().strip()
    p2 = os.path.join(os.path.dirname(BASE_DIR), "tmdb_key.txt")
    if os.path.exists(p2):
        return open(p2, encoding="utf-8").read().strip()
    raise SystemExit("No TMDB key: set TMDB_API_KEY or create tmdb_key.txt")


KEY = load_key()
DONE_FILE = os.path.join(BASE_DIR, "tmdb_done.json")
CERTS_FILE = os.path.join(BASE_DIR, "tmdb_certs.json")
MAP_FILE = os.path.join(BASE_DIR, "tmdb_id_map.json")


def get(path, params=None, tries=4):
    q = {"api_key": KEY}
    if params:
        q.update(params)
    url = f"{API}{path}?{urllib.parse.urlencode(q)}"
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:
            last = e
            time.sleep(10 * (attempt + 1))
    raise last


def main():
    with open(os.path.join(BASE_DIR, "films.json"), encoding="utf-8") as f:
        films = json.load(f)

    targets = [f for f in films if f.get("imdb")]
    print(f"{len(targets)} films with IMDb ids")

    id_map = json.load(open(MAP_FILE)) if os.path.exists(MAP_FILE) else {}
    certs = json.load(open(CERTS_FILE)) if os.path.exists(CERTS_FILE) else {}
    done = set(json.load(open(DONE_FILE))) if os.path.exists(DONE_FILE) else set()
    todo = [f for f in targets if f["imdb"] not in done]
    print(f"resuming: {len(done)} done, {len(todo)} to check, {len(certs)} certs known")

    n = 0
    for f in todo:
        imdb = f["imdb"]
        try:
            if imdb not in id_map:
                res = get("/find/" + imdb, {"external_source": "imdb_id"})
                movies = res.get("movie_results", [])
                if movies:
                    id_map[imdb] = movies[0]["id"]
                time.sleep(SLEEP)
            tmdb_id = id_map.get(imdb)
            if tmdb_id:
                rd = get(f"/movie/{tmdb_id}/release_dates")
                in_certs = set()
                for country in rd.get("results", []):
                    if country.get("iso_3166_1") == "IN":
                        for d in country.get("release_dates", []):
                            c = (d.get("certification") or "").strip()
                            if c:
                                in_certs.add(c)
                # prefer theatrical cert; store sorted unique joined
                if in_certs:
                    certs[f["id"]] = "+".join(sorted(in_certs))
            done.add(imdb)
        except Exception as e:
            print(f"  {imdb} failed: {e}")
            time.sleep(5)
        n += 1
        if n % 200 == 0:
            print(f"  ...{len(done)}/{len(targets)}, {len(certs)} certs")
            for path, obj in ((DONE_FILE, sorted(done)), (CERTS_FILE, certs), (MAP_FILE, id_map)):
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(obj, fh)
        time.sleep(SLEEP)

    for path, obj in ((DONE_FILE, sorted(done)), (CERTS_FILE, certs), (MAP_FILE, id_map)):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(obj, fh)
    print(f"Done. {len(certs)} certifications fetched")
    from collections import Counter
    print(Counter(certs.values()).most_common(15))


if __name__ == "__main__":
    main()
