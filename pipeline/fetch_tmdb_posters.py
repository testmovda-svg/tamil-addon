"""Fetch poster_path from TMDB for films with a known tmdb id (tmdb_id_map.json).
Prefers TMDB posters; keeps existing poster as fallback. Resumable."""
import json
import os
import time
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
API = "https://api.themoviedb.org/3"
SLEEP = 0.12
IMG = "https://image.tmdb.org/t/p/w400"


def load_key():
    env = os.environ.get("TMDB_API_KEY")
    if env:
        return env.strip()
    for p in (os.path.join(BASE_DIR, "tmdb_key.txt"),
              os.path.join(os.path.dirname(BASE_DIR), "tmdb_key.txt")):
        if os.path.exists(p):
            return open(p, encoding="utf-8").read().strip()
    raise SystemExit("no TMDB key")


KEY = load_key()
DONE = os.path.join(BASE_DIR, "tmdb_poster_done.json")
POSTERS = os.path.join(BASE_DIR, "tmdb_posters.json")


def get(path, tries=4):
    url = f"{API}{path}?api_key={KEY}"
    for a in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "NuvioTamilAddon/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:
            time.sleep(10 * (a + 1))
    return None


def main():
    films = json.load(open(os.path.join(BASE_DIR, "films.json"), encoding="utf-8"))
    id_map = json.load(open(os.path.join(BASE_DIR, "tmdb_id_map.json"), encoding="utf-8"))
    posters = json.load(open(POSTERS)) if os.path.exists(POSTERS) else {}
    done = set(json.load(open(DONE))) if os.path.exists(DONE) else set()

    by_imdb = {f["imdb"]: f for f in films if f.get("imdb")}
    todo = [imdb for imdb, tid in id_map.items()
            if imdb in by_imdb and imdb not in done]
    print(f"{len(todo)} tmdb ids to fetch posters for")

    for i, imdb in enumerate(todo):
        tid = id_map[imdb]
        d = get(f"/movie/{tid}")
        if d and d.get("poster_path"):
            posters[imdb] = IMG + d["poster_path"]
        done.add(imdb)
        if (i + 1) % 200 == 0:
            print(f"  ...{len(done)}/{len(todo)}")
            json.dump(sorted(done), open(DONE, "w"))
            json.dump(posters, open(POSTERS, "w"))
        time.sleep(SLEEP)

    json.dump(sorted(done), open(DONE, "w"))
    json.dump(posters, open(POSTERS, "w"))

    # apply: prefer tmdb poster
    n = 0
    for imdb, url in posters.items():
        f = by_imdb.get(imdb)
        if f and f.get("poster") != url:
            f["poster"] = url
            n += 1
    json.dump(films, open(os.path.join(BASE_DIR, "films.json"), "w", encoding="utf-8"), ensure_ascii=False)
    total = sum(1 for f in films if f.get("poster"))
    print(f"Done. {n} posters updated, {total}/{len(films)} films have posters")


if __name__ == "__main__":
    main()
