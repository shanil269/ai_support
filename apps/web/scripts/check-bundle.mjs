// Scans a production build: no source maps, no inline scripts, no test mocks,
// and nothing that looks like a secret, an AWS identifier, or a local path.
// Usage: node scripts/check-bundle.mjs <dist-dir>
import { readdir, readFile } from "node:fs/promises";
import path from "node:path";

const dir = path.resolve(process.argv[2] ?? "dist");
const RULES = [
  [/sourceMappingURL/, "source map reference"],
  [/AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}/, "AWS access key ID"],
  [/arn:aws[a-z-]*:/, "AWS ARN"],
  [/amazonaws\.com/, "AWS endpoint"],
  [/-----BEGIN [A-Z ]*PRIVATE KEY-----/, "private key"],
  [/\/Users\/|\/home\/[a-z]/, "local file path"],
  [/MOCK-VALID|mock-token|Mock live answer/, "e2e mock in a production build"],
  [/VITE_[A-Z_]+/, "leftover environment variable name"],
];

async function* walk(current) {
  for (const entry of await readdir(current, { withFileTypes: true })) {
    const full = path.join(current, entry.name);
    if (entry.isDirectory()) yield* walk(full);
    else yield full;
  }
}

const problems = [];
let files = 0;
for await (const file of walk(dir)) {
  files += 1;
  const name = path.relative(dir, file);
  if (file.endsWith(".map")) problems.push(`${name}: source map file`);
  const text = await readFile(file, "utf8");
  for (const [pattern, label] of RULES) if (pattern.test(text)) problems.push(`${name}: ${label}`);
  if (file.endsWith(".html") && /<script(?![^>]*\bsrc=)[^>]*>/i.test(text)) problems.push(`${name}: inline script`);
  if (file.endsWith(".html") && /\sstyle=/i.test(text)) problems.push(`${name}: inline style`);
}

if (files === 0) problems.push("no files found; build first");
if (problems.length) {
  console.error(`Bundle check failed:\n- ${problems.join("\n- ")}`);
  process.exit(1);
}
console.log(`Bundle check passed: ${files} files in ${path.basename(dir)}`);
