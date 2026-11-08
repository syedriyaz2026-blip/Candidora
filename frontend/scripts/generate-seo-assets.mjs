import { writeFileSync } from "node:fs";
import { resolve } from "node:path";

const origin = (process.env.VITE_SITE_URL || "https://candidora.example").replace(/\/$/, "");
const publicPaths = [
  "/",
  "/for-candidates",
  "/for-companies",
  "/for-agencies",
  "/hr-platform",
  "/payroll-compliance",
  "/features",
  "/pricing",
  "/about",
  "/contact",
  "/resources",
  "/jobs",
  "/faq",
  "/privacy",
  "/terms",
];
const publicDir = resolve(process.cwd(), "public");

const sitemap = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${publicPaths
  .map((path) => `  <url><loc>${origin}${path}</loc></url>`)
  .join("\n")}\n</urlset>\n`;
const robots = `User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /dashboard\nDisallow: /profile\nDisallow: /resumes\nDisallow: /applications\nDisallow: /messages\nDisallow: /billing\nDisallow: /admin\nDisallow: /agency\nDisallow: /company\nDisallow: /people\nDisallow: /settings\nDisallow: /candidate\nDisallow: /hr\nDisallow: /system-health\nSitemap: ${origin}/sitemap.xml\n`;

writeFileSync(resolve(publicDir, "sitemap.xml"), sitemap);
writeFileSync(resolve(publicDir, "robots.txt"), robots);
