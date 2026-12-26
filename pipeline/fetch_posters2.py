"""Get poster image for each film's enwiki article via prop=images.
First non-icon File: on the page is almost always the poster.
Writes poster URLs into films.json. Resumable via posters_v2_done.json.
"""
import json
import os
import time
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
API = "https://en.wikipedia.org/w/api.php"
UA = {"User-Agent": "NuvioTamilAddon/1.0 (personal media addon)"}
BATCH = 50
SLEEP = 0.8

DONE = os.path.join(BASE_DIR, "posters_v2_done.json")
URLS = os.path.join(BASE_DIR, "poster_urls.json")

BAD_IMG = ("padlock", "commons-", "ambox", "crystal_clear", "symbol",
           "question_book", "text-x-", "ambox", "wiki", "icon", "edit", "nuvola")


def api(params, tries=4):
    params = dict(params, format="json", formatversion="2")
    url = API + "?" + urllib.parse.urlencode(params)
    for a in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:
            print(f"    retry {a+1}: {e}")
            time.sleep(15 * (a + 1))
    return None


def main():
    films = json.load(open(os.path.join(BASE_DIR, "films.json"), encoding="utf-8"))
    by_article = {}
    for f in films:
        if f.get("article"):
            by_article.setdefault(f["article"], f)

    url_map = json.load(open(URLS)) if os.path.exists(URLS) else {}
    done = set(json.load(open(DONE))) if os.path.exists(DONE) else set()
    todo = [t for t in sorted(by_article) if t not in done]
    print(f"{len(todo)} articles to scan ({len(url_map)} urls known)")

    pending_files = set()
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        data = api({
            "action": "query", "prop": "images", "imlimit": "4",
            "redirects": "1", "titles": "|".join(batch),
        })
        if not data:
            continue
        norm = {n["from"]: n["to"] for n in data.get("query", {}).get("normalized", [])}
        redirects = {r["from"]: r["to"] for r in data.get("query", {}).get("redirects", [])}
        pages = {p["title"]: p for p in data.get("query", {}).get("pages", [])}

        for t in batch:
            cand = t
            for _ in range(4):
                if cand in pages:
                    break
                cand = norm.get(cand) or redirects.get(cand) or cand
            imgs = pages.get(cand, {}).get("images", [])
            pick = None
            for im in imgs:
                title = im["title"]
                low = title.lower()
                if title.startswith("File:") and not any(b in low for b in BAD_IMG):
                    pick = title
                    break
            if pick:
                pending_files.add(pick)
                by_article[t]["_poster_file"] = pick
        done.update(batch)
        if (i // BATCH) % 10 == 0:
            print(f"  ...{len(done)}/{len(by_article)}, files queued {len(pending_files)}")
            json.dump(sorted(done), open(DONE, "w"))
        time.sleep(SLEEP)

    # resolve file titles -> thumbnail urls in batches
    files = sorted(pending_files - set(url_map))
    print(f"{len(files)} file titles need URL resolution")
    for i in range(0, len(files), BATCH):
        batch = files[i:i + BATCH]
        data = api({
            "action": "query", "prop": "imageinfo",
            "iiprop": "url", "iiurlwidth": "400",
            "titles": "|".join(batch),
        })
        if not data:
            continue
        for p in data.get("query", {}).get("pages", []):
            ii = p.get("imageinfo", [])
            if ii and ii[0].get("thumburl"):
                url_map[p["title"]] = ii[0]["thumburl"]
        if (i // BATCH) % 10 == 0:
            print(f"  urls {i}/{len(files)}")
            json.dump(url_map, open(URLS, "w"))
        time.sleep(SLEEP)
    json.dump(url_map, open(URLS, "w"))

    # apply posters to films
    n = 0
    for f in films:
        pf = f.get("_poster_file")
        if pf and pf in url_map:
            f["poster"] = url_map[pf]
            f.pop("_poster_file", None)
            n += 1
    json.dump(films, open(os.path.join(BASE_DIR, "films.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(sorted(done), open(DONE, "w"))
    total = sum(1 for f in films if f.get("poster"))
    print(f"Done. {n} posters set, {total}/{len(films)} films have posters")


if __name__ == "__main__":
    main()
