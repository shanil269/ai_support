// Loads each route, refreshes it, follows links, and counts CSP violations.
// Usage: node check.mjs <baseUrl> <route> [<route> ...] [--click <route>=<selector>]
import { chromium } from "playwright";

const args = process.argv.slice(2);
const base = args.shift();
const routes = args.filter((a) => !a.startsWith("--"));
const browser = await chromium.launch();
const page = await browser.newPage();
const violations = [];
await page.addInitScript(() => {
  document.addEventListener("securitypolicyviolation", (e) => {
    console.log(`CSP-VIOLATION ${e.violatedDirective} ${e.blockedURI || "inline"} ${e.sourceFile || ""}:${e.lineNumber || ""}`);
  });
});
page.on("console", (m) => { if (m.text().startsWith("CSP-VIOLATION")) violations.push(`${page.url()} ${m.text()}`); });
const pageErrors = [];
page.on("pageerror", (e) => pageErrors.push(`${page.url()} ${e.message}`));

const results = [];
for (const route of routes) {
  const r1 = await page.goto(base + route, { waitUntil: "networkidle" });
  const r2 = await page.reload({ waitUntil: "networkidle" });
  results.push({ route, direct: r1.status(), refresh: r2.status(), title: await page.locator("h1").first().textContent().catch(() => null) });
}

// Interactivity: if the framework's scripts are blocked, the counter never changes.
await page.goto(base + routes[0], { waitUntil: "networkidle" });
let interactive = "no counter";
const counter = page.locator("#counter");
if (await counter.count()) {
  await counter.click();
  await counter.click();
  interactive = (await counter.textContent())?.includes("2") ? "works" : "BROKEN";
}
// Client-side navigation through links.
const links = await page.locator("a").evaluateAll((as) => as.map((a) => a.getAttribute("href")));
const navigation = [];
for (const href of links) {
  await page.goto(base + routes[0], { waitUntil: "networkidle" });
  await page.locator(`a[href="${href}"]`).first().click();
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(300); // client-side routers re-render after the click
  navigation.push({ href, landed: new URL(page.url()).pathname, title: await page.locator("h1").first().textContent() });
}
// Image loads.
await page.goto(base + routes[0], { waitUntil: "networkidle" });
const images = await page.locator("img").evaluateAll((imgs) => imgs.map((i) => ({ src: i.getAttribute("src"), loaded: i.complete && i.naturalWidth > 0 })));

await browser.close();
console.log(JSON.stringify({ results, interactive, navigation, images, violationCount: violations.length, violations: [...new Set(violations)].slice(0, 15), pageErrors: pageErrors.slice(0, 5) }, null, 2));
