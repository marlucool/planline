# Planline public-site SEO

The public GitHub Pages site is built from the repository's static UI preview. The source-of-truth pages are under `web/`; the builder adds canonical URLs, page descriptions, Open Graph/Twitter metadata and SoftwareApplication structured data only to the generated static output. Local application templates stay free of GitHub Pages canonical URLs.

## What is published

- `/` — public Planline workspace/dashboard entry.
- `/about.html` — product overview, Windows download and limitations.
- `/documentation/` — current installation, workflow and engineering guides.

The interactive workspace pages (`drawing.html`, `ocr.html`, `settings.html`) are UI demonstrations, not public product landing pages. They are marked `noindex`. Archived source prototypes and documentation support files are not included in the sitemap. Pull-request previews receive `noindex, nofollow` and are never added to the public sitemap.

The sitemap is generated at `/sitemap.xml`. It includes the homepage, about page, documentation index and current Markdown documentation pages.

## GitHub Pages robots.txt limitation

Planline is published as a GitHub Pages project site at `https://marlucool.github.io/planline/`, not as the account's host-root site. A `robots.txt` generated inside this repository is served at `/planline/robots.txt`; it cannot replace the host-level `https://marlucool.github.io/robots.txt` that compliant crawlers normally check.

For that reason, do not rely on the generated project-path `robots.txt` to hide PR previews or archived content. Planline uses page-level robots meta tags and excludes those pages from the sitemap. The public page content is what should be discoverable.

## Search engine setup

After the public Pages deployment has completed:

1. Open Google Search Console and add the exact URL-prefix property `https://marlucool.github.io/planline/`.
2. Verify ownership using one of the verification methods offered by Search Console. Do not commit a verification token unless you intend it to be public.
3. Submit `https://marlucool.github.io/planline/sitemap.xml`.
4. Use URL Inspection to test the homepage, about page and documentation index, then request indexing for those useful pages.
5. Repeat equivalent sitemap submission in Bing Webmaster Tools if you want Bing coverage.
6. Check crawl/indexing reports after Google has had time to fetch the site. Search indexing is not immediate or guaranteed.

Search appearance also depends on real user demand, relevant external links, helpful original content, accessibility, performance and a stable product. Metadata alone does not guarantee rankings.

## Release and content maintenance

- Keep the app version in structured data sourced from `packaging/windows/Planline.Setup.csproj`.
- Keep the about page accurate. Do not describe drafts as certified or claim unattended floor-plan reconstruction.
- Keep the Windows download link pointed at the latest stable GitHub Release.
- Add useful, original documentation when it answers a real workflow question; do not create thin keyword-only pages.
- When changing the static-site builder, run `tests/test_ui_preview.py`, `tests/e2e/test_every_static_page.py` and the Desktop UI preview workflow.
