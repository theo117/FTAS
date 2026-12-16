"""Content, SEO and publishing regression checks; no third-party dependencies."""

import copy
import hashlib
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import re
import unittest
from urllib.parse import parse_qs, unquote, urljoin, urlparse
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("insights_build", ROOT / "scripts/build-insights.py")
build = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build)
SLUG = "when-does-a-loan-repayment-count"
# Checked against the supplied client-approved title, headings and paragraphs.
APPROVED_CONTENT_SHA256 = "8a2e6715e99a20761ca59903b8658b9a0b8bbf8b4fe8aab1567fe60ace83ff6f"


class Document(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self.ids = []
        self.text = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.elements.append((tag, attrs))
        if "id" in attrs:
            self.ids.append(attrs["id"])

    def handle_data(self, data):
        self.text.append(data)

    def meta(self, name):
        values = [attrs["content"] for tag, attrs in self.elements
                  if tag == "meta" and (attrs.get("property") == name or attrs.get("name") == name)]
        if len(values) != 1:
            raise AssertionError(f"Expected exactly one {name} meta tag, found {values}")
        return values[0]


class InsightsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw_posts = json.loads((ROOT / "posts.json").read_text())
        cls.posts = build.normalise_posts(cls.raw_posts)

    def test_generated_outputs_are_current(self):
        build.build(check=True)

    def test_shared_assets_have_current_cache_versions(self):
        versions = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()[:12]
                    for name in ("style.css", "script.js")}
        for path in [*ROOT.glob("*.html"), *ROOT.glob("articles/*.html")]:
            for tag, attrs in Document(path.read_text()).elements:
                value = attrs.get("src") if tag == "script" else attrs.get("href") if tag == "link" else None
                if not value:
                    continue
                url = urlparse(value)
                name = url.path.lstrip("/")
                if not url.netloc and name in versions:
                    with self.subTest(file=path.name, asset=name):
                        self.assertEqual(parse_qs(url.query), {"v": [versions[name]]})

    def test_public_metadata_uses_the_live_hostname(self):
        self.assertEqual(build.SITE_URL, "https://" + (ROOT / "CNAME").read_text().strip())
        for path in [*ROOT.glob("*.html"), *ROOT.glob("articles/*.html")]:
            for tag, attrs in Document(path.read_text()).elements:
                value = attrs.get("href") if tag == "link" and attrs.get("rel") == "canonical" else (
                    attrs.get("content") if tag == "meta" and attrs.get("property") in ("og:url", "og:image") else None)
                if value:
                    with self.subTest(file=path.name, value=value):
                        self.assertEqual(urlparse(value).netloc, urlparse(build.SITE_URL).netloc)
        self.assertIn(f"Sitemap: {build.SITE_URL}/sitemap.xml", (ROOT / "robots.txt").read_text())

    def test_approved_article_wording_and_reading_time(self):
        post = next(post for post in self.posts if post["slug"] == SLUG)
        contents = "\n\n".join([post["title"], *(block if isinstance(block, str) else block["text"] for block in post["body"])])
        self.assertEqual(hashlib.sha256(contents.encode()).hexdigest(), APPROVED_CONTENT_SHA256)
        self.assertEqual(post["wordCount"], 473)
        self.assertEqual(post["readingMinutes"], 3)
        source = (ROOT / f"articles/{SLUG}.html").read_text()
        body = re.search(r'data-article-body>(.*?)</div>', source, re.DOTALL)[1]
        rendered = "\n\n".join("".join(Document(block).text) for block in re.findall(r'<(?:p|h2)>(.*?)</(?:p|h2)>', body, re.DOTALL))
        self.assertEqual(rendered, "\n\n".join(contents.split("\n\n")[1:]))
        self.assertEqual(body.count("<h2>"), 3)
        self.assertIn('<a href="/contact.html">Contact FTAS</a>', body)

    def test_initial_html_metadata_and_sharing_for_every_article(self):
        for post in self.posts:
            with self.subTest(slug=post["slug"]):
                source = (ROOT / f"articles/{post['slug']}.html").read_text()
                doc = Document(source)
                self.assertIn(f"<title>{build.escape(post['seoTitle'])}</title>", source)
                for field, value in {
                    "description": post["seoDescription"], "og:type": "article",
                    "og:site_name": "FTAS", "og:title": post["seoTitle"],
                    "og:description": post["seoDescription"], "og:url": post["canonicalUrl"],
                    "og:image": post["imageUrl"], "og:image:alt": post["imageAlt"],
                    "article:published_time": post["date"], "twitter:card": "summary_large_image",
                    "twitter:title": post["seoTitle"], "twitter:description": post["seoDescription"],
                    "twitter:image": post["imageUrl"], "twitter:image:alt": post["imageAlt"],
                }.items():
                    self.assertEqual(doc.meta(field), value)
                canonicals = [attrs["href"] for tag, attrs in doc.elements if tag == "link" and attrs.get("rel") == "canonical"]
                self.assertEqual(canonicals, [post["canonicalUrl"]])
                schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', source, re.DOTALL)[1])
                self.assertEqual(schema["@type"], "Article")
                self.assertEqual(schema["datePublished"], post["date"])
                self.assertEqual(schema["headline"], post["title"])
                self.assertEqual(schema["mainEntityOfPage"]["@id"], post["canonicalUrl"])
                self.assertEqual(schema["wordCount"], post["wordCount"])
                self.assertEqual(schema["author"]["name"], post["author"])
                self.assertIn(f'<time datetime="{post["date"]}">{post["displayDate"]}</time>', source)
                share = next(attrs for tag, attrs in doc.elements if tag == "a" and "sharing/share-offsite" in attrs.get("href", ""))
                self.assertEqual(parse_qs(urlparse(share["href"]).query), {"url": [post["canonicalUrl"]]})
                self.assertEqual(share["target"], "_blank")
                self.assertEqual(set(share["rel"].split()), {"noopener", "noreferrer"})
                self.assertIn("LinkedIn", share["aria-label"])
                self.assertEqual(doc.meta("robots"), "index, follow")
                self.assertEqual(len(doc.ids), len(set(doc.ids)))

    def test_latest_article_and_sitemap(self):
        listing = (ROOT / "insights.html").read_text()
        links = [attrs["href"] for tag, attrs in Document(listing).elements
                 if tag == "a" and attrs.get("href", "").startswith("/articles/")]
        self.assertEqual(links, [build.article_path(post) for post in self.posts])
        self.assertIn("/articles/" + SLUG + ".html", links)
        for post in self.posts:
            self.assertIn(f'<time datetime="{post["date"]}">{post["displayDate"]}</time>', listing)
        root = ET.fromstring((ROOT / "sitemap.xml").read_text())
        ns = {"s": build.SITEMAP_NS}
        entries = {entry.findtext("s:loc", namespaces=ns): entry.findtext("s:lastmod", namespaces=ns)
                   for entry in root.findall("s:url", ns)}
        for post in self.posts:
            self.assertEqual(entries[post["canonicalUrl"]], post["date"])
        self.assertEqual(len(entries), len(set(entries)))

    def test_official_company_link_once_per_footer(self):
        for path in [*ROOT.glob("*.html"), *ROOT.glob("articles/*.html")]:
            source = path.read_text()
            if 'class="site-footer"' not in source:
                continue
            with self.subTest(file=path.name):
                links = [attrs for tag, attrs in Document(source).elements
                         if tag == "a" and attrs.get("href") == build.COMPANY_LINKEDIN]
                self.assertEqual(len(links), 1)
                self.assertEqual(set(links[0]["rel"].split()), {"noopener", "noreferrer"})
                self.assertIn("Follow FTAS on LinkedIn", source)

    def test_internal_links_and_fragments_exist(self):
        for path in [ROOT / "insights.html", *ROOT.glob("articles/*.html")]:
            source = path.read_text()
            origin = build.SITE_URL + "/" + str(path.relative_to(ROOT))
            for tag, attrs in Document(source).elements:
                attribute = "href" if tag in ("a", "link") else "src" if tag in ("script", "img") else None
                if not attribute or attribute not in attrs:
                    continue
                url = urlparse(urljoin(origin, attrs[attribute]))
                if url.netloc != urlparse(build.SITE_URL).netloc:
                    continue
                target_path = unquote(url.path.lstrip("/"))
                if target_path.startswith("insights/"):
                    target_path = "articles/" + target_path.removeprefix("insights/")
                target = ROOT / target_path
                if target.is_dir() or not target.exists():
                    target = target.with_suffix(".html") if url.path != "/" else ROOT / "index.html"
                with self.subTest(file=path.name, link=attrs[attribute]):
                    self.assertTrue(target.is_file(), f"Missing local target: {target}")
                    if url.fragment and target.suffix == ".html":
                        self.assertIn(url.fragment, Document(target.read_text()).ids)

    def test_content_validation_rejects_publication_mistakes(self):
        for field, value in (("date", None), ("date", "2026-02-30"), ("date", "20261213"),
                             ("slug", "../other-page"), ("canonicalUrl", "http://example.com/article"),
                             ("image", "/assets/../posts.json"), ("image", "https://example.com/unapproved.png"),
                             ("body", [{"type": "script", "text": "invalid"}])):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                posts = copy.deepcopy(self.raw_posts)
                posts[0][field] = value
                build.normalise_posts(posts)
        with self.assertRaises(ValueError):
            build.normalise_posts([self.raw_posts[0], self.raw_posts[0]])

    def test_article_text_is_escaped(self):
        post = copy.deepcopy(self.posts[0])
        post["body"] = ['<script>alert("example")</script>', {"type": "heading", "text": "A & B"}]
        html = build.render_body(post)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("<h2>A &amp; B</h2>", html)


if __name__ == "__main__":
    unittest.main()
