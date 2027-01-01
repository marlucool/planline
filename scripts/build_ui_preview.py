"""Build a backend-free, dashboard-first static copy of the Planline UI."""
from __future__ import annotations

import argparse
import json
import posixpath
import re
import shutil
import sys
from html import escape
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from planline.documentation import discover_documents, render_documentation_index, render_document_page

WEB = ROOT / "web"
SITE_BASE_URL = "https://marlucool.github.io/planline"

SEO_TITLES = {
    "index.html": "Planline Studio — Projects",
    "about.html": "Planline — Scanned Floor Plan Digitisation to CAD",
    "drawing.html": "Planline Studio — Drawing Workspace",
    "ocr.html": "Planline Studio — OCR Studio",
    "settings.html": "Planline Studio — Settings",
    "documentation/index.html": "Planline Documentation",
}

SEO_DESCRIPTIONS = {
    "index.html": (
        "Planline is a local-first Windows floor-plan digitiser. Review scanned "
        "architectural drawings, verify dimensions with OCR assistance and create "
        "editable, human-reviewed CAD drafts."
    ),
    "about.html": (
        "Explore Planline, a local-first floor-plan digitisation tool for scanned "
        "architectural drawings. Review wall detection, dimension OCR and editable "
        "DXF drafts before using the Windows application."
    ),
    "drawing.html": (
        "Inspect scanned floor plans and PDFs, review wall and dimension detections, "
        "verify OCR suggestions, calibrate dimensions and edit draft 2D geometry in Planline."
    ),
    "ocr.html": (
        "Curate verified handwritten architectural dimension crops, manage OCR datasets "
        "and evaluate local PaddleOCR recognition models with Planline OCR Studio."
    ),
    "settings.html": (
        "Review local Planline application status, appearance preferences and stable "
        "Windows application updates."
    ),
    "documentation/index.html": (
        "Read Planline installation instructions, drawing workflow guides, OCR dataset "
        "documentation, architecture notes and development references."
    ),
}

# The public site and every PR preview enter through index.html (the dashboard).
# The full drawing editor remains available as a separate workspace page.
PAGE_SOURCES = {
    "index.html": "dashboard.html",
    "about.html": "about.html",
    "drawing.html": "index.html",
    "ocr.html": "ocr.html",
    "settings.html": "settings.html",
}
ROUTES = {
    "/dashboard": "index.html",
    "/about": "about.html",
    "/drawing": "drawing.html",
    "/ocr": "ocr.html",
    "/settings": "settings.html",
    "/architecture": "documentation/ARCHITECTURE.md.html",
    "/documentation": "documentation/index.html",
}
SHARED_ASSETS = ("preview.js",)


def _site_url(relative_path: str) -> str:
    """Return the canonical production URL for a generated site path."""
    if relative_path == "index.html":
        return f"{SITE_BASE_URL}/"
    return f"{SITE_BASE_URL}/{quote(relative_path, safe='/._-')}"


def _application_version() -> str:
    """Read the packaged app version so SoftwareApplication metadata cannot go stale."""
    project_path = ROOT / "packaging" / "windows" / "Planline.Setup.csproj"
    try:
        project = project_path.read_text(encoding="utf-8")
    except OSError:
        return "0.0.0"
    match = re.search(r"<Version>\s*([^<]+?)\s*</Version>", project)
    return match.group(1).strip() if match else "0.0.0"


def _is_public_search_page(relative_path: str) -> bool:
    """Index useful public product content, not app controls, archives, or maintainer notes."""
    if relative_path in {"index.html", "about.html", "documentation/index.html"}:
        return True
    parts = relative_path.split("/")
    return (
        relative_path.startswith("documentation/")
        and relative_path.endswith(".md.html")
        and "archive" not in parts
        and relative_path not in {
            "documentation/PLANLINE_ARCHITECTURE.md.html",
            "documentation/SEO.md.html",
        }
    )


def add_search_metadata(html: str, relative_path: str, *, noindex: bool = False) -> str:
    """Add canonical, social and crawler metadata to generated static pages only."""
    title_match = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    source_title = re.sub(r"\s+", " ", title_match.group(1)).strip() if title_match else "Planline"
    title_value = SEO_TITLES.get(relative_path, source_title)
    title = escape(title_value)
    if title_match:
        html = html[:title_match.start()] + f"<title>{title}</title>" + html[title_match.end():]
    description = SEO_DESCRIPTIONS.get(relative_path)
    if description is None:
        description_match = re.search(
            r'<meta\s+name="description"\s+content="([^"]*)"',
            html,
            re.IGNORECASE,
        )
        description = description_match.group(1) if description_match else f"Planline documentation: {title_value}."
    description = escape(re.sub(r"\s+", " ", description).strip(), quote=True)
    canonical = escape(_site_url(relative_path), quote=True)
    robots = (
        '<meta name="robots" content="noindex, nofollow">'
        if noindex or not _is_public_search_page(relative_path)
        else '<meta name="robots" content="index, follow">'
    )
    metadata = "\n".join([
        f'<meta name="description" content="{description}">',
        f'<link rel="canonical" href="{canonical}">',
        robots,
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="Planline">',
        '<meta property="og:locale" content="en_AU">',
        f'<meta property="og:title" content="{title}">',
        f'<meta property="og:description" content="{description}">',
        f'<meta property="og:url" content="{canonical}">',
        f'<meta property="og:image" content="{SITE_BASE_URL}/docs/input.jpg">',
        '<meta property="og:image:type" content="image/jpeg">',
        '<meta property="og:image:alt" content="Example scanned floor plan shown in the Planline overview">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{title}">',
        f'<meta name="twitter:description" content="{description}">',
        f'<meta name="twitter:image" content="{SITE_BASE_URL}/docs/input.jpg">',
    ])
    # Source templates remain canonical-neutral for the local desktop app.
    html = re.sub(r'<meta\s+name="description"[^>]*>\s*', "", html, flags=re.IGNORECASE)
    html = re.sub(r'<link\s+rel="canonical"[^>]*>\s*', "", html, flags=re.IGNORECASE)
    html = re.sub(r'<meta\s+name="robots"[^>]*>\s*', "", html, flags=re.IGNORECASE)
    html = re.sub(r'<meta\s+property="og:[^"]+"[^>]*>\s*', "", html, flags=re.IGNORECASE)
    html = re.sub(r'<meta\s+name="twitter:[^"]+"[^>]*>\s*', "", html, flags=re.IGNORECASE)
    html = re.sub(
        r'<script\s+type="application/ld\+json">.*?</script>\s*',
        "",
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not noindex and relative_path in {"index.html", "about.html"}:
        structured_data = {
            "@context": "https://schema.org",
            "@type": "SoftwareApplication",
            "name": "Planline",
            "applicationCategory": "DesignApplication",
            "operatingSystem": "Windows 10, Windows 11",
            "softwareVersion": _application_version(),
            "description": description,
            "url": canonical,
            "downloadUrl": "https://github.com/marlucool/planline/releases/latest",
            "sameAs": ["https://github.com/marlucool/planline"],
        }
        # Avoid a literal '<' in JSON-LD so metadata cannot terminate its script element.
        structured = json.dumps(structured_data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        metadata += '\n<script type="application/ld+json">' + structured + "</script>"
    if "</head>" not in html:
        raise RuntimeError(f"Generated page {relative_path} has no closing head tag.")
    return html.replace("</head>", metadata + "\n</head>", 1)


def _write_robots_and_sitemap(output_dir: Path) -> None:
    """Write a sitemap for public content; page-level robots metadata remains authoritative."""
    pages = []
    for page in sorted(output_dir.rglob("*.html")):
        relative = page.relative_to(output_dir).as_posix()
        if _is_public_search_page(relative):
            pages.append(relative)

    urls = []
    for relative in pages:
        urls.append(f"  <url><loc>{escape(_site_url(relative))}</loc></url>")
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )
    (output_dir / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    # A GitHub Pages project-site robots.txt lives at /planline/robots.txt and
    # cannot replace the account host's /robots.txt. Page-level noindex tags
    # and sitemap exclusion are therefore the controls for PR/archive content.
    (output_dir / "robots.txt").write_text(
        "User-agent: *\n"
        "Allow: /planline/\n"
        f"Sitemap: {SITE_BASE_URL}/sitemap.xml\n",
        encoding="utf-8",
    )


def _normalise_brand(html: str) -> str:
    """Make the wordmark and Dashboard nav item return to the site homepage."""
    html = re.sub(
        r'(<a\s+class="brand"[^>]*\bhref=")[^"]*(")',
        r'\1/dashboard\2',
        html,
        count=1,
    )
    return re.sub(
        r'(<a\s+class="repo-link(?: active)?"[^>]*\bhref=")[^"]*(">Dashboard</a>)',
        r'\1/dashboard\2',
        html,
        count=1,
    )


def rewrite_routes(html: str) -> str:
    """Rewrite application routes and root-relative assets for a static site."""
    html = _normalise_brand(html)
    # A bare root link means Drawing in page content; the wordmark was already
    # normalised to /dashboard above.
    html = html.replace('href="/"', 'href="/drawing"')
    for route, target in sorted(ROUTES.items(), key=lambda item: len(item[0]), reverse=True):
        # Preserve in-page anchors when mapping live-app routes to static filenames.
        html = re.sub(
            rf'href="{re.escape(route)}(?P<fragment>#[^"]*)?"',
            lambda match: f'href="{target}{match.group("fragment") or ""}"',
            html,
        )
    html = re.sub(
        r'(href|src)="/([^"]+)"',
        lambda match: f'{match.group(1)}="{match.group(2)}"',
        html,
    )
    return html


def prepare_page(source: Path, destination: Path) -> set[str]:
    """Rewrite one page and return its local stylesheet/script dependencies."""
    html = rewrite_routes(source.read_text(encoding="utf-8"))
    if source.name == "dashboard.html" and (WEB / "about.html").is_file():
        # This link is public-site navigation only; local desktop templates stay unchanged.
        # Older PR previews may not yet contain the optional About source page.
        html = html.replace(
            '<a href="https://github.com/marlucool/planline" target="_blank" rel="noreferrer">Source repository ↗</a>',
            '<a href="about.html">About Planline</a> · '
            '<a href="https://github.com/marlucool/planline" target="_blank" rel="noreferrer">Source repository ↗</a>',
            1,
        )
    script = re.search(r'<script\s+src="([^"]+\.js)"\s+defer></script>', html)
    if not script:
        raise RuntimeError(f"Could not find the deferred application script in {source.name}.")

    preview_tag = '<script src="preview.js?v=20261201-docs-navbar-v2" defer></script>\n  '
    if 'src="preview.js"' not in html:
        html = html[:script.start()] + preview_tag + html[script.start():]
    destination.write_text(html, encoding="utf-8")

    dependencies: set[str] = set()
    for raw_path in re.findall(r'(?:href|src)="([^"]+)"', html):
        if raw_path.startswith(("http://", "https://", "data:", "#")):
            continue
        path = raw_path.split("?", 1)[0].split("#", 1)[0]
        # Documentation images are copied from ROOT/docs after app assets are collected.
        if path.startswith("docs/"):
            continue
        if path.endswith((".css", ".js", ".svg", ".png", ".webp", ".woff", ".woff2")):
            dependencies.add(path.lstrip("/"))
    dependencies.update(SHARED_ASSETS)
    return dependencies


def build_preview(output_dir: Path, *, noindex: bool = False) -> Path:
    """Build all workspaces into a root-dashboard site, including nested PR previews."""
    output_dir = Path(output_dir)
    if output_dir.exists():
        if output_dir.is_file():
            raise RuntimeError(f"Preview output path exists as a file: {output_dir}")
        # Only replace a previous successful preview, an interrupted build
        # created by this builder, or an empty directory. Never delete an
        # unrelated non-empty directory passed by mistake.
        if (
            not (output_dir / ".nojekyll").is_file()
            and not (output_dir / ".planline-preview-in-progress").is_file()
            and any(output_dir.iterdir())
        ):
            raise RuntimeError(
                f"Refusing to replace non-empty directory without a preview marker: {output_dir}"
            )
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)
    (output_dir / ".planline-preview-in-progress").write_text("", encoding="utf-8")

    copied_assets: set[str] = set()
    page_count = 0
    for output_name, source_name in PAGE_SOURCES.items():
        source = WEB / source_name
        if not source.is_file():
            if output_name in {"index.html", "drawing.html"}:
                raise RuntimeError(f"Required workspace page is missing: web/{source_name}")
            continue
        copied_assets.update(prepare_page(source, output_dir / output_name))
        page_count += 1

    expected_pages = {"index.html", "drawing.html"}
    missing_pages = [name for name in expected_pages if not (output_dir / name).is_file()]
    if missing_pages:
        raise RuntimeError(f"Preview is missing required page(s): {', '.join(sorted(missing_pages))}")

    for asset in sorted(copied_assets):
        source = WEB / asset
        target = output_dir / asset
        if source.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        elif asset in SHARED_ASSETS:
            raise RuntimeError(f"Required static preview asset is missing: web/{asset}")
        else:
            raise RuntimeError(f"Page references a missing UI asset: web/{asset}")

    docs_root = ROOT / "docs"
    if not docs_root.is_dir():
        raise RuntimeError("Required documentation directory is missing: docs/")

    documents = discover_documents(docs_root)
    if not documents:
        raise RuntimeError("No supported files were found under docs/")

    # Keep original files (images, PDFs, source files and Markdown) available as
    # assets and downloads. Rendered pages are generated separately.
    shutil.copytree(docs_root, output_dir / "docs", dirs_exist_ok=True)
    # Do not publish the compatibility source used only by older Pages tooling.
    (output_dir / "docs" / "PLANLINE_ARCHITECTURE.md").unlink(missing_ok=True)

    documentation_index_path = "documentation/index.html"
    documentation_index = output_dir / documentation_index_path
    documentation_index.parent.mkdir(parents=True, exist_ok=True)

    def relative_to_site_root(current_output_path: str, target: str) -> str:
        relative = posixpath.relpath(target, posixpath.dirname(current_output_path) or ".")
        return relative

    def render_doc_page(document: dict, current_output_path: str) -> str:
        source_path = docs_root / document["path"]
        prefix = relative_to_site_root(current_output_path, ".")
        if prefix == ".":
            prefix = ""
        else:
            prefix = prefix.rstrip("/") + "/"
        return render_document_page(
            document,
            source_path.read_bytes() if document["kind"] in {"markdown", "source"} else b"",
            documents,
            static_site=True,
            current_output_path=current_output_path,
            asset_prefix=prefix,
            home_href=relative_to_site_root(current_output_path, "index.html"),
            drawing_href=relative_to_site_root(current_output_path, "drawing.html"),
            ocr_href=relative_to_site_root(current_output_path, "ocr.html"),
            settings_href=relative_to_site_root(current_output_path, "settings.html"),
            documentation_href=relative_to_site_root(current_output_path, documentation_index_path),
            architecture_href=relative_to_site_root(current_output_path, "documentation/ARCHITECTURE.md.html"),
        )

    documentation_index.write_text(
        render_documentation_index(
            documents,
            static_site=True,
            current_output_path=documentation_index_path,
            asset_prefix="../",
            home_href="../index.html",
            drawing_href="../drawing.html",
            ocr_href="../ocr.html",
            settings_href="../settings.html",
            documentation_href="index.html",
            architecture_href="ARCHITECTURE.md.html",
        ),
        encoding="utf-8",
    )

    for document in documents:
        page_path = f"documentation/{document['path']}.html"
        destination = output_dir / page_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(render_doc_page(document, page_path), encoding="utf-8")

    # Keep the historical static URL as a redirect, not a second architecture viewer.
    (output_dir / "architecture.html").write_text(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="0; url=documentation/ARCHITECTURE.md.html">'
        '<link rel="canonical" href="documentation/ARCHITECTURE.md.html">'
        '<title>Architecture moved — Planline</title></head><body>'
        '<p>Architecture is now part of Documentation. '
        '<a href="documentation/ARCHITECTURE.md.html">Open the architecture overview</a>.</p>'
        '<script>window.location.replace("documentation/ARCHITECTURE.md.html");</script>'
        '</body></html>',
        encoding="utf-8",
    )

    # Preserve the former one-file Architecture article URL without adding it
    # back to the Documentation catalogue.
    legacy_architecture_article = output_dir / "documentation" / "PLANLINE_ARCHITECTURE.md.html"
    legacy_architecture_article.write_text(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="0; url=ARCHITECTURE.md.html">'
        '<link rel="stylesheet" href="../planline-ui.css?v=20261202-docs-shell-v1">'
        '<link rel="icon" type="image/svg+xml" href="../icon.svg">'
        '<link rel="canonical" href="ARCHITECTURE.md.html">'
        '<title>Architecture moved — Planline</title></head><body>'
        '<header class="topbar"><a class="brand" href="../index.html">Planline</a>'
        '<div class="top-meta"><span class="local-dot" aria-hidden="true"></span>'
        '<span>Residential floorplan studio</span></div>'
        '<nav class="top-links" id="primaryNavigation" aria-label="Primary navigation"><a class="repo-link" href="index.html">Documentation</a></nav></header>'
        '<p>Architecture is now part of Documentation. '
        '<a href="ARCHITECTURE.md.html">Open the architecture overview</a>.</p>'
        '<script>window.location.replace("ARCHITECTURE.md.html");</script>'
        '</body></html>',
        encoding="utf-8",
    )

    # Preserve the older directory-style bookmark as well as architecture.html.
    legacy_architecture_dir = output_dir / "architecture.md"
    legacy_architecture_dir.mkdir(parents=True, exist_ok=True)
    (legacy_architecture_dir / "index.html").write_text(
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="0; url=../documentation/ARCHITECTURE.md.html">'
        '<link rel="canonical" href="../documentation/ARCHITECTURE.md.html">'
        '<title>Architecture moved — Planline</title></head><body>'
        '<p>Architecture is now part of Documentation. '
        '<a href="../documentation/ARCHITECTURE.md.html">Open the architecture overview</a>.</p>'
        '<script>window.location.replace("../documentation/ARCHITECTURE.md.html");</script>'
        '</body></html>',
        encoding="utf-8",
    )

    # Add search metadata to every generated HTML page after the complete
    # static tree exists. Local desktop templates are never edited.
    for page in output_dir.rglob("*.html"):
        relative_path = page.relative_to(output_dir).as_posix()
        # Original HTML samples beneath docs/ are source attachments, not site pages.
        if relative_path.startswith("docs/"):
            continue
        page.write_text(
            add_search_metadata(page.read_text(encoding="utf-8"), relative_path, noindex=noindex),
            encoding="utf-8",
        )

    if not noindex:
        _write_robots_and_sitemap(output_dir)

    (output_dir / ".nojekyll").write_text("", encoding="utf-8")
    (output_dir / ".planline-preview-in-progress").unlink(missing_ok=True)
    print(f"Included {page_count} workspace page(s); index.html is the dashboard.")
    return output_dir


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "_site")
    parser.add_argument(
        "--noindex",
        action="store_true",
        help="Mark every generated page noindex and omit the sitemap for PR previews.",
    )
    args = parser.parse_args()
    result = build_preview(args.output, noindex=args.noindex)
    print(f"Built static Planline UI preview in {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
