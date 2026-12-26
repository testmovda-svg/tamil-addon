"""Generate static Stremio addon files for free static hosting.

Usage: python build_site.py [output_dir]   (default: ./site)
"""
import json
import os
import sys
import urllib.parse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE_DIR, "site")
OUT = os.path.abspath(OUT)

with open(os.path.join(BASE_DIR, "films.json"), encoding="utf-8") as f:
    FILMS = json.load(f)

# --- safety filters -------------------------------------------------------
# 1) Wikipedia-verified A/S certifications
flags_path = os.path.join(BASE_DIR, "cert_flags.json")
cert_flags = {}
if os.path.exists(flags_path):
    cert_flags = json.load(open(flags_path, encoding="utf-8"))

# 2) manual name blocklist (user-maintained)
block_path = os.path.join(BASE_DIR, "blocklist_names.txt")
block_names = []
if os.path.exists(block_path):
    block_names = [
        l.strip().lower()
        for l in open(block_path, encoding="utf-8")
        if l.strip() and not l.strip().startswith("#")
    ]

SAFE = []
blocked_cert = blocked_name = 0
for f in FILMS:
    if f["id"] in cert_flags:
        blocked_cert += 1
        continue
    if any(b in f["name"].lower() for b in block_names):
        blocked_name += 1
        continue
    SAFE.append(f)

FILMS = SAFE
print(f"safety filter: {blocked_cert} A/S-certified removed, "
      f"{blocked_name} manual-blocklist removed, {len(FILMS)} kept")
# --------------------------------------------------------------------------

SORTED = sorted(FILMS, key=lambda f: (f["year"], f["name"].lower()), reverse=True)


def meta_id(f):
    return f["imdb"] if f.get("imdb") else "wd:" + f["id"]


def to_meta(f):
    m = {
        "id": meta_id(f),
        "type": "movie",
        "name": f["name"],
        "year": f["year"],
    }
    if f.get("poster"):
        m["poster"] = f["poster"]
    if f.get("description"):
        m["description"] = f["description"]
    if f.get("imdb"):
        m["imdb_id"] = f["imdb"]
    return m


def w(rel, obj):
    path = os.path.join(OUT, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False)


os.makedirs(OUT, exist_ok=True)

w("manifest.json", {
    "id": "in.tamil.cinema",
    "version": "1.0.0",
    "name": "Tamil Cinema 1950-2026",
    "description": "Tamil movies 1950-present. Family-safe filtered.",
    "resources": ["catalog", "meta", "stream"],
    "types": ["movie"],
    "catalogs": [{
        "type": "movie",
        "id": "tamil",
        "name": "Tamil Movies",
        "extra": [{"name": "skip", "isRequired": False}],
    }],
    "behaviorHints": {"configurable": False, "configurationRequired": False},
})

# single full catalog (Nuvio may not paginate)
w("catalog/movie/tamil.json", {"metas": [to_meta(f) for f in SORTED]})

# per-film meta pages so /meta/movie/{id}.json resolves
n = 0
for f in FILMS:
    mid = meta_id(f)
    safe = urllib.parse.quote(mid, safe="")
    w(f"meta/movie/{safe}.json", {"meta": to_meta(f)})
    n += 1

# empty stream responses are implicit (host returns 404 -> addon ignored for streams)
print(f"Generated site/ with {n} meta files + catalog ({len(FILMS)} films)")
