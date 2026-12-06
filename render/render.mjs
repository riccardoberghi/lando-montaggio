// Render di una scaletta con Remotion.
// uso: node render.mjs --lavoro /percorso/lavoro --scaletta scaletta.json --out video.mp4
import {bundle} from "@remotion/bundler";
import {renderMedia, selectComposition} from "@remotion/renderer";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import {fileURLToPath} from "node:url";

const QUI = path.dirname(fileURLToPath(import.meta.url));
const arg = (n, d) => {
  const i = process.argv.indexOf(`--${n}`);
  return i > -1 ? process.argv[i + 1] : d;
};
const lavoro = path.resolve(arg("lavoro"));
const scaletta = JSON.parse(fs.readFileSync(path.resolve(arg("scaletta", path.join(lavoro, "scaletta.json"))), "utf8"));
const out = path.resolve(arg("out", path.join(lavoro, "video.mp4")));
const analisi = JSON.parse(fs.readFileSync(path.join(lavoro, "analisi.json"), "utf8"));

// piccolo server locale (con Range) per dare a Remotion clip e musica senza copiarle nel bundle
const TIPI = {".mp4": "video/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4"};
const server = http.createServer((req, res) => {
  const p = path.join(lavoro, decodeURIComponent(new URL(req.url, "http://x").pathname));
  if (!p.startsWith(lavoro) || !fs.existsSync(p)) {
    res.writeHead(404).end();
    return;
  }
  const size = fs.statSync(p).size;
  const tipo = TIPI[path.extname(p)] ?? "application/octet-stream";
  const range = req.headers.range?.match(/bytes=(\d*)-(\d*)/);
  if (range) {
    const a = range[1] ? +range[1] : 0;
    const b = range[2] ? +range[2] : size - 1;
    res.writeHead(206, {"Content-Range": `bytes ${a}-${b}/${size}`, "Accept-Ranges": "bytes", "Content-Length": b - a + 1, "Content-Type": tipo});
    fs.createReadStream(p, {start: a, end: b}).pipe(res);
  } else {
    res.writeHead(200, {"Content-Length": size, "Content-Type": tipo, "Accept-Ranges": "bytes"});
    fs.createReadStream(p).pipe(res);
  }
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const base = `http://127.0.0.1:${server.address().port}`;

const clip = {};
for (const c of analisi.clip) {
  // tratti in alta qualità (solo quelli usati); il proxy resta come riserva
  const hd = (Array.isArray(c.hd) ? c.hd : c.hd ? [c.hd] : []).filter((h) => fs.existsSync(h.file));
  clip[c.id] = {
    id: c.id,
    url: `${base}/${path.relative(lavoro, c.pronta)}`,
    offset: 0,
    tratti: hd.map((h) => ({url: `${base}/${path.relative(lavoro, h.file)}`, da: h.da, a: h.a})),
    larghezza: c.larghezza,
    altezza: c.altezza,
    parlato: c.parlato,
  };
}
const musicaUrl = scaletta.musica?.file ? `${base}/${scaletta.musica.file}` : null;
const inputProps = {scaletta, clip, musicaUrl};

const t0 = Date.now();
const serveUrl = await bundle({entryPoint: path.join(QUI, "src/index.tsx"), publicDir: path.join(QUI, "public")});
const browserExecutable = process.env.CHROME_PATH || (fs.existsSync("/usr/bin/google-chrome") ? "/usr/bin/google-chrome" : null);
const comuni = {offthreadVideoCacheSizeInBytes: Number(process.env.LANDO_CACHE_MB || 1024) * 1024 * 1024, serveUrl, inputProps, browserExecutable, chromeMode: browserExecutable ? "chrome-for-testing" : "headless-shell"};
const composition = await selectComposition({...comuni, id: "Lando"});
let ultimo = -1;
process.on("unhandledRejection", (e) => {
  console.log(`ERRORE: ${String(e?.message ?? e).split("\n").slice(0, 4).join(" | ")}`);
  process.exit(1);
});
try {
await renderMedia({
  ...comuni,
  composition,
  codec: "h264",
  crf: 18,
  x264Preset: "veryfast",
  audioBitrate: "192k",
  colorSpace: "bt709",
  concurrency: Math.max(1, Math.min(os.cpus().length, Number(process.env.LANDO_CONCORRENZA || 3))),
  outputLocation: out,
  timeoutInMilliseconds: 180000,
  // nei container os.freemem() vede la memoria dell'host: senza tetti la cache dei fotogrammi
  // cresce fino a esaurire la RAM del servizio e Chrome si blocca
  offthreadVideoCacheSizeInBytes: Number(process.env.LANDO_CACHE_MB || 1024) * 1024 * 1024,
  mediaCacheSizeInBytes: 512 * 1024 * 1024,
  offthreadVideoThreads: 2,
  onBrowserLog: (l) => {
    if (l.type === "error") console.log(`browser: ${l.text.slice(0, 300)}`);
  },
  onProgress: ({progress}) => {
    const p = Math.floor(progress * 10);
    if (p !== ultimo) {
      ultimo = p;
      process.stdout.write(`render ${p * 10}%\n`);
    }
  },
});
} catch (e) {
  console.log(`ERRORE: ${String(e?.message ?? e).split("\n").slice(0, 4).join(" | ")}`);
  server.close();
  process.exit(1);
}
server.close();
console.log(`fatto: ${out} (${((Date.now() - t0) / 1000).toFixed(0)} s)`);
