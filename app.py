import json
import os
import re
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

from flask import Flask, jsonify, request

app = Flask(__name__)
APP_ID = "rechord-open-lossless"
APP_NAME = "Open-Licensed Lossless Audio"
VERSION = "1.0.0"
IA = "https://archive.org"
USER_AGENT = "ReChord-Open-Lossless-Addon/1.0 (metadata lookup; respect item licenses)"
CACHE = {}
CACHE_TTL = 300
MAX_RESULTS = 20
LOSSLESS_EXTS = (".flac", ".aiff", ".aif", ".wav", ".ape", ".wv")


def fetch_json(url):
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def cached(key, loader):
    now = time.time()
    entry = CACHE.get(key)
    if entry and now - entry[0] < CACHE_TTL:
        return entry[1]
    value = loader()
    CACHE[key] = (now, value)
    return value


def is_open_license(value):
    license_url = (value or "").lower()
    return (
        "creativecommons.org/licenses/" in license_url
        or "creativecommons.org/publicdomain/" in license_url
        or "creativecommons.org/publicdomain/zero/" in license_url
    )


def safe_filename(name):
    return name.lower().endswith(LOSSLESS_EXTS)


def item_details(identifier):
    return cached(
        "meta:" + identifier,
        lambda: fetch_json(f"{IA}/metadata/{identifier}")
    )


def lossless_file(identifier):
    metadata = item_details(identifier)
    license_url = metadata.get("metadata", {}).get("licenseurl", "")
    if not is_open_license(license_url):
        return None

    files = metadata.get("files", [])
    candidates = []
    for item in files:
        name = item.get("name", "")
        if not safe_filename(name):
            continue
        if item.get("private") == "true" or item.get("source") == "metadata":
            continue
        size = item.get("size")
        try:
            size = int(size)
        except (TypeError, ValueError):
            size = 0
        if size <= 0:
            continue
        candidates.append((name, size, item.get("format", "")))

    if not candidates:
        return None
    # Prefer FLAC, then AIFF/WAV, and avoid selecting tiny artwork/metadata files.
    candidates.sort(key=lambda x: (
        0 if x[0].lower().endswith(".flac") else 1,
        -x[1]
    ))
    name, size, fmt = candidates[0]
    return {
        "url": f"{IA}/download/{identifier}/{name}",
        "name": name,
        "size": size,
        "format": fmt or name.rsplit(".", 1)[-1].upper(),
        "license": license_url,
    }


@app.get("/")
def home():
    return jsonify({
        "name": APP_NAME,
        "status": "ok",
        "message": "ReChord addon. See /manifest.json for the protocol manifest."
    })


@app.get("/health")
def health():
    return jsonify({"status": "ok", "version": VERSION})


@app.get("/manifest.json")
def manifest():
    return jsonify({
        "id": APP_ID,
        "name": APP_NAME,
        "version": VERSION,
        "resources": ["search", "stream"],
        "allowDownloads": True,
        "checkValidLossless": False,
        "settings": [
            {
                "key": "quality",
                "default": "LOSSLESS",
                "options": [
                    {"value": "LOSSLESS", "label": "Lossless (FLAC / AIFF / WAV)"}
                ]
            }
        ]
    })


@app.get("/search")
def search():
    query = (request.args.get("q") or "").strip()
    if not query:
        return jsonify({"tracks": []})
    if len(query) > 180:
        query = query[:180]

    # Internet Archive's public metadata search; every candidate is re-checked
    # against its item metadata and license before it is returned.
    params = {
        "q": f'mediatype:audio AND "{query}"',
        "fl[]": ["identifier", "title", "creator", "licenseurl", "year"],
        "rows": "50",
        "page": "1",
        "output": "json",
        "sort[]": "downloads desc",
    }
    # urllib's doseq preserves repeated fl[] / sort[] query keys.
    url = f"{IA}/advancedsearch.php?{urlencode(params, doseq=True)}"

    try:
        result = cached("search:" + query.lower(), lambda: fetch_json(url))
        docs = result.get("response", {}).get("docs", [])
        tracks = []
        for doc in docs:
            identifier = doc.get("identifier")
            if not identifier:
                continue
            try:
                file_info = lossless_file(identifier)
            except Exception:
                continue
            if not file_info:
                continue

            title = doc.get("title") or identifier
            creator = doc.get("creator") or "Unknown artist"
            if isinstance(creator, list):
                creator = ", ".join(str(x) for x in creator[:3])
            tracks.append({
                "id": identifier,
                "title": str(title)[:240],
                "artist": str(creator)[:180],
                "album": "Internet Archive",
                "format": file_info["format"],
                "audioQuality": "LOSSLESS",
                "artworkURL": f"{IA}/services/img/{identifier}",
            })
            if len(tracks) >= MAX_RESULTS:
                break
        return jsonify({"tracks": tracks})
    except (HTTPError, URLError, TimeoutError, ValueError):
        return jsonify({"tracks": []}), 502


@app.get("/stream/<path:track_id>")
def stream(track_id):
    # Identifiers are looked up again and never accepted as arbitrary URLs.
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,160}", track_id):
        return jsonify({"error": "Invalid archive identifier"}), 400
    try:
        file_info = lossless_file(track_id)
    except Exception:
        file_info = None
    if not file_info:
        return jsonify({"error": "No openly licensed lossless file is available for this item"}), 404

    return jsonify({
        "url": file_info["url"],
        "format": file_info["format"],
        "quality": "Open-license lossless",
        "codec": file_info["format"].lower(),
        "container": file_info["format"].lower(),
        "manifest": "none",
        "encrypted": False,
        "audioQuality": "LOSSLESS",
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    app.run(host="0.0.0.0", port=port)
