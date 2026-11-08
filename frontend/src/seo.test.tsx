import { render, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SEO } from "./seo";

describe("SEO metadata", () => {
  it("writes canonical, social, robots, and JSON-LD metadata", async () => {
    render(
      <SEO
        title="Candidate tools | Candidora"
        description="Organize a focused job search."
        canonicalPath="/for-candidates"
        structuredData={{ "@context": "https://schema.org", "@type": "WebPage", name: "Candidate tools" }}
      />,
    );

    await waitFor(() => expect(document.title).toBe("Candidate tools | Candidora"));
    expect(document.head.querySelector('meta[name="robots"]')).toHaveAttribute("content", "index,follow");
    expect(document.head.querySelector('meta[property="og:url"]')).toHaveAttribute("content", "http://localhost:3000/for-candidates");
    expect(document.head.querySelector('meta[name="twitter:card"]')).toHaveAttribute("content", "summary_large_image");
    expect(document.head.querySelector("script[data-candidora-jsonld]")).toHaveTextContent('"@type":"WebPage"');
    expect(document.head.querySelector('link[rel="canonical"]')).toHaveAttribute("href", "http://localhost:3000/for-candidates");
  });

  it("supports private noindex directives", async () => {
    render(<SEO title="Workspace | Candidora" description="Private workspace." robots="noindex,nofollow,noarchive" canonicalPath="/dashboard" />);
    await waitFor(() => expect(document.head.querySelector('meta[name="robots"]')).toHaveAttribute("content", "noindex,nofollow,noarchive"));
  });
});
