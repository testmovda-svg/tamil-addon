# -*- coding: utf-8 -*-
"""Generate static Tamil radio catalogs, meta, stream, logos and M3U playlist.

Reads pipeline/radios.json + pipeline/radio_logos/{slug}.jpg and writes:
  catalog/music/<category>.json     (one per category, first = all stations)
  meta/music/<slug>.json            + meta/movie/<slug>.json
  stream/music/<slug>.json          + stream/movie/<slug>.json
  logo/radio/<slug>.jpg
  tamil_radio.m3u

Standard library only. Safe to run repeatedly: only radio-generated files are
replaced; film metas in meta/movie (tt*/wd%3A*) are never touched.
"""
import json
import os
import re
import shutil
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
FILM_ID_RE = re.compile(r"^tt\d+\.json$")
RADIO_META_RE = re.compile(r"^[a-z0-9][a-z0-9-]*\.json$")

SHORT_CAT = {
    "tamil_radio_fm": "Live FM",
    "tamil_radio_film": "Film Hits",
    "tamil_radio_devotional": "Devotional",
    "tamil_radio_news": "News & Talk",
    "tamil_radio_air": "All India Radio",
    "tamil_radio_intl": "International",
}
CONTENT_ORDER = [
    "tamil_radio_air",
    "tamil_radio_devotional",
    "tamil_radio_news",
    "tamil_radio_intl",
    "tamil_radio_film",
    "tamil_radio_fm",
]


def _write_json(path, obj, compact=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        if compact:
            json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(obj, fh, ensure_ascii=False)


def _clean_previous(out_dir):
    """Remove only radio-generated outputs from a previous build."""
    cat_music = os.path.join(out_dir, "catalog", "music")
    if os.path.isdir(cat_music):
        for name in os.listdir(cat_music):
            if name.endswith(".json"):
                os.remove(os.path.join(cat_music, name))

    for rel in (
        ("meta", "music"),
        ("stream", "music"),
        ("stream", "movie"),
        ("logo", "radio"),
    ):
        p = os.path.join(out_dir, *rel)
        if os.path.isdir(p):
            shutil.rmtree(p)

    # radio meta files live alongside film metas in meta/movie; remove only
    # slug-shaped filenames (film ids are tt<digits>.json or wd%3A...json).
    movie_meta_dir = os.path.join(out_dir, "meta", "movie")
    if os.path.isdir(movie_meta_dir):
        for name in os.listdir(movie_meta_dir):
            if FILM_ID_RE.match(name):
                continue
            if RADIO_META_RE.match(name):
                os.remove(os.path.join(movie_meta_dir, name))

    m3u = os.path.join(out_dir, "tamil_radio.m3u")
    if os.path.exists(m3u):
        os.remove(m3u)


def load_radios(base_dir=None):
    base_dir = base_dir or BASE_DIR
    with open(os.path.join(base_dir, "radios.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    return data


def _validate(data, base_dir):
    stations = data.get("stations") or []
    if not stations:
        raise ValueError("radios.json has no stations")
    if data.get("count") is not None and data["count"] != len(stations):
        raise ValueError(
            "radios.json count mismatch: count=%r stations=%d"
            % (data["count"], len(stations))
        )
    cat_ids = [c["id"] for c in data["categories"]]
    if not cat_ids or cat_ids[0] != "tamil_radio":
        raise ValueError("first radio category must be 'tamil_radio'")
    if len(set(cat_ids)) != len(cat_ids):
        raise ValueError("duplicate radio category ids")
    seen_slugs, seen_names, seen_urls = set(), set(), set()
    for st in stations:
        slug = st["slug"]
        if not SLUG_RE.match(slug):
            raise ValueError("invalid slug: %r" % slug)
        if slug in seen_slugs:
            raise ValueError("duplicate slug: %s" % slug)
        seen_slugs.add(slug)
        name = (st.get("name") or "").strip()
        if not name or name.lower() in seen_names:
            raise ValueError("empty or duplicate station name: %r (%s)" % (name, slug))
        seen_names.add(name.lower())
        url = st.get("url") or ""
        if not url.startswith(("http://", "https://")):
            raise ValueError("bad stream url for %s: %r" % (slug, url))
        if url in seen_urls:
            raise ValueError("duplicate stream url for %s: %s" % (slug, url))
        seen_urls.add(url)
        for c in st.get("categories", []):
            if c not in cat_ids:
                raise ValueError("unknown category %r on %s" % (c, slug))
        logo_file = os.path.join(base_dir, "radio_logos", slug + ".jpg")
        if not os.path.isfile(logo_file):
            raise ValueError("missing logo file for %s: %s" % (slug, logo_file))
    return stations


def _station_genres(st):
    genres = ["Tamil", "Radio"]
    for cid in st.get("categories", []):
        if cid in ("tamil_radio", "tamil_radio_top"):
            continue
        label = SHORT_CAT.get(cid, cid)
        if label not in genres:
            genres.append(label)
    return genres


def _m3u_group(st, cat_names):
    for cid in CONTENT_ORDER:
        if cid in st.get("categories", []):
            return cat_names.get(cid, cid)
    return "Tamil Radio"


def _m3u_escape(text):
    return (text or "").replace('"', "'").replace("\r", " ").replace("\n", " ").strip()


def build_radio(out_dir, base_dir=None):
    base_dir = base_dir or BASE_DIR
    out_dir = os.path.abspath(out_dir)
    data = load_radios(base_dir)
    stations = _validate(data, base_dir)
    categories = data["categories"]
    cat_names = {c["id"]: c.get("name") or c["id"] for c in categories}
    base_url = (data.get("baseUrl") or "https://testmovda-svg.github.io/tamil-addon").rstrip("/")
    by_slug = {st["slug"]: st for st in stations}

    os.makedirs(out_dir, exist_ok=True)
    _clean_previous(out_dir)

    logo_out_dir = os.path.join(out_dir, "logo", "radio")
    os.makedirs(logo_out_dir, exist_ok=True)
    for st in stations:
        slug = st["slug"]
        src = os.path.join(base_dir, "radio_logos", slug + ".jpg")
        dst = os.path.join(logo_out_dir, slug + ".jpg")
        shutil.copyfile(src, dst)

    # ---------------- catalogs ----------------
    top_order = [s for s in data.get("top_order", []) if s in by_slug]
    top_rank = {slug: i for i, slug in enumerate(top_order)}

    def catalog_item(st):
        logo_url = base_url + "/" + st["logo"].lstrip("/")
        return {
            "id": st["slug"],
            "type": "movie",
            "name": st["name"],
            "posterShape": "square",
            "poster": logo_url,
            "logo": logo_url,
            "background": logo_url,
            "genres": _station_genres(st),
        }

    cat_counts = {}
    for cat in categories:
        cid = cat["id"]
        file_id = cat.get("file") or cid
        if cid == "tamil_radio":
            members = list(stations)
        elif cid == "tamil_radio_top":
            members = [s for s in stations if cid in s.get("categories", [])]
            members.sort(
                key=lambda s: (
                    0 if s["slug"] in top_rank else 1,
                    top_rank.get(s["slug"], 0),
                    s["name"].lower(),
                )
            )
        else:
            members = [s for s in stations if cid in s.get("categories", [])]
        cat_counts[cid] = len(members)
        _write_json(
            os.path.join(out_dir, "catalog", "music", file_id + ".json"),
            {"metas": [catalog_item(s) for s in members]},
            compact=True,
        )

    # ---------------- meta + stream (music & movie) ----------------
    for st in stations:
        slug = st["slug"]
        logo_url = base_url + "/" + st["logo"].lstrip("/")
        genres = _station_genres(st)
        cat_labels = [
            cat_names[cid]
            for cid in CONTENT_ORDER + ["tamil_radio_top"]
            if cid in st.get("categories", []) and cat_names.get(cid)
        ]
        desc = "Live Tamil radio station, streaming 24/7."
        if cat_labels:
            desc += " " + " / ".join(cat_labels) + "."
        desc += " Tap play to listen."
        meta_common = {
            "id": slug,
            "name": st["name"],
            "poster": logo_url,
            "logo": logo_url,
            "background": logo_url,
            "posterShape": "square",
            "genres": genres,
            "description": desc,
        }
        _write_json(
            os.path.join(out_dir, "meta", "music", slug + ".json"),
            {"meta": dict(meta_common, type="music")},
            compact=True,
        )
        _write_json(
            os.path.join(out_dir, "meta", "movie", slug + ".json"),
            {"meta": dict(meta_common, type="movie")},
            compact=True,
        )
        stream_obj = {
            "streams": [
                {
                    "name": "Tamil Radio",
                    "title": st["name"],
                    "url": st["url"],
                }
            ]
        }
        _write_json(
            os.path.join(out_dir, "stream", "music", slug + ".json"),
            stream_obj,
            compact=True,
        )
        _write_json(
            os.path.join(out_dir, "stream", "movie", slug + ".json"),
            stream_obj,
            compact=True,
        )

    # ---------------- M3U playlist ----------------
    ordered = sorted(
        stations,
        key=lambda s: (
            0 if s["slug"] in top_rank else 1,
            top_rank.get(s["slug"], 0),
            s["name"].lower(),
        ),
    )
    lines = ["#EXTM3U"]
    for st in ordered:
        logo_url = base_url + "/" + st["logo"].lstrip("/")
        group = _m3u_group(st, cat_names)
        lines.append(
            '#EXTINF:-1 tvg-id="%s" tvg-logo="%s" group-title="%s",%s'
            % (
                st["slug"],
                _m3u_escape(logo_url),
                _m3u_escape(group),
                _m3u_escape(st["name"]),
            )
        )
        lines.append(st["url"])
    with open(os.path.join(out_dir, "tamil_radio.m3u"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")

    return {
        "stations": len(stations),
        "directories": len(categories),
        "categories": cat_counts,
        "meta_files": len(stations) * 2,
        "stream_files": len(stations) * 2,
        "logos": len(stations),
        "m3u": len(stations),
    }


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE_DIR, "site")
    stats = build_radio(out)
    print(
        "Generated radio: %d stations, %d catalogs, %d logos, %d meta/stream JSON, M3U"
        % (stats["stations"], stats["directories"], stats["logos"], stats["meta_files"])
    )
