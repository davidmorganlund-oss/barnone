"""Build the designed print PDFs (Reports 4, 5 and 6) from their HTML sources in _tools/print/.

Usage (from the repository root):
    python3 _tools/build_print_pdfs.py                 # both briefs
    python3 _tools/build_print_pdfs.py smart-on-crime-idaho

Each source is a set of fixed US Letter pages (<section class="page">). The script
renders them with Chrome, stops if any page's content runs into its footer, and writes
<slug>.pdf and <slug>-cover.png (816 x 1056) to the repository root.

Needs: playwright (Chrome or Chromium) and pypdf. Fonts are bundled in _tools/print/fonts,
so nothing else needs installing. GitHub Actions can also run this for you: see
.github/workflows/build-pdfs.yml.
"""
import asyncio, functools, http.server, io, pathlib, sys, threading
from playwright.async_api import async_playwright
from pypdf import PdfReader, PdfWriter

ROOT = pathlib.Path(__file__).resolve().parent.parent

BRIEFS = {
    "smart-on-crime-washington": "Smart on Crime, Smart on the Budget: Washington (BarNone Research Report No. 4)",
    "smart-on-crime-washington-summary": "Smart on Crime, Smart on the Budget: Washington, summary (BarNone Research Report No. 4)",
    "smart-on-crime-idaho": "Smart on Crime, Smart on the Budget: Idaho (BarNone Research Report No. 5)",
    "smart-on-crime-idaho-summary": "Smart on Crime, Smart on the Budget: Idaho, summary (BarNone Research Report No. 5)",
    "smart-on-crime-oregon": "Smart on Crime, Smart on the Budget: Oregon (BarNone Research Report No. 6)",
    "smart-on-crime-oregon-summary": "Smart on Crime, Smart on the Budget: Oregon, summary (BarNone Research Report No. 6)",
}


# PDF "Subject" line; briefs not listed here are still discussion drafts.
SUBJECTS = {
    "smart-on-crime-washington": "Final report, December 2026",
    "smart-on-crime-washington-summary": "Summary of the final report, December 2026",
    "smart-on-crime-idaho": "Final report, December 2026",
    "smart-on-crime-idaho-summary": "Summary of the final report, December 2026",
    "smart-on-crime-oregon": "Final report, December 2026",
    "smart-on-crime-oregon-summary": "Summary of the final report, December 2026",
}


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    handler.log_message = lambda *a, **k: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


async def build(browser, base, slug, title):
    page = await browser.new_page(viewport={"width": 816, "height": 1056})
    await page.goto(f"{base}/_tools/print/{slug}.html", wait_until="networkidle")
    await page.evaluate("document.fonts.ready")
    missing = await page.evaluate(
        "[...document.fonts].filter(f => f.status === 'error').map(f => f.family)")
    if missing:
        raise SystemExit(f"{slug}: fonts did not load: {missing}")
    report = await page.evaluate("checkOverflow()")
    bad = [r for r in report if r["overflow_px"] > 0]
    for r in report:
        print(f"  page {r['page']:>2}: room at bottom {r['room_px']:>6}px"
              + (f"  OVERFLOW {r['overflow_px']}px at {r['culprit']}" if r["overflow_px"] else ""))
    if bad and "--force" not in sys.argv:
        print(f"{slug}: content runs into the footer on page(s) "
              + ", ".join(str(r["page"]) for r in bad) + "; PDF not written (use --force to write it anyway)")
        await page.close()
        return False
    await page.locator(".page").first.screenshot(path=str(ROOT / f"{slug}-cover.png"))
    pdf = await page.pdf(prefer_css_page_size=True, print_background=True,
                         margin={"top": "0", "right": "0", "bottom": "0", "left": "0"})
    await page.close()
    reader = PdfReader(io.BytesIO(pdf))
    writer = PdfWriter()
    for p in reader.pages:
        writer.add_page(p)
    subject = SUBJECTS.get(slug, "Discussion draft, November 2026")
    writer.add_metadata({"/Title": title, "/Author": "BarNone", "/Subject": subject})
    with open(ROOT / f"{slug}.pdf", "wb") as fh:
        writer.write(fh)
    n = len(reader.pages)
    note = "" if n % 4 == 0 else "  (not a multiple of 4: add or trim a page for ledger booklets)"
    print(f"{slug}.pdf: {n} pages{note}")
    return True


async def main():
    slugs = [a for a in sys.argv[1:] if not a.startswith("--")] or list(BRIEFS)
    httpd = serve()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    async with async_playwright() as p:
        try:
            browser = await p.chromium.launch(channel="chrome")
        except Exception:
            browser = await p.chromium.launch()
        ok = True
        for slug in slugs:
            print(slug)
            ok = await build(browser, base, slug, BRIEFS[slug]) and ok
        await browser.close()
    httpd.shutdown()
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
