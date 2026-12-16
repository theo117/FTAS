# FTAS website

The website uses static HTML, the shared `style.css`, and vanilla JavaScript in
`script.js`. Article content lives in `posts.json`; there is no database, CMS,
JavaScript framework or npm dependency. The live site's response identifies its
server as LiteSpeed. `.htaccess` contains the Apache-compatible production
routing and security headers; `vercel.json` preserves the alternate Vercel setup.

## Insights publishing

The article content and listing are generated **before deployment**, so visitors,
search engines and LinkedIn receive complete HTML without waiting for JavaScript.
Python 3.9+ is needed only on the developer's computer to generate these files.
Production serves ordinary files and does not need Python or Node.

The publishing script also versions the shared CSS and JavaScript URLs in all
site HTML using their content hashes. Returning visitors therefore fetch updated
assets after a manual upload. Rebuild after changing either shared file.

1. Add an article object to `posts.json`. The loan repayment article is a complete
   example. Use these fields:

   | Field | Purpose |
   | --- | --- |
   | `id` | Unique, stable identifier; defaults to the slug for older articles |
   | `slug` | Unique lowercase words separated with hyphens |
   | `title` | Full, approved article title |
   | `author` | Author attribution; defaults to FTAS |
   | `date` | Confirmed publication date in `YYYY-MM-DD`, using Africa/Johannesburg |
   | `type` | Listing label, for example `Insight` |
   | `category` | Article topic |
   | `excerpt` | Summary displayed in the Insights listing |
   | `image` | Existing, approved `/assets/...` image path |
   | `imageAlt` | Meaningful image description |
   | `body` | Paragraph strings and/or `{ "type": "heading", "text": "..." }` blocks |
   | `seoTitle` | Search and social preview title |
   | `seoDescription` | Search and social preview description |
   | `canonicalUrl` | `https://www.fintechadv.co.za/insights/<slug>` |

   Paragraph objects with `"type": "paragraph"` are also supported. Content is
   plain text, escaped during generation. Do not insert HTML into the JSON.
   The words `Contact FTAS` in a paragraph automatically link to `/contact`
   without changing the article's wording. Images must exist within `assets/`.
   Keep existing slugs unchanged so bookmarks continue to work.

2. Run:

   ```bash
   python3 scripts/build-insights.py
   python3 scripts/build-insights.py --check
   PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
   node --check script.js
   ```

3. Review the generated files in `articles/`, the latest-first listing in
   `insights.html`, and `sitemap.xml`. Include these files in the release together
   with the updated content, JavaScript, CSS and routing configuration.

All article pages use `templates/article.html`, reuse the header/footer from
`insights.html`, and inherit typography, responsive layout, author/date display,
reading time, share/copy controls and metadata. Reading time rounds up the body
word count, including section headings, at 200 words per minute.

The generated `articles/<slug>.html` file is served at `/insights/<slug>` through
the host's rewrite rules. Keeping generated files in `articles/` avoids creating
a physical `insights` directory that would conflict with the existing `/insights`
listing. Do not create an `insights/` directory or hand-edit generated HTML.
On Vercel, the rewrite destination omits `.html` to match `cleanUrls: true`.
See the [Vercel rewrite reference](https://vercel.com/docs/routing/rewrites).

Older `/post?slug=...` and `/post.html?slug=...` links remain supported: their
existing JavaScript entry point forwards visitors to the static article page.
These compatibility redirects require JavaScript. Share the permanent
`/insights/<slug>` URL for article-specific crawler metadata.

## LinkedIn and copy link

Each generated page has a normal link to
`https://www.linkedin.com/sharing/share-offsite/?url=` followed by its URL-encoded,
absolute production canonical URL. It opens in a new tab with
`rel="noopener noreferrer"` and an accessible label. It works without JavaScript.
The visitor decides whether to publish inside LinkedIn; there is no LinkedIn API,
automatic publishing or authentication integration.

The shared JavaScript enables Copy article link and uses the Clipboard API.
On browsers that deny or lack clipboard access, a selected, read-only URL field
allows manual copying. Status messages are announced to assistive technology.
Copy controls stay hidden when JavaScript is disabled.

Each page footer contains one separate Follow FTAS on LinkedIn link to the
official company page supplied in the brief.

## Metadata

Every generated article includes its own HTML title, description, author,
canonical URL, Open Graph title/description/URL/image/image alt/site name,
`og:type=article`, publication date and section, Twitter large-image card fields,
and Article JSON-LD. These are present in the initial HTML response. Canonical,
image and sharing URLs use the production HTTPS domain.

The loan repayment article uses the approved SEO title and description, author
Financial Technology Advisory Services (FTAS), category Embedded Lending, and
publication date `2026-12-13` (displayed as 13 December 2026). Dates are stored
as calendar dates, so a visitor's device timezone cannot shift them.

Its social image reuses the site's existing
`assets/fintech-advisory-visual.png` unchanged: 1774 x 887 pixels. No new imagery
was created. A future approved 1200 x 630 asset can be selected in `posts.json`.

## Browser verification

For an isolated local Apache preview on Debian/Ubuntu:

```bash
python3 tests/preview_apache.py
```

In VS Code, use **Terminal > Run Task > FTAS: Start Apache preview** to run the
same command in a dedicated terminal. Keep that terminal running while viewing
the site at `http://127.0.0.1:4173/`. The Insights listing is at
`http://127.0.0.1:4173/insights`.

The Live Server extension on port 5500 does not apply Apache `.htaccess` rules.
Use the Apache preview for the extensionless page and article URLs. If the
browser cannot connect to port 4173 after closing or restarting the editor,
start the preview task again.

In another terminal, with Google Chrome installed and Node 22+:

```bash
node tests/browser-insights.mjs
```

Use `CHROME_BIN` to select another Chrome binary, or `FTAS_TEST_URL` to test an
existing preview with the same routing. The local server reads the site's actual
rules while omitting the production-only HTTPS/hostname redirect. It listens
only on localhost and does not modify Apache's system configuration.

The browser checks HTTP responses, layouts at 1440/768/390/320 pixels, direct
reloads, clipboard success and fallback, keyboard skip navigation, mobile menu,
listing/contact navigation, every legacy article link, operation without
JavaScript, existing pages, broken images, HTTP failures and console errors.
Screenshots go to a temporary directory printed by the browser test.
The content checks verify verbatim approved wording, all metadata, date
consistency, local links/anchors, company links, sitemap and input validation.
No forms are submitted and nothing is posted to LinkedIn by these tests.

There were no existing package scripts, linter, test runner or production build
command. `build-insights.py` is the static production generation step; `--check`
detects stale outputs without changing files.

## Release after approval

The intended publication date is **13 December 2026**. If production deployment
occurs later, change this article's `date` to the actual publication date in
Africa/Johannesburg and regenerate before publishing. The listing, displayed
date, Open Graph publication date, JSON-LD and sitemap update together.

1. Obtain explicit approval before pushing, merging or deploying.
2. Update the publication date if necessary, rebuild, run the checks, and review
   the final files. Preserve a backup of the current production files.
3. Through the existing hosting workflow, release `.htaccess`, `posts.json`,
   `insights.html`, `articles/`, `script.js`, `style.css`, `sitemap.xml` and the
   changed root HTML files for their footer links as one release. Keep current
   assets and unrelated files. Python, tests and templates are development files;
   they are not needed in the public web root. If using the alternate Vercel
   workflow, include `vercel.json` and the checked-in generated files.
4. Confirm `/insights` and
   `/insights/when-does-a-loan-repayment-count` return HTTP 200 over HTTPS, refresh
   works, and View Source shows the correct metadata. Confirm the existing image
   remains public. Clear the host's HTML/CSS/JavaScript cache if needed.
5. Check the final URL with LinkedIn Post Inspector and verify its preview before
   the client shares it. Submit the updated sitemap through the existing search
   engine webmaster account if applicable.

The expected production article URL is:
`https://www.fintechadv.co.za/insights/when-does-a-loan-repayment-count`.
It becomes public only after an approved deployment. Production LinkedIn crawler
and cache behaviour must be checked at that point; a local preview cannot prove
those external results. Vercel's alternate hosting configuration has not been
deployed for this change.

## Implementation handover

In conventional English: the article text remains in the same JSON content file
the site already used. A small publishing script now turns that text into real
web pages before upload. LinkedIn and search engines can therefore read the
right title, summary and image immediately. The same script updates the Insights
listing and sitemap, so future articles follow the same design and sharing rules.

The client-approved article is the latest listing item. Its 473 body words,
including section headings, give a three-minute reading estimate. All four
existing article records were preserved unchanged. The nine root site pages
received the official company link in their existing footers. Header, footer,
navigation, legal copy, contact details and forms retain their existing content.

Files created:

| File | Purpose |
| --- | --- |
| `.gitignore` | Ignore Python bytecode from local checks |
| `README.md` | Architecture, publishing, verification and deployment handover |
| `scripts/build-insights.py` | Validate the JSON and generate static publishing outputs |
| `templates/article.html` | Shared article page and initial-response metadata |
| `articles/when-does-a-loan-repayment-count.html` | New approved article |
| `articles/fintech-bank-partnerships-before-launch.html` | Static version of an existing article |
| `articles/evidence-that-stands-up-to-oversight.html` | Static version of an existing article |
| `articles/reducing-friction-between-compliance-and-delivery.html` | Static version of an existing article |
| `articles/from-project-delivery-to-run-state-assurance.html` | Static version of an existing article |
| `tests/test_insights.py` | Nine content, SEO, link, cache version and validation regression checks |
| `tests/browser-insights.mjs` | Chrome browser regression checks and screenshots |
| `tests/preview_apache.py` | Reproducible local Apache preview |

Files modified:

| File | Change |
| --- | --- |
| `.htaccess` | Resolve permanent article URLs to generated HTML |
| `vercel.json` | Equivalent article rewrite for the existing alternate host configuration |
| `posts.json` | Add the approved article and its publication/SEO fields |
| `insights.html` | Generated latest-first listing, company link and named mobile menu control |
| `script.js` | Shared copy controls, legacy article forwarding and root-relative shared links/assets |
| `style.css` | Scoped, responsive editorial styling and accessible focus states |
| `sitemap.xml` | Add the new article and use static article canonical URLs |
| `index.html`, `about.html`, `services.html`, `contact.html`, `complaints.html`, `post.html`, `paia.html`, `terms.html` | Add one official company link per existing footer |

Validation completed locally: generation and freshness checks, all nine Python
checks, JavaScript syntax checks, the complete Chrome regression suite, and an
audit of local links/anchors across all 15 HTML files. The browser suite passed
at four viewport sizes, with no console errors, uncaught exceptions, broken
images or failed HTTP responses. The documented preview helper also served the
listing, article and contact page with HTTP 200. The reused social image was
confirmed publicly available over HTTPS with HTTP 200.

Routine implementation decisions made under the brief's authorization were the
`/insights/<slug>` URL pattern, storing generated files in `articles/`, using a
standard-library Python publishing script, the Embedded Lending category, a
200-word-per-minute reading estimate, and reusing the existing social image at
its existing size. No additional client approval was requested for those choices.
The publication date was explicitly confirmed by the user.

Outstanding release work: obtain approval to push/merge/deploy, update the date
if deployment is later, and verify the production crawler preview/cache after
release. Actual form delivery was not exercised; the browser tests navigate to
the existing forms without submitting enquiries. The alternate Vercel rewrite
was configured and JSON-validated but has not been tested on a Vercel deployment.
