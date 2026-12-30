"""Generate static Stremio addon files for free static hosting.

Usage: python build_site.py [output_dir]   (default: ./site)
"""
import json
import os
import re
import sys
import urllib.parse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE_DIR, "site")
OUT = os.path.abspath(OUT)

with open(os.path.join(BASE_DIR, "films.json"), encoding="utf-8") as f:
    FILMS = json.load(f)

# --- radio metadata (pipeline/radios.json + pipeline/radio_logos) -----------
RADIO_PATH = os.path.join(BASE_DIR, "radios.json")
RADIO = None
if os.path.exists(RADIO_PATH):
    with open(RADIO_PATH, encoding="utf-8") as f:
        RADIO = json.load(f)

# --- safety filters -------------------------------------------------------
# 1) Wikipedia-verified A/S certifications
flags_path = os.path.join(BASE_DIR, "cert_flags.json")
cert_flags = {}
if os.path.exists(flags_path):
    cert_flags = json.load(open(flags_path, encoding="utf-8"))

# 2) TMDB Indian certifications (standalone A/S are adults-only; UA/U-A/U/A are not)
tmdb_path = os.path.join(BASE_DIR, "tmdb_certs.json")
tmdb_certs = {}
if os.path.exists(tmdb_path):
    tmdb_certs = json.load(open(tmdb_path, encoding="utf-8"))
ADULT_CERT_RE = re.compile(r"(?<![A-Za-z/-])A(?![A-Za-z])|(?<![A-Za-z/-])S(?![A-Za-z])")

def adult_cert(cert):
    return bool(cert and ADULT_CERT_RE.search(cert))

# 3) manual name blocklist (user-maintained)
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
    if f["id"] in cert_flags or adult_cert(tmdb_certs.get(f["id"])):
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

def release_sort_key(f):
    return f.get("release_date") or f"{f['year']}-12-31"

SORTED = sorted(FILMS, key=lambda f: f["name"].lower())
SORTED = sorted(SORTED, key=release_sort_key, reverse=True)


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

CATALOGS = [{
    "type": "movie",
    "id": "tamil",
    "name": "Tamil Movies",
    "extra": [{"name": "skip", "isRequired": False}],
}]
TYPES = ["movie"]
if RADIO:
    TYPES.append("music")
    for cat in RADIO.get("categories", []):
        CATALOGS.append({
            "type": "music",
            "id": cat.get("file") or cat["id"],
            "name": cat["name"],
        })
    desc = ("Tamil movies 1950-present + %d Tamil radio stations. "
            "Family-safe filtered." % len(RADIO.get("stations", [])))
else:
    desc = "Tamil movies 1950-present. Family-safe filtered."

w("manifest.json", {
    "id": "in.tamil.cinema",
    "version": "1.4.0",
    "name": "Tamil Cinema",
    "description": desc,
    "resources": ["catalog", "meta", "stream"],
    "types": TYPES,
    "catalogs": CATALOGS,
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

# radio: catalogs/meta/stream/logo/m3u (only radio outputs are replaced)
if RADIO:
    from build_radio import build_radio
    stats = build_radio(OUT, BASE_DIR)
    print(f"Generated radio: {stats['stations']} stations, {stats['directories']} catalogs, "
          f"{stats['logos']} logos, {stats['meta_files']} meta + {stats['stream_files']} stream files, M3U")
    print("radio categories:", ", ".join(f"{k}={v}" for k, v in stats["categories"].items()))

print(f"Generated site/ with {n} film meta files + catalog ({len(FILMS)} films)")
