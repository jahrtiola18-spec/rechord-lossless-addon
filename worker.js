const IA = "https://archive.org";

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "access-control-allow-origin": "*" }
  });
}

function encodeId(identifier, filename) {
  const bytes = new TextEncoder().encode(JSON.stringify({ identifier, filename }));
  let binary = "";
  for (const b of bytes) binary += String.fromCharCode(b);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function decodeId(value) {
  const base = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = base + "=".repeat((4 - base.length % 4) % 4);
  const binary = atob(padded);
  const bytes = Uint8Array.from(binary, c => c.charCodeAt(0));
  return JSON.parse(new TextDecoder().decode(bytes));
}

function allowedLicense(value = "") {
  const s = String(value).toLowerCase();
  return s.includes("creativecommons.org/licenses/") ||
    s.includes("creativecommons.org/publicdomain/") ||
    s.includes("creativecommons.org/publicdomain/mark/");
}

async function metadata(identifier) {
  const r = await fetch(`${IA}/metadata/${encodeURIComponent(identifier)}`);
  if (!r.ok) throw new Error("Archive metadata unavailable");
  return r.json();
}

async function search(q) {
  const params = new URLSearchParams();
  params.set("q", `mediatype:audio AND licenseurl:*creativecommons.org*`);
  params.append("fl[]", "identifier");
  params.append("fl[]", "title");
  params.append("fl[]", "creator");
  params.append("fl[]", "licenseurl");
  params.set("rows", "15");
  params.set("page", "1");
  params.set("output", "json");

  const r = await fetch(`${IA}/advancedsearch.php?${params}`);
  if (!r.ok) throw new Error("Archive search unavailable");
  const data = await r.json();
  const docs = data.response?.docs || [];
  const rows = await Promise.all(docs.slice(0, 12).map(async item => {
    try {
      const meta = await metadata(item.identifier);
      const license = meta.metadata?.licenseurl || item.licenseurl || "";
      if (!allowedLicense(license)) return [];
      const files = (meta.files || []).filter(f =>
        String(f.name || "").toLowerCase().endsWith(".flac") &&
        !String(f.name).includes("__")
      );
      return files.slice(0, 4).map(file => ({
        id: encodeId(item.identifier, file.name),
        title: String(file.name).split("/").pop().replace(/\.flac$/i, "").replace(/[_-]+/g, " "),
        artist: String(item.creator || "Internet Archive contributor"),
        album: String(item.title || ""),
        format: "flac",
        audioQuality: "LOSSLESS",
        artworkURL: `${IA}/services/img/${encodeURIComponent(item.identifier)}`,
        duration: Number(file.length) > 0 ? Number(file.length) : undefined
      }));
    } catch { return []; }
  }));
  return rows.flat().slice(0, 20);
}

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (request.method !== "GET") return json({ error: "GET only" }, 405);

    if (url.pathname === "/manifest.json") {
      return json({
        id: "org.open-audio.archive-flac",
        name: "Open Audio · Licensed FLAC",
        version: "1.0.0",
        resources: ["search", "stream"],
        allowDownloads: true,
        settings: [{ key: "quality", default: "LOSSLESS", options: [{ value: "LOSSLESS", label: "FLAC Lossless" }] }]
      });
    }

    if (url.pathname === "/search") {
      const q = (url.searchParams.get("q") || "").trim();
      if (!q) return json({ tracks: [] });
      try {
        const tracks = await search(q);
        const needle = q.toLowerCase();
        return json({ tracks: tracks.filter(t =>
          `${t.title} ${t.artist} ${t.album}`.toLowerCase().includes(needle) ||
          needle.split(/\s+/).some(word => `${t.title} ${t.artist} ${t.album}`.toLowerCase().includes(word))
        ).slice(0, 15) });
      } catch (e) {
        return json({ tracks: [], error: String(e.message || e) }, 502);
      }
    }

    if (url.pathname.startsWith("/stream/")) {
      try {
        const id = decodeURIComponent(url.pathname.slice("/stream/".length));
        const { identifier, filename } = decodeId(id);
        if (!identifier || !filename || !filename.toLowerCase().endsWith(".flac")) {
          return json({ error: "Invalid track id" }, 400);
        }
        const meta = await metadata(identifier);
        const license = meta.metadata?.licenseurl || "";
        if (!allowedLicense(license)) return json({ error: "This item has no verified Creative Commons/public-domain license" }, 403);
        const file = (meta.files || []).find(f => f.name === filename);
        if (!file) return json({ error: "FLAC file not found" }, 404);
        const target = `${IA}/download/${encodeURIComponent(identifier)}/${filename.split("/").map(encodeURIComponent).join("/")}`;
        return json({
          url: target,
          format: "flac",
          quality: "Creative Commons / public-domain FLAC",
          codec: "flac",
          container: "flac",
          manifest: "none",
          encrypted: false,
          audioQuality: "LOSSLESS"
        });
      } catch {
        return json({ error: "Could not resolve this licensed FLAC" }, 404);
      }
    }

    return json({ error: "Not found" }, 404);
  }
};
