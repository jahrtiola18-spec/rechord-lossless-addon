# ReChord Open-Licensed FLAC Add-on

A Cloudflare Worker add-on for ReChord. It searches Internet Archive for audio items and returns FLAC files only when the item metadata contains a Creative Commons or public-domain license URL.

**This is not a commercial music service.** It does not access Spotify, Apple Music, Qobuz, Tidal, DRM-protected streams, or subscription catalogs. License metadata is a filter, not a legal guarantee; check the item's rights statement before reuse.

## ReChord endpoints

- `GET /manifest.json`
- `GET /search?q=...`
- `GET /stream/{track_id}`

The stream endpoint returns the JSON object ReChord expects, including the direct FLAC URL and lossless metadata.

## Deploy with Cloudflare Workers

1. Sign in to Cloudflare: https://dash.cloudflare.com/
2. Open **Workers & Pages** → **Create** → **Create Worker**.
3. Name it `rechord-open-lossless`.
4. Choose **Edit code**.
5. Copy the complete contents of `worker.js` from this repository and paste it into the editor.
6. Choose **Deploy**.
7. Cloudflare will show a URL similar to `https://rechord-open-lossless.YOUR-SUBDOMAIN.workers.dev`.
8. Test these addresses in your browser:
   - `https://YOUR-WORKER-URL/health` (if available; optional)
   - `https://YOUR-WORKER-URL/manifest.json`
   - `https://YOUR-WORKER-URL/search?q=Beethoven`
9. In ReChord → Add source/Add-on, paste the base Worker URL (do not add `/manifest.json`) and tap Test/Save.

## Notes

- The Worker currently indexes FLAC files from Internet Archive.
- Internet Archive availability, metadata and file permissions vary by item.
- Search may return no results for a query if matching items do not meet the license and FLAC filters.
- Free Worker plans have usage limits. Cold searches can take time.
- Never assume a recording is free to reuse just because it is downloadable; verify the item's license and terms.
