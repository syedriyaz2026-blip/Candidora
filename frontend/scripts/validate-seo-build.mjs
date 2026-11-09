import { existsSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { publicRoutes } from "./public-routes.mjs";

const dist = resolve(process.cwd(), "dist");
const origin = (process.env.VITE_SITE_URL || "https://candidora.example").replace(/\/$/, "");
const strictOrigin = process.env.REQUIRE_SEO_ORIGIN === "true";

if (strictOrigin && (!process.env.VITE_SITE_URL || origin.includes("candidora.example"))) {
  throw new Error("REQUIRE_SEO_ORIGIN=true requires a real VITE_SITE_URL; refusing to ship example canonical URLs.");
}

for (const route of publicRoutes) {
  const output = route.path === "/" ? join(dist, "index.html") : join(dist, route.path.slice(1), "index.html");
  if (!existsSync(output)) throw new Error(`Missing prerendered route: ${route.path}`);
  const html = readFileSync(output, "utf8");
  if (!html.includes(`<title>${route.title}</title>`)) throw new Error(`Missing route title: ${route.path}`);
  if (!html.includes(`content="${origin}${route.path}"`)) throw new Error(`Missing canonical/social URL: ${route.path}`);
  if (!html.includes('name="robots" content="index,follow"')) throw new Error(`Missing index directive: ${route.path}`);
}

const robots = readFileSync(join(dist, "robots.txt"), "utf8");
const sitemap = readFileSync(join(dist, "sitemap.xml"), "utf8");
if (!robots.includes(`Sitemap: ${origin}/sitemap.xml`)) throw new Error("robots.txt has the wrong sitemap origin");
if (!sitemap.includes(`${origin}/jobs`)) throw new Error("sitemap.xml is missing the public jobs route");
if (sitemap.includes(`${origin}/dashboard`) || sitemap.includes(`${origin}/admin`)) throw new Error("sitemap.xml contains a private route");

console.log(`Validated ${publicRoutes.length} prerendered public SEO routes, robots.txt, and sitemap.xml.`);
