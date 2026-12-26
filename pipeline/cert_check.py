"""Check English Wikipedia articles for Indian certification mentions.
Flags films certified A or S (adults-only) -> cert_flags.json {qid: cert}.

Cert mentions often appear deep in the article (not just the lead), so we
fetch the full plaintext extract. Resumable via cert_done.json.
"""
import json
import os
import re
import time
import urllib.parse
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
API = "https://en.wikipedia.org/w/api.php"
UA = {"User-Agent": "NuvioTamilAddon/1.0 (personal media addon; contact: local)"}
BATCH = 40
SLEEP = 1.0

DONE_FILE = os.path.join(BASE_DIR, "cert_done.json")
FLAGS_FILE = os.path.join(BASE_DIR, "cert_flags.json")

# Matches A/S certificate mentions. The cert letters must be UPPERCASE so
# phrases like "certified a year later" or "received a certificate" don't
# false-positive. Lookbehinds prevent matching inside "U/A", "U-A", "UA".
BLOCK_RE = re.compile(
    r"(?:"
    r"(?i:certified)\s+(?:for\s+)?['\"]?(?P<c1>[AS])\b"
    r"|(?i:certificate)[sd]?\s+(?:of\s+|for\s+)?['\"]?(?P<c2>[AS])\b"
    r"|(?<![A-Za-z/\-])(?P<c3>[AS])['\"]?[- ](?i:certified)\b"
    r"|(?<![A-Za-z/\-])(?P<c4>[AS])['\"]?\s+(?i:certificate)\b"
    r"|(?i:certification)\s+(?:of|is)\s+['\"]?(?P<c5>[AS])\b"
    r"|(?i:certified)\s+(?:only\s+for|for)\s+adults"
    r"|(?i:restricted)\s+to\s+adults"
    r"|(?i:adults)\s+only\s+film"
    r")"
)


def fetch_extracts(titles):
    params = {
        "action": "query",
        "prop": "extracts",
        "explaintext": "1",
        "redirects": "1",
        "titles": "|".join(titles),
        "format": "json",
        "formatversion": "2",
    }
    # POST avoids URL-length limits with long film titles
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(API, data=data, headers=UA)
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)


def get_json_with_retry(titles, tries=4):
    for attempt in range(tries):
        try:
            return fetch_extracts(titles)
        except Exception as e:
            wait = 15 * (attempt + 1)
            print(f"    retry {attempt + 1} after error: {e} (sleep {wait}s)")
            time.sleep(wait)
    return None


def main():
    with open(os.path.join(BASE_DIR, "films.json"), encoding="utf-8") as f:
        films = json.load(f)

    by_article = {}
    for f in films:
        if f.get("article"):
            by_article.setdefault(f["article"], []).append(f["id"])

    titles = sorted(by_article)
    print(f"{len(films)} films, {len(titles)} have enwiki articles")

    done = set()
    flags = {}
    if os.path.exists(DONE_FILE):
        done = set(json.load(open(DONE_FILE)))
    if os.path.exists(FLAGS_FILE):
        flags = json.load(open(FLAGS_FILE))
    todo = [t for t in titles if t not in done]
    print(f"resuming: {len(done)} done, {len(todo)} to check, {len(flags)} already flagged")

    checked = 0
    missing = []  # titles whose extract came back empty - retried below
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        data = get_json_with_retry(batch)
        if data is None:
            print(f"  batch at {i} failed permanently, skipping")
            continue

        norm = {n["from"]: n["to"] for n in data.get("query", {}).get("normalized", [])}
        redirects = {r["from"]: r["to"] for r in data.get("query", {}).get("redirects", [])}
        extracts = {}
        for p in data.get("query", {}).get("pages", []):
            extracts[p["title"]] = p.get("extract", "")

        for t in batch:
            cand = t
            for _ in range(4):
                if cand in extracts and extracts[cand]:
                    break
                cand = norm.get(cand) or redirects.get(cand) or cand
            text = extracts.get(cand, "")
            if not text:
                missing.append(t)
                continue
            m = BLOCK_RE.search(text)
            if m:
                cert = next(
                    (g for g in m.groups() if g), "A"
                )
                for qid in by_article[t]:
                    flags[qid] = cert
        done.update(batch)
        checked += len(batch)

        if checked % 500 < BATCH:
            print(f"  ...{len(done)}/{len(titles)} checked, {len(flags)} flagged")
            with open(DONE_FILE, "w") as f:
                json.dump(sorted(done), f)
            with open(FLAGS_FILE, "w", encoding="utf-8") as f:
                json.dump(flags, f, ensure_ascii=False, indent=1)
        time.sleep(SLEEP)

    # second pass: retry titles that returned empty extracts, one at a time
    if missing:
        print(f"second pass: {len(missing)} titles had empty extracts")
        still_missing = []
        for j, t in enumerate(missing):
            data = get_json_with_retry([t])
            if data is None:
                still_missing.append(t)
                continue
            norm = {n["from"]: n["to"] for n in data.get("query", {}).get("normalized", [])}
            redirects = {r["from"]: r["to"] for r in data.get("query", {}).get("redirects", [])}
            extracts = {p["title"]: p.get("extract", "")
                        for p in data.get("query", {}).get("pages", [])}
            cand = t
            for _ in range(4):
                if cand in extracts and extracts[cand]:
                    break
                cand = norm.get(cand) or redirects.get(cand) or cand
            text = extracts.get(cand, "")
            if not text:
                still_missing.append(t)
                continue
            m = BLOCK_RE.search(text)
            if m:
                cert = next((g for g in m.groups() if g), "A")
                for qid in by_article[t]:
                    flags[qid] = cert
            if j % 100 == 0:
                print(f"    retry {j}/{len(missing)}")
            time.sleep(SLEEP)
        if still_missing:
            print(f"  {len(still_missing)} titles still have no extract "
                  f"(likely disambiguation/redirect pages)")

    with open(DONE_FILE, "w") as f:
        json.dump(sorted(done), f)
    with open(FLAGS_FILE, "w", encoding="utf-8") as f:
        json.dump(flags, f, ensure_ascii=False, indent=1)
    print(f"Done. {len(flags)} films flagged A/S")
    name_by_id = {f["id"]: f["name"] for f in films}
    for qid, c in sorted(flags.items(), key=lambda kv: name_by_id.get(kv[0], "")):
        print(f"  [{c}] {name_by_id.get(qid, qid)}")


if __name__ == "__main__":
    main()
