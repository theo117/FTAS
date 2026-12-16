// Run against the static preview or the published GitHub Pages site.
// Uses the installed Chrome and Node 22+, with no npm dependencies.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const base = process.env.FTAS_TEST_URL || "http://127.0.0.1:4175";
const articlePath = "/articles/when-does-a-loan-repayment-count.html";
const hostname = (await readFile(new URL("../CNAME", import.meta.url), "utf8")).trim();
const canonical = `https://${hostname}${articlePath}`;
const output = await mkdtemp(path.join(tmpdir(), "ftas-insights-browser-"));
const chrome = spawn(process.env.CHROME_BIN || "google-chrome", [
  "--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run",
  "--no-default-browser-check", "--disable-background-networking",
  "--remote-debugging-address=127.0.0.1", "--remote-debugging-port=0",
  `--user-data-dir=${output}/profile`, "about:blank",
], { stdio: ["ignore", "ignore", "pipe"] });
let chromeErrors = "";
chrome.stderr.on("data", (data) => { chromeErrors += data; });

const waitFor = async (callback, description, timeout = 15000) => {
  const start = Date.now();
  while (Date.now() - start < timeout) {
    const result = await callback();
    if (result) return result;
    await delay(100);
  }
  throw new Error(`Timed out waiting for ${description}`);
};

let socket;
try {
  const port = await waitFor(async () => {
    try {
      return (await readFile(`${output}/profile/DevToolsActivePort`, "utf8")).split("\n")[0];
    } catch {
      if (chrome.exitCode !== null) throw new Error(`Chrome exited: ${chromeErrors}`);
      return false;
    }
  }, "Chrome startup");
  const target = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, { once: true });
    socket.addEventListener("error", reject, { once: true });
  });
  let nextId = 0;
  const pending = new Map();
  const exceptions = [];
  const consoleErrors = [];
  const failedResponses = [];
  socket.addEventListener("message", ({ data }) => {
    const message = JSON.parse(data);
    if (message.id) {
      const request = pending.get(message.id);
      if (request) {
        pending.delete(message.id);
        clearTimeout(request.timeout);
        if (message.error) request.reject(new Error(JSON.stringify(message.error)));
        else request.resolve(message.result);
      }
    }
    if (message.method === "Runtime.exceptionThrown") exceptions.push(message.params.exceptionDetails);
    if (message.method === "Runtime.consoleAPICalled" && message.params.type === "error") consoleErrors.push(message.params);
    if (message.method === "Log.entryAdded" && message.params.entry.level === "error") consoleErrors.push(message.params.entry);
    if (message.method === "Network.responseReceived" && message.params.response.status >= 400) failedResponses.push(message.params.response);
  });
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++nextId;
    const timeout = setTimeout(() => {
      pending.delete(id);
      reject(new Error(`CDP request timed out: ${method}`));
    }, 15000);
    pending.set(id, { resolve, reject, timeout });
    socket.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async (expression) => {
    const result = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true, userGesture: true });
    assert.ok(!result.exceptionDetails, JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  const navigate = async (url) => {
    await send("Page.navigate", { url: base + url });
    await waitFor(async () => evaluate(`document.readyState === "complete" && location.pathname === ${JSON.stringify(url.split("?")[0])}`), url);
  };
  const click = async (selector) => {
    const box = await evaluate(`(() => { const el = document.querySelector(${JSON.stringify(selector)}); el.scrollIntoView({block:"center"}); const box = el.getBoundingClientRect(); return {x:box.x+box.width/2,y:box.y+box.height/2}; })()`);
    await send("Input.dispatchMouseEvent", { type: "mousePressed", button: "left", clickCount: 1, ...box });
    await send("Input.dispatchMouseEvent", { type: "mouseReleased", button: "left", clickCount: 1, ...box });
  };
  const screenshot = async (name) => {
    const result = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
    await writeFile(path.join(output, name), Buffer.from(result.data, "base64"));
  };

  for (const method of ["Page.enable", "Runtime.enable", "Network.enable", "Log.enable"]) await send(method);
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
  await send("Browser.grantPermissions", { origin: base, permissions: ["clipboardReadWrite", "clipboardSanitizedWrite"] });
  await send("Page.addScriptToEvaluateOnNewDocument", { source: 'localStorage.setItem("ftasCookieConsent", "essential");' });

  const posts = await (await fetch(base + "/posts.json")).json();
  for (const post of posts) {
    const response = await fetch(base + `/articles/${post.slug}.html`, { redirect: "manual" });
    assert.equal(response.status, 200);
    const html = await response.text();
    assert.ok(html.includes('<meta property="og:type" content="article"'));
    assert.ok(html.includes('<script type="application/ld+json">'));
    assert.ok(html.includes(post.title));
  }
  assert.equal((await fetch(base + "/insights", { redirect: "manual" })).status, 200);
  assert.equal((await fetch(base + "/assets/fintech-advisory-visual.png")).status, 200);
  console.log("PASS initial HTTP responses contain article metadata and /insights returns 200 directly");
  for (const viewport of [{ width: 1440, height: 1000 }, { width: 768, height: 1024 }, { width: 390, height: 844 }, { width: 320, height: 740 }]) {
    await send("Emulation.setDeviceMetricsOverride", { ...viewport, deviceScaleFactor: 1, mobile: viewport.width < 720 });
    await navigate(articlePath);
    const layout = await evaluate(`(() => ({
      heading: document.querySelector("h1").textContent,
      bodyParagraphs: document.querySelectorAll("[data-article-body] p").length,
      bodyHeadings: document.querySelectorAll("[data-article-body] h2").length,
      pageWidth: document.documentElement.scrollWidth,
      viewportWidth: innerWidth,
      boxes: [...document.querySelectorAll(".article-header h1, [data-article-body], .article-actions .button")].map(el => {
        const r = el.getBoundingClientRect(); return {left:r.left,right:r.right,width:r.width,height:r.height};
      }),
      brokenImages: [...document.images].filter(img => img.complete && img.naturalWidth === 0).map(img => img.src),
      copyAvailable: !document.querySelector("[data-copy-article-link]").hidden,
    }))()`);
    assert.equal(layout.heading, posts[0].title);
    assert.equal(layout.bodyParagraphs, 12);
    assert.equal(layout.bodyHeadings, 3);
    assert.ok(layout.pageWidth <= layout.viewportWidth, JSON.stringify(layout));
    assert.ok(layout.boxes.every(box => box.left >= 0 && box.right <= layout.viewportWidth + 1 && box.width > 0));
    assert.deepEqual(layout.brokenImages, []);
    assert.ok(layout.copyAvailable);
    await screenshot(`article-${viewport.width}.png`);
    if (viewport.width === 390) {
      await click(".nav-toggle");
      assert.equal(await evaluate('document.querySelector(".nav-toggle").getAttribute("aria-expanded")'), "true");
      await click(".nav-toggle");
    }
    console.log(`PASS article layout at ${viewport.width}px`);
  }

  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
  await navigate(articlePath);
  await send("Page.reload", { ignoreCache: true });
  await waitFor(async () => evaluate('document.readyState === "complete" && !!document.querySelector("[data-article-body]")'), "article refresh");
  assert.equal(await evaluate('document.querySelector("link[rel=canonical]").href'), canonical);
  assert.equal(await evaluate('document.querySelector(".article-share").target'), "_blank");
  assert.equal(await evaluate('new URL(document.querySelector(".article-share").href).searchParams.get("url")'), canonical);
  assert.equal(await evaluate('document.querySelector(".article-content a").getAttribute("href")'), "/contact.html");

  await click("[data-copy-article-link]");
  await waitFor(async () => (await evaluate('document.querySelector("[data-copy-status]").textContent')) === "Article link copied.", "clipboard copy");
  assert.equal(await evaluate("navigator.clipboard.readText()"), canonical);
  console.log("PASS copy link writes the absolute canonical URL to the real clipboard");

  for (const replacement of ['{writeText: async () => { throw new Error("Clipboard denied"); }}', "undefined"]) {
    await evaluate(`Object.defineProperty(navigator, "clipboard", {configurable:true, value:${replacement}})`);
    await click("[data-copy-article-link]");
    await waitFor(async () => evaluate('!document.querySelector("[data-copy-fallback]").hidden'), "manual copy fallback");
    assert.equal(await evaluate("document.activeElement.value"), canonical);
    assert.equal(await evaluate("document.activeElement.selectionEnd - document.activeElement.selectionStart"), canonical.length);
  }
  console.log("PASS clipboard rejection and unavailable API both offer a selected copyable URL");

  await navigate(articlePath);
  await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Tab", windowsVirtualKeyCode: 9 });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Tab", windowsVirtualKeyCode: 9 });
  assert.equal(await evaluate("document.activeElement.textContent"), "Skip to article");
  await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", windowsVirtualKeyCode: 13 });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", windowsVirtualKeyCode: 13 });
  assert.equal(await evaluate("document.activeElement.id"), "article-body");
  console.log("PASS keyboard skip link focuses the article body");

  await navigate("/insights");
  assert.equal(await evaluate('document.querySelector(".featured-post a").getAttribute("href")'), articlePath);
  assert.equal(await evaluate('document.querySelectorAll("[data-posts-list] article").length'), posts.length);
  await screenshot("insights-desktop.png");
  await click(".featured-post a");
  await waitFor(async () => evaluate(`location.pathname === ${JSON.stringify(articlePath)} && document.readyState === "complete"`), "listing link");
  await click(".article-content a");
  await waitFor(async () => evaluate('location.pathname === "/contact.html" && document.readyState === "complete"'), "article contact call-to-action");
  assert.ok(await evaluate('!!document.querySelector("#contact-form")'));
  console.log("PASS article Contact FTAS call-to-action opens the existing contact form");

  for (const post of posts) {
    const destination = `/articles/${post.slug}.html`;
    for (const legacyPath of ["/post?slug=", "/post.html?slug="]) {
      await send("Page.navigate", { url: base + legacyPath + post.slug });
      await waitFor(async () => evaluate(`location.pathname === ${JSON.stringify(destination)} && document.readyState === "complete"`), `legacy link ${post.slug}`);
      assert.equal(await evaluate('document.querySelector("h1").textContent'), post.title);
    }
  }
  console.log(`PASS all ${posts.length} articles and both legacy URL formats`);

  await send("Emulation.setScriptExecutionDisabled", { value: true });
  await navigate(articlePath);
  assert.equal(await evaluate('document.querySelector("h1").textContent'), posts[0].title);
  assert.equal(await evaluate('document.querySelectorAll("[data-article-body] p").length'), 12);
  assert.equal(await evaluate('getComputedStyle(document.querySelector("[data-copy-article-link]")).display'), "none");
  assert.equal(await evaluate('new URL(document.querySelector(".article-share").href).searchParams.get("url")'), canonical);
  await navigate("/insights");
  assert.equal(await evaluate('document.querySelectorAll("[data-posts-list] article").length'), posts.length);
  await send("Emulation.setScriptExecutionDisabled", { value: false });
  console.log("PASS article, LinkedIn share anchor and listing remain usable without JavaScript");

  for (const route of ["/", "/about", "/services", "/contact", "/complaints", "/terms", "/paia"]) {
    await navigate(route);
    assert.ok(await evaluate('!!document.querySelector("h1")'));
    assert.equal(await evaluate(`document.querySelectorAll('a[href="https://www.linkedin.com/company/financial-technology-advisory-services"]').length`), 1);
    if (route === "/contact") assert.ok(await evaluate('!!document.querySelector("#contact-form")'));
  }
  assert.deepEqual(exceptions, [], "Uncaught browser exceptions");
  assert.deepEqual(consoleErrors, [], "Browser console errors");
  assert.deepEqual(failedResponses, [], "HTTP errors in browser requests");
  console.log("PASS existing pages, official footer link, no browser errors or failed HTTP responses");
  console.log(`Screenshots: ${output}`);
} finally {
  socket?.close();
  chrome.kill("SIGTERM");
}
