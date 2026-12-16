#!/usr/bin/env python3
"""Generate crawlable Insights pages using only the Python standard library."""

import argparse
from datetime import date
import hashlib
from html import escape
import json
import math
from pathlib import Path
import re
from string import Template
from urllib.parse import quote, urlparse
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SITE_HOST = (ROOT / "CNAME").read_text(encoding="utf-8").strip()
if not re.fullmatch(r"[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*\.[A-Za-z]{2,}", SITE_HOST):
    raise ValueError("CNAME must contain the site's public hostname")
SITE_URL = f"https://{SITE_HOST}"
AUTHOR = "Financial Technology Advisory Services (FTAS)"
COMPANY_LINKEDIN = "https://www.linkedin.com/company/financial-technology-advisory-services"
DEFAULT_IMAGE = "/assets/fintech-advisory-visual.png"
DEFAULT_IMAGE_ALT = "FTAS financial technology advisory visual with payment networks and banking controls"
LIST_START = "<!-- insights:start -->"
LIST_END = "<!-- insights:end -->"
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"


def article_path(post):
    return f"/articles/{post['slug']}.html"


def version_shared_assets(source):
    """Refresh browser caches when shared CSS/JS change during a manual release."""
    for name in ("style.css", "script.js"):
        version = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()[:12]
        pattern = rf'((?:href|src)="/?{re.escape(name)})(?:\?v=[a-f0-9]+)?(")'
        source = re.sub(pattern, lambda match: f'{match[1]}?v={version}{match[2]}', source)
    return source


def update_page_metadata(source):
    """Keep public metadata aligned with the hostname configured for Pages."""
    match = re.search(r"<head>.*?</head>", source, re.DOTALL)
    if not match:
        return source
    head = match[0]
    canonical = re.search(r'<link\s+rel="canonical"\s+href="(https://[^/\"]+)', head)
    if canonical:
        head = head.replace(canonical[1], SITE_URL)
    return source[:match.start()] + head + source[match.end():]


def absolute_asset(path):
    """Only use approved, locally hosted images in generated sharing metadata."""
    if not isinstance(path, str) or not path.startswith("/assets/"):
        raise ValueError("Article images must be local /assets/ paths")
    asset = (ROOT / path.lstrip("/")).resolve()
    if not asset.is_relative_to(ROOT / "assets") or not asset.is_file():
        raise ValueError(f"Article image does not exist: {path}")
    return SITE_URL + path


def normalise_posts(raw_posts):
    if not isinstance(raw_posts, list) or not raw_posts:
        raise ValueError("posts.json must contain at least one article")
    posts = []
    slugs, identifiers = set(), set()
    for source in raw_posts:
        post = dict(source)
        slug = post.get("slug", "")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or slug in slugs:
            raise ValueError(f"Invalid or duplicate article slug: {slug}")
        slugs.add(slug)
        post.setdefault("id", slug)
        if not isinstance(post["id"], str) or not post["id"] or post["id"] in identifiers:
            raise ValueError(f"Invalid or duplicate article identifier: {post['id']}")
        identifiers.add(post["id"])
        for field in ("title", "category", "date", "excerpt"):
            if not isinstance(post.get(field), str) or not post[field].strip():
                raise ValueError(f"{slug}: {field} is required")
        if date.fromisoformat(post["date"]).isoformat() != post["date"]:
            raise ValueError(f"{slug}: date must use YYYY-MM-DD")
        if not isinstance(post.get("body"), list) or not post["body"]:
            raise ValueError(f"{slug}: body must contain article content")
        for block in post["body"]:
            if isinstance(block, str) and block.strip():
                continue
            if (not isinstance(block, dict) or block.get("type") not in ("paragraph", "heading")
                    or not isinstance(block.get("text"), str) or not block["text"].strip()):
                raise ValueError(f"{slug}: use paragraph strings or heading/paragraph text blocks")
        post.setdefault("author", AUTHOR)
        post.setdefault("type", "Insight")
        post.setdefault("image", DEFAULT_IMAGE)
        post.setdefault("imageAlt", DEFAULT_IMAGE_ALT)
        post.setdefault("seoTitle", f"{post['title']} | FTAS")
        post.setdefault("seoDescription", post["excerpt"])
        expected_canonical = SITE_URL + article_path(post)
        post.setdefault("canonicalUrl", expected_canonical)
        if post["canonicalUrl"] != expected_canonical:
            raise ValueError(f"{slug}: canonicalUrl must be {expected_canonical}")
        for field in ("author", "type", "imageAlt", "seoTitle", "seoDescription"):
            if not isinstance(post[field], str) or not post[field].strip():
                raise ValueError(f"{slug}: {field} must be non-empty text")
        post["imageUrl"] = absolute_asset(post["image"])
        text = " ".join(block if isinstance(block, str) else block["text"] for block in post["body"])
        post["wordCount"] = len(text.split())
        post["readingMinutes"] = max(1, math.ceil(post["wordCount"] / 200))
        published = date.fromisoformat(post["date"])
        post["displayDate"] = f"{published.day} {published:%B %Y}"
        posts.append(post)
    return sorted(posts, key=lambda post: post["date"], reverse=True)


def render_body(post):
    blocks = []
    for block in post["body"]:
        kind = "paragraph" if isinstance(block, str) else block["type"]
        text = block if isinstance(block, str) else block["text"]
        content = escape(text)
        if kind == "paragraph":
            content = content.replace("Contact FTAS", '<a href="/contact.html">Contact FTAS</a>')
        tag = "h2" if kind == "heading" else "p"
        blocks.append(f"            <{tag}>{content}</{tag}>")
    return "\n".join(blocks)


def site_chrome(listing):
    """Reuse the current site header/footer instead of maintaining another copy."""
    def extract(tag):
        match = re.search(rf"    <{tag}\b.*?</{tag}>", listing, re.DOTALL)
        if not match:
            raise ValueError(f"Could not find shared {tag} in insights.html")
        # Articles live in a subdirectory, so local links must start at the root.
        return re.sub(r'(href|src)="(?![a-z]+:|/|#)([^"]+)"', r'\1="/\2"', match[0])
    return extract("header"), extract("footer")


def render_article(post, template, header, footer):
    schema = {
        "@context": "https://schema.org",
        "@type": "Article",
        "@id": post["canonicalUrl"] + "#article",
        "headline": post["title"],
        "description": post["seoDescription"],
        "url": post["canonicalUrl"],
        "mainEntityOfPage": {"@type": "WebPage", "@id": post["canonicalUrl"]},
        "datePublished": post["date"],
        "author": {"@type": "Organization", "name": post["author"], "url": SITE_URL},
        "publisher": {
            "@type": "Organization", "name": "Financial Technology Advisory Services",
            "url": SITE_URL,
            "logo": {"@type": "ImageObject", "url": SITE_URL + "/assets/fsa-logo.png"},
            "sameAs": [COMPANY_LINKEDIN],
        },
        "image": post["imageUrl"],
        "articleSection": post["category"],
        "inLanguage": "en-ZA",
        "wordCount": post["wordCount"],
        "timeRequired": f"PT{post['readingMinutes']}M",
    }
    values = {key: escape(str(value), quote=True) for key, value in post.items()}
    values.update({
        "header": header, "footer": footer,
        "body": render_body(post),
        "schema": json.dumps(schema, ensure_ascii=False, indent=6).replace("<", "\\u003c"),
        "shareUrl": "https://www.linkedin.com/sharing/share-offsite/?url=" + quote(post["canonicalUrl"], safe=""),
    })
    return version_shared_assets(template.substitute(values))


def render_listing(posts):
    featured, *remaining = posts

    def meta(post):
        return (f"{escape(post['type'])} / {escape(post['category'])} / "
                f'<time datetime="{post["date"]}">{post["displayDate"]}</time>')

    cards = [
        '          <div class="insight-grid" data-posts-list data-posts-prerendered>',
        '            <article class="featured-post">',
        f'              <p class="post-meta">{meta(featured)}</p>',
        f'              <h2>{escape(featured["title"])}</h2>',
        f'              <p>{escape(featured["excerpt"])}</p>',
        f'              <a href="{article_path(featured)}" aria-label="Read insight: {escape(featured["title"], quote=True)}">Read insight</a>',
        '            </article>',
        '            <div class="post-list">',
    ]
    for post in remaining:
        cards.extend([
            '              <article>',
            f'                <p class="post-date">{meta(post)}</p>',
            f'                <h3><a href="{article_path(post)}">{escape(post["title"])}</a></h3>',
            f'                <p>{escape(post["excerpt"])}</p>',
            '              </article>',
        ])
    cards.extend(['            </div>', '          </div>'])
    return "\n".join(cards)


def render_sitemap(posts, source):
    ET.register_namespace("", SITEMAP_NS)
    root = ET.fromstring(source)
    tag = lambda name: f"{{{SITEMAP_NS}}}{name}"
    # Replace article entries while retaining unrelated pages and their metadata.
    for entry in list(root):
        location = entry.findtext(tag("loc"), "")
        path = urlparse(location).path
        if path in ("/post", "/post.html") or path.startswith(("/insights/", "/articles/")):
            root.remove(entry)
        else:
            entry.find(tag("loc")).text = SITE_URL + path
            if path == "/insights":
                entry.find(tag("lastmod")).text = max(
                    entry.findtext(tag("lastmod"), ""), posts[0]["date"])
    for post in posts:
        entry = ET.SubElement(root, tag("url"))
        for key, value in (("loc", post["canonicalUrl"]), ("lastmod", post["date"]),
                           ("changefreq", "yearly"), ("priority", "0.6")):
            ET.SubElement(entry, tag(key)).text = value
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def build(check=False):
    posts = normalise_posts(json.loads((ROOT / "posts.json").read_text(encoding="utf-8")))
    listing = (ROOT / "insights.html").read_text(encoding="utf-8")
    if listing.count(LIST_START) != 1 or listing.count(LIST_END) != 1:
        raise ValueError("insights.html must contain one pair of insights generation markers")
    header, footer = site_chrome(listing)
    template = Template((ROOT / "templates/article.html").read_text(encoding="utf-8"))
    outputs = {ROOT / f"articles/{post['slug']}.html": render_article(post, template, header, footer)
               for post in posts}
    before, rest = listing.split(LIST_START)
    _, after = rest.split(LIST_END)
    outputs[ROOT / "insights.html"] = version_shared_assets(update_page_metadata(before + LIST_START + "\n" + render_listing(posts) + "\n          " + LIST_END + after))
    outputs[ROOT / "sitemap.xml"] = render_sitemap(posts, (ROOT / "sitemap.xml").read_text(encoding="utf-8"))
    for path in ROOT.glob("*.html"):
        if path.name != "insights.html":
            outputs[path] = version_shared_assets(update_page_metadata(path.read_text(encoding="utf-8")))
    robots_path = ROOT / "robots.txt"
    outputs[robots_path] = re.sub(r"(?m)^Sitemap: .*$", f"Sitemap: {SITE_URL}/sitemap.xml",
                                 robots_path.read_text(encoding="utf-8"))
    stale = []
    for path, content in outputs.items():
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            stale.append(str(path.relative_to(ROOT)))
            if not check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
    if check and stale:
        raise ValueError("Generated files are out of date; run python3 scripts/build-insights.py: " + ", ".join(stale))
    print(f"{'Checked' if check else 'Built'} {len(posts)} articles, Insights listing and sitemap.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if generated files need rebuilding")
    args = parser.parse_args()
    try:
        build(check=args.check)
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.exit(1, f"Insights build failed: {error}\n")
