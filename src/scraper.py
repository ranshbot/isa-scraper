"""Main ISA scraper using Playwright."""
import logging
import re
import sys
from datetime import datetime
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright, Page, TimeoutError as PwTimeout

from .config import BASE_URL, PAGES, HEADLESS, SLOW_MO, TIMEOUT_MS, DOWNLOADS_DIR, DB_PATH, DATE_CUTOFF
from .database import Database
from .downloader import download_file

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)


def parse_hebrew_date(text: str) -> str | None:
    """Try to parse dates like '01/01/2024' or '2024-01-01'."""
    text = text.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def extract_publications_from_page(page: Page, url: str, source_name: str) -> list[dict]:
    """Extract publication links from a loaded page."""
    publications = []

    # Wait for main content to load
    try:
        page.wait_for_load_state("networkidle", timeout=TIMEOUT_MS)
    except PwTimeout:
        log.warning(f"Timeout waiting for networkidle on {url}")

    # Try multiple selectors that ISA SharePoint pages use
    # The site typically renders items in list/table format
    selectors = [
        # Common SharePoint list items
        "div.news-item, div.item-row, tr.ms-itmhover",
        # Links within content area
        "div.main-content a[href], div.content-area a[href], main a[href]",
        # Table rows with links
        "table tbody tr",
        # Generic content links
        ".lobby-item, .news-lobby-item, .item-wrapper",
    ]

    items = []
    for sel in selectors:
        items = page.query_selector_all(sel)
        if items:
            log.info(f"Found {len(items)} items with selector: {sel}")
            break

    if not items:
        # Fallback: grab all links in the page body
        log.warning(f"No items found with known selectors on {url}, falling back to all links")
        items = page.query_selector_all("a[href]")

    for item in items:
        try:
            pub = _extract_single_item(item, page, url, source_name)
            if pub:
                publications.append(pub)
        except Exception as e:
            log.debug(f"Error extracting item: {e}")

    return publications


def _extract_single_item(item, page: Page, page_url: str, source_name: str) -> dict | None:
    """Extract a single publication from a DOM element."""
    # If item is a link itself
    if item.evaluate("el => el.tagName") == "A":
        href = item.get_attribute("href")
        title = (item.inner_text() or "").strip()
    else:
        # Find link within item
        link = item.query_selector("a[href]")
        if not link:
            return None
        href = link.get_attribute("href")
        title = (link.inner_text() or "").strip()

    if not href:
        return None

    # Build full URL
    if href.startswith("/"):
        full_url = BASE_URL + href
    elif href.startswith("http"):
        full_url = href
    else:
        full_url = urljoin(page_url, href)

    # Skip non-ISA links and anchors
    if "#" == href or not href or "javascript:" in href:
        return None
    if "new.isa.gov.il" not in full_url and not href.startswith("/"):
        return None

    # Try to find date near the item
    date_str = None
    parent_text = item.inner_text() or ""
    date_match = re.search(r'(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4})', parent_text)
    if date_match:
        date_str = parse_hebrew_date(date_match.group(1))

    # Filter by date if we have one
    if date_str:
        try:
            pub_date = datetime.strptime(date_str, "%Y-%m-%d")
            if pub_date < DATE_CUTOFF:
                return None
        except ValueError:
            pass

    # Determine if it's a direct file link
    is_file = any(full_url.lower().endswith(ext) for ext in (".pdf", ".doc", ".docx", ".xls", ".xlsx"))

    return {
        "url": full_url,
        "title": title[:500] if title else None,
        "pub_date": date_str,
        "source_page": source_name,
        "is_file": is_file,
    }


def scrape_page(page: Page, db: Database, name: str, category: str, url_path: str) -> int:
    """Scrape a single ISA page. Returns number of new publications."""
    url = BASE_URL + url_path
    log.info(f"Scraping: {name} -> {url}")

    try:
        page.goto(url, timeout=TIMEOUT_MS, wait_until="domcontentloaded")
    except PwTimeout:
        log.error(f"Timeout navigating to {url}")
        return 0

    # Give SPA time to render
    page.wait_for_timeout(3000)

    pubs = extract_publications_from_page(page, url, name)
    log.info(f"Found {len(pubs)} candidate items on {name}")

    new_count = 0
    for pub in pubs:
        if db.url_exists(pub["url"]):
            continue

        file_path = None
        file_hash = None
        file_size = None
        content_type = None

        if pub["is_file"]:
            try:
                path, fhash, fsize, ctype = download_file(
                    pub["url"], DOWNLOADS_DIR, pub.get("title")
                )
                # Check dedup
                existing = db.hash_exists(fhash)
                if existing:
                    log.info(f"Duplicate file (same SHA256), reusing: {existing}")
                    path.unlink()  # Remove duplicate
                    file_path = existing
                else:
                    file_path = str(path.relative_to(DOWNLOADS_DIR.parent))
                file_hash = fhash
                file_size = fsize
                content_type = ctype
            except Exception as e:
                log.warning(f"Failed to download {pub['url']}: {e}")

        inserted = db.insert(
            url=pub["url"],
            title=pub.get("title"),
            pub_date=pub.get("pub_date"),
            category=category,
            pub_type=name,
            source_page=name,
            file_path=file_path,
            file_hash_sha256=file_hash,
            content_type=content_type,
            file_size=file_size,
        )
        if inserted:
            new_count += 1
            log.info(f"  NEW: {pub.get('title', pub['url'][:80])}")

    return new_count


def run(pages=None):
    """Run the scraper on all configured pages."""
    pages_to_scrape = pages or PAGES
    total_new = 0

    with Database(DB_PATH) as db:
        log.info(f"Database has {db.count()} existing publications")

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=HEADLESS, slow_mo=SLOW_MO)
            context = browser.new_context(
                locale="he-IL",
                viewport={"width": 1280, "height": 900},
            )
            page = context.new_page()

            for name, category, url_path in pages_to_scrape:
                try:
                    new = scrape_page(page, db, name, category, url_path)
                    total_new += new
                    log.info(f"  → {new} new from {name}")
                except Exception as e:
                    log.error(f"Error scraping {name}: {e}")

            browser.close()

        log.info(f"Done. {total_new} new publications. Total in DB: {db.count()}")

    return total_new


def main():
    import argparse
    parser = argparse.ArgumentParser(description="ISA Publications Scraper")
    parser.add_argument("--headless", action="store_true", help="Run in headless mode")
    parser.add_argument("--page", type=int, help="Scrape only page N (0-indexed)")
    args = parser.parse_args()

    if args.headless:
        import os
        os.environ["ISA_HEADLESS"] = "true"

    pages = None
    if args.page is not None:
        pages = [PAGES[args.page]]

    run(pages)


if __name__ == "__main__":
    main()
