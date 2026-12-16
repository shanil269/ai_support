// Serves a static build with the production security headers (plan section 11.4).
// Usage: node scripts/serve.mjs <dir> <port>
// Mirrors infra/web.yaml: unknown paths without an extension get index.html.
import { createServer } from "node:http";
import { readFile, stat } from "node:fs/promises";
import path from "node:path";

const [dir, port] = process.argv.slice(2);
const root = path.resolve(dir);
const API_ORIGIN = "https://api.example.test";
const CSP = [
  "default-src 'none'",
  "script-src 'self'",
  "style-src 'self'",
  "img-src 'self' data:",
  "font-src 'self'",
  `connect-src 'self' ${API_ORIGIN}`,
  "manifest-src 'self'",
  "base-uri 'none'",
  "form-action 'self'",
  "frame-ancestors 'none'",
  "object-src 'none'",
].join("; ");
const HEADERS = {
  "Content-Security-Policy": CSP,
  "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
  "X-Frame-Options": "DENY",
};
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
  ".json": "application/json", ".png": "image/png", ".svg": "image/svg+xml", ".txt": "text/plain", ".woff2": "font/woff2" };

async function resolve(urlPath) {
  const clean = path.normalize(decodeURIComponent(urlPath.split("?")[0]));
  let file = path.join(root, clean);
  if (!file.startsWith(root)) return null;
  try {
    if ((await stat(file)).isDirectory()) file = path.join(file, "index.html");
    await stat(file);
    return { file, status: 200 };
  } catch {
    if (!path.extname(clean)) return { file: path.join(root, "index.html"), status: 200 };
    return { file: path.join(root, "404.html"), status: 404 };
  }
}

createServer(async (req, res) => {
  const found = await resolve(req.url);
  let body = Buffer.from("not found"), status = 404, type = "text/plain";
  if (found) {
    try { body = await readFile(found.file); status = found.status; type = TYPES[path.extname(found.file)] ?? "application/octet-stream"; } catch {}
  }
  res.writeHead(status, { ...HEADERS, "Content-Type": type });
  res.end(body);
}).listen(Number(port), "127.0.0.1");
