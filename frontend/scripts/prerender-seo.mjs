import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { publicRoutes } from "./public-routes.mjs";

const root = resolve(process.cwd());
const dist = join(root, "dist");
const origin = (process.env.VITE_SITE_URL || "https://candidora.example").replace(/\/$/, "");
const template = readFileSync(join(dist, "index.html"), "utf8");

function replaceMeta(html, selector, tag) {
  const pattern = new RegExp(`<meta[^>]+${selector}[^>]*>`, "i");
  return pattern.test(html) ? html.replace(pattern, tag) : html.replace("</head>", `    ${tag}\n  </head>`);
}

function prerender(route) {
  const canonical = `${origin}${route.path === "/" ? "/" : route.path}`;
  let html = template.replace(/<title>.*?<\/title>/i, `<title>${route.title}</title>`);
  html = replaceMeta(html, 'name="description"', `<meta name="description" content="${route.description}" />`);
  html = replaceMeta(html, 'property="og:title"', `<meta property="og:title" content="${route.title}" />`);
  html = replaceMeta(html, 'property="og:description"', `<meta property="og:description" content="${route.description}" />`);
  html = replaceMeta(html, 'property="og:url"', `<meta property="og:url" content="${canonical}" />`);
  html = replaceMeta(html, 'name="twitter:title"', `<meta name="twitter:title" content="${route.title}" />`);
  html = replaceMeta(html, 'name="twitter:description"', `<meta name="twitter:description" content="${route.description}" />`);
  html = replaceMeta(html, 'name="robots"', `<meta name="robots" content="index,follow" />`);
  const canonicalTag = `<link rel="canonical" href="${canonical}" />`;
  html = /<link rel="canonical"[^>]*>/i.test(html)
    ? html.replace(/<link rel="canonical"[^>]*>/i, canonicalTag)
    : html.replace("</head>", `    ${canonicalTag}\n  </head>`);
  html = html.replace('<div id="root"></div>', `<div id="root"></div><noscript><main><h1>${route.heading}</h1><p>${route.description}</p><a href="/login">Open a Candidora workspace</a></main></noscript>`);
  const output = route.path === "/" ? join(dist, "index.html") : join(dist, route.path.slice(1), "index.html");
  mkdirSync(dirname(output), { recursive: true });
  writeFileSync(output, html);
}

for (const route of publicRoutes) prerender(route);
