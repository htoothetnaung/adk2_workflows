"""One real Playwright action per ADK graph tick, on public task domains."""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import urlparse
import uuid

ALLOWED = {"books.toscrape.com", "docs.python.org", "en.wikipedia.org"}
CONTROL_INFO = "e => ({tag:e.tagName.toLowerCase(),name:(e.getAttribute('aria-label') || e.getAttribute('title') || e.innerText || e.getAttribute('placeholder') || e.getAttribute('name') || '').trim().slice(0,180),href:e.href || null,type:e.type || null})"


def permitted_url(url):
    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.hostname in ALLOWED and parsed.port in {None, 443} and not parsed.username and not parsed.password


class StaleObservation(ValueError):
    pass


class BrowserDriver:
    def __init__(self, artifacts: Path, emit=lambda payload: None):
        self.artifacts = artifacts
        self.emit = emit
        self.playwright = self.browser = self.context = self.page = None
        self.observation = None
        self.controls = {}
        self.visited = []
        self.actions = []
        self.browser_ms = 0.0
        self.startup_ms = 0.0

    async def start(self, url):
        if not permitted_url(url):
            raise ValueError("The scenario URL must be an allowed public HTTPS page")
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise RuntimeError("Install browser dependencies with uv sync --group browser, then uv run playwright install chromium") from exc
        started = time.perf_counter()
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(headless=True)
        self.context = await self.browser.new_context(viewport={"width": 1280, "height": 800}, locale="en-US")

        async def network(route):
            request = route.request
            parsed = urlparse(request.url)
            host = parsed.hostname or ""
            allowed_asset = host in ALLOWED or host == "upload.wikimedia.org" or host.endswith(".wikimedia.org")
            if request.method not in {"GET", "HEAD"}:
                await route.abort()
            elif parsed.scheme in {"data", "blob"} or (parsed.scheme == "https" and parsed.port in {None, 443} and not parsed.username and not parsed.password and allowed_asset):
                await route.continue_()
            else:
                await route.abort()
        await self.context.route("**/*", network)
        self.page = await self.context.new_page()
        self.page.set_default_timeout(12000)
        self.startup_ms = round((time.perf_counter() - started) * 1000, 2)
        navigation_started = time.perf_counter()
        await self.page.goto(url, wait_until="domcontentloaded", timeout=25000)
        self.browser_ms += (time.perf_counter() - navigation_started) * 1000
        self.actions.append({"action": "open", "url": url})
        return await self.observe()

    async def observe(self):
        started = time.perf_counter()
        # Handles bind each visible control to this observation; a proposal
        # cannot supply JavaScript or a new arbitrary selector.
        self.controls = {}
        items = []
        elements = await self.page.query_selector_all("a[href], button, input:not([type=hidden]), select, textarea, [role=button]")
        for element in elements:
            if len(items) >= 100:
                break
            try:
                if not await element.is_visible():
                    continue
                info = await element.evaluate(CONTROL_INFO)
                # Include visible controls outside the viewport too; actual
                # clicks scroll them into view, as a normal locator would.
                eid = f"c{len(items)}"
                items.append({"id": eid, **info})
                self.controls[eid] = (element, info)
            except Exception:
                continue
        page_excerpt = (await self.page.locator("body").inner_text(timeout=12000))[:12000]
        viewport_text = await self.page.evaluate("""() => {
          const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
          const lines = []; let node;
          while ((node = walker.nextNode())) {
            if (!node.textContent.trim() || /^(SCRIPT|STYLE|NOSCRIPT)$/.test(node.parentElement?.tagName || '')) continue;
            const range = document.createRange(); range.selectNodeContents(node);
            const r = range.getBoundingClientRect();
            if (r.width && r.height && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth) lines.push(node.textContent.trim());
          }
          return lines.join(' ').slice(0, 14000);
        }""")
        text = "CURRENT VIEWPORT:\n" + viewport_text + "\nPAGE DOM EXCERPT:\n" + page_excerpt
        oid = str(uuid.uuid4())
        path = self.artifacts / f"{oid}.png"
        await self.page.screenshot(path=str(path), full_page=False)
        url = self.page.url
        if url not in self.visited:
            self.visited.append(url)
        observation = {"observation_id": oid, "url": url, "title": await self.page.title(),
                       "visible_text": text, "viewport_text": viewport_text, "controls": items, "screenshot": path.name,
                       "content_hash": hashlib.sha256(text.encode()).hexdigest()}
        self.observation = observation
        self.browser_ms += (time.perf_counter() - started) * 1000
        self.emit({"type": "observation", "observation": observation})
        return observation

    async def execute(self, proposal):
        if self.observation is None or proposal.observation_id != self.observation["observation_id"]:
            raise StaleObservation("The browser action references an old observation; observe again before acting")
        if proposal.action in {"finish", "blocked"}:
            return self.observation
        started = time.perf_counter()
        try:
            if proposal.action == "navigate":
                if not proposal.url or not permitted_url(proposal.url):
                    raise ValueError("Navigation is limited to the scenario's public domains")
                await self.page.goto(proposal.url, wait_until="domcontentloaded", timeout=25000)
            elif proposal.action in {"click", "type", "select"}:
                reference = self.controls.get(proposal.target_id)
                if reference is None:
                    raise StaleObservation("The target is not an observed control")
                element, observed = reference
                if await element.evaluate(CONTROL_INFO) != observed:
                    raise StaleObservation("The observed control changed since capture; observe again")
                if proposal.action == "click":
                    href = await element.get_attribute("href")
                    if href:
                        from urllib.parse import urljoin
                        if not permitted_url(urljoin(self.page.url, href)):
                            raise ValueError("The selected link is outside the public research domains")
                    await element.click(timeout=12000)
                elif proposal.action == "type":
                    await element.fill(proposal.text or "", timeout=12000)
                else:
                    await element.select_option(label=proposal.text or "", timeout=12000)
                await self.page.wait_for_load_state("domcontentloaded", timeout=12000)
            elif proposal.action == "scroll":
                await self.page.mouse.wheel(0, -650 if proposal.direction == "up" else 650)
            elif proposal.action == "back":
                await self.page.go_back(wait_until="domcontentloaded", timeout=25000)
            else:
                raise ValueError("Unsupported browser action")
            self.actions.append(proposal.model_dump(mode="json"))
            self.emit({"type": "browser_action", "action": proposal.model_dump(mode="json")})
        finally:
            self.browser_ms += (time.perf_counter() - started) * 1000
        return await self.observe()

    async def close(self):
        # Close the process even if context disposal fails; also run on cancel.
        try:
            if self.context:
                await self.context.close()
        finally:
            try:
                if self.browser:
                    await self.browser.close()
            finally:
                if self.playwright:
                    await self.playwright.stop()
