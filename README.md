# FTAS website

The live website is https://fintechadv.teodordev.co.za, published by GitHub Pages
from the repository's `main` branch. The custom hostname is recorded in `CNAME`.
The site uses static HTML, `style.css`, vanilla JavaScript in `script.js`, and
article content in `posts.json`. No database, CMS or npm dependency is required.

The repository also retains `.htaccess` for the separate Apache/LiteSpeed hosting
configuration and `vercel.json` for the alternate Vercel setup. The live GitHub
Pages site uses ordinary article files at `/articles/<slug>.html`.

## Publishing an article

Add an object to `posts.json`. The loan repayment article is a complete example:

| Field | Purpose |
| --- | --- |
| `id` | Unique, stable identifier; defaults to the slug for older articles |
| `slug` | Unique lowercase words separated with hyphens |
| `title` | Full approved article title |
| `author` | Author attribution; defaults to FTAS |
| `date` | Confirmed publication date, `YYYY-MM-DD`, Africa/Johannesburg |
| `type` | Listing label, such as Insight |
| `category` | Article topic |
| `excerpt` | Summary for the Insights listing |
| `image` | Approved existing `/assets/...` image path |
| `imageAlt` | Meaningful image description |
| `body` | Paragraph strings and/or heading/paragraph text objects |
| `seoTitle` | Search and sharing title |
| `seoDescription` | Search and sharing description |
| `canonicalUrl` | `https://<CNAME hostname>/articles/<slug>.html` |

Use `{ "type": "heading", "text": "..." }` for a section heading, or
`{ "type": "paragraph", "text": "..." }` for a paragraph. Plain paragraph strings
remain supported. Text is escaped during generation. The original words
`Contact FTAS` automatically link to `/contact.html`.

From the repository root, run:

```bash
python3 scripts/build-insights.py
python3 scripts/build-insights.py --check
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
node --check script.js
```

Python 3.9+ is needed only to prepare the files locally. The script updates all
article pages, the latest-first listing in `insights.html`, `sitemap.xml`, public
metadata and `robots.txt`. CSS and JavaScript references include content hashes
so returning visitors fetch updated files. Rebuild after changing shared assets.
Include the generated outputs in the commit that will be published.

`CNAME` supplies the HTTPS hostname for canonical, Open Graph, image, sharing,
publisher and sitemap URLs. If changing the hostname, update explicit article
`canonicalUrl` values in the JSON too, then regenerate. Existing canonical page
metadata is retargeted in the HTML head; legal body copy and contact details are
preserved.

## Shared article behaviour

`templates/article.html` reuses the current header/footer from `insights.html`.
Every generated article receives author, date, category, reading time, responsive
layout, keyboard skip navigation, LinkedIn sharing, copy link and a manual-copy
fallback. Reading time rounds up body words, including section headings, at
200 words per minute.

The normal LinkedIn sharing link opens the standard `share-offsite` endpoint in
a new tab with `noopener noreferrer`, using the encoded public canonical URL.
Visitors complete the post in their own LinkedIn account. The separate footer
link follows the official FTAS company page. There is no LinkedIn API integration.

Complete article content and HTML title, description, canonical, Open Graph,
Twitter large-image card and Article JSON-LD metadata are in the initial HTML
response. Article pages and the listing work with JavaScript disabled. The copy
button is enabled when JavaScript runs and announces success or a selected URL
fallback to assistive technology.

All four original article records remain unchanged. Existing `/post?slug=...`
and `/post.html?slug=...` bookmarks forward in JavaScript to the corresponding
`/articles/<slug>.html` file. Apache's older `/insights/<slug>` alias remains
configured for that hosting environment. New public links use the static files.

The loan repayment article contains the approved 473 body words, including
headings, and has a three-minute reading estimate. Its publication date is
16 December 2026, updated from the originally intended 13 December date under
the user's instruction to use the later first deployment date. It reuses the
approved `assets/fintech-advisory-visual.png` at its existing 1774 x 887 size.

## Local preview and verification

For a static preview matching GitHub Pages' existing clean top-level URLs:

```bash
python3 tests/preview_static.py
```

Open http://127.0.0.1:4175/. In VS Code, choose **Terminal > Run Task >
FTAS: Start static preview**. Keep its terminal running. The article links are
ordinary `.html` URLs and also work in Live Server through the existing pages'
`.html` navigation links.

With Node 22+ and Google Chrome installed, use a second terminal:

```bash
node tests/browser-insights.mjs
```

Set `FTAS_TEST_URL` to inspect another preview or the public website, and
`CHROME_BIN` to select a different Chrome binary. The suite checks initial HTML,
article layouts at 1440/768/390/320 pixels, direct reloads, real clipboard copy,
clipboard fallback, keyboard skip link, mobile navigation, listing/contact
navigation, all legacy article bookmarks, operation without JavaScript, original
site pages, company links, broken images, console errors and HTTP failures.
Screenshots are written to the printed temporary directory. Forms are inspected
without submitting enquiries or posting on LinkedIn.

The ten Python checks cover exact approved wording, metadata, date consistency,
reading time, links, sitemap, live hostname, shared asset versions and content
validation. `--check` detects stale generated files without changing them.

The older **FTAS: Start Apache preview** task and `tests/preview_apache.py` remain
available on Debian/Ubuntu at port 4173 for checking the Apache/LiteSpeed rules.

## Release and rollback

Changes in a feature branch become live on this GitHub Pages domain after they
are reviewed and merged into `main` and the Pages build/deployment succeeds.
Pushing only the feature branch does not publish it. `_config.yml` excludes
scripts, tests, templates, documentation, old upload packages and Vercel config
from the published Pages output.

Before an approved release, regenerate and run the checks, review the final
changes, and record the previous `main` commit. Verify the Pages deployment run
and the public homepage, article URL, direct refresh, sharing metadata, company
link, copy control, contact link, mobile layout and existing article bookmarks.
The expected new article URL is:

https://fintechadv.teodordev.co.za/articles/when-does-a-loan-repayment-count.html

Use LinkedIn Post Inspector after the public URL is available. Publication dates
use calendar dates in Africa/Johannesburg. If the first release is delayed
further, update the article date and regenerate before publishing.

For a regression, revert the release merge on `main`, preserving unrelated later
commits, and let GitHub Pages redeploy. Verify the original routes and content.
The separate Afrihost site continues to use its manual backup/upload process;
changes to this Pages domain do not upload files to that hosting account.
