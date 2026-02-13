"""Main ISA scraper using Playwright."""
import logging
import re
import sys
from datetime import datetime
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright, Page, TimeoutError as PwTimeout

from .config import BASE_URL, PAGES, HEADLESS, SLOW_MO, TIMEOUT_MS, DOWNLOADS_DIR, DB_PATH, DEFAULT_CUTOFF_DATE
from .database import Database
from .downloader import download_file

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger(__name__)

# Will be set from CLI or default
CUTOFF_DATE: datetime | None = None


def parse_hebrew_date(text: str) -> str | None:
    """Try to parse dates like '01/01/2024' or '2024-01-01'."""
    text = text.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def click_load_more(page: Page) -> bool:
    """Try to click 'load more' / pagination buttons. Returns True if more content was loaded."""
    # Common Hebrew "load more" texts
    selectors = [
        "button:has-text('טען עוד')",
        "button:has-text('הצג עוד')",
        "a:has-text('טען עוד')",
        "a:has-text('הצג עוד')",
        "button:has-text('עוד')",
        ".load-more",
        ".show-more",
        "button.more",
        "[class*='load-more']",
        "[class*='show-more']",
        # Pagination next
        "a:has-text('הבא')",
        "a:has-text('>')",
        ".pagination .next",
        "li.next a",
    ]
    for sel in selectors:
        try:
            btn = page.query_selector(sel)
            if btn and btn.is_visible():
                btn.click()
                page.wait_for_timeout(2000)
                try:
                    page.wait_for_load_state("networkidle", timeout=10000)
                except PwTimeout:
                    pass
                return True
        except Exception:
            continue
    return False


def load_all_content(page: Page, max_clicks: int = 20) -> int:
    """Keep clicking 'load more' until no more content. Returns number of clicks."""
    clicks = 0
    for _ in range(max_clicks):
        before_count = len(page.query_selector_all("ul.list-page-search > li"))
        if click_load_more(page):
            clicks += 1
            after_count = len(page.query_selector_all("ul.list-page-search > li"))
            if after_count == before_count:
                break  # No new items loaded
        else:
            break
    if clicks:
        log.info(f"  Clicked 'load more' {clicks} times")
    return clicks


def extract_publications_from_page(page: Page, url: str, source_name: str) -> list[dict]:
    """Extract publication links from a loaded page."""
    publications = []

    # Wait for main content to load
    try:
        page.wait_for_load_state("networkidle", timeout=TIMEOUT_MS)
    except PwTimeout:
        log.warning(f"Timeout waiting for networkidle on {url}")

    # Load all paginated content
    load_all_content(page)

    # ISA pages use a specific UL with class 'list-page-search' for publication listings
    items = page.query_selector_all("ul.list-page-search > li")
    if items:
        log.info(f"Found {len(items)} items with selector: ul.list-page-search > li")
    else:
        log.warning(f"No items found with 'ul.list-page-search > li' on {url}")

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

    # Skip navigation / breadcrumb / sidebar links
    NAV_TEXTS = {"דף הבית", "תאגידים", "עמדות הרשות", "הודעות סגל", "חקיקה",
                 "פרסומים", "אודות", "צור קשר", "חיפוש", "ביקורת ואכיפה",
                 "בינלאומי", "דיווח רישום והפצה", "משקיעים", "מפוקחים"}
    if title in NAV_TEXTS:
        return None
    # Skip links that are just "/" (homepage)
    if href == "/":
        return None

    # Try to find date near the item
    date_str = None
    parent_text = item.inner_text() or ""
    date_match = re.search(r'(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4})', parent_text)
    if date_match:
        date_str = parse_hebrew_date(date_match.group(1))

    # Filter by cutoff date (if no date, include anyway)
    if date_str and CUTOFF_DATE:
        try:
            pub_date = datetime.strptime(date_str, "%Y-%m-%d")
            if pub_date < CUTOFF_DATE:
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


def scrape_page(page: Page, db: Database, name: str, category: str, url_path: str) -> dict:
    """Scrape a single ISA page. Returns stats dict."""
    url = BASE_URL + url_path
    log.info(f"Scraping: {name} -> {url}")
    stats = {"name": name, "found": 0, "new": 0, "files": 0, "errors": 0}

    try:
        page.goto(url, timeout=TIMEOUT_MS, wait_until="domcontentloaded")
    except PwTimeout:
        log.error(f"Timeout navigating to {url}")
        stats["errors"] += 1
        return stats

    # Give SPA time to render
    page.wait_for_timeout(3000)

    pubs = extract_publications_from_page(page, url, name)
    stats["found"] = len(pubs)
    log.info(f"Found {len(pubs)} candidate items on {name}")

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
                    stats["files"] += 1
                file_hash = fhash
                file_size = fsize
                content_type = ctype
            except Exception as e:
                log.warning(f"Failed to download {pub['url']}: {e}")
                stats["errors"] += 1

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
            stats["new"] += 1
            log.info(f"  NEW: {pub.get('title', pub['url'][:80])}")

    return stats


def run(pages=None, since: str | None = None):
    """Run the scraper on all configured pages."""
    global CUTOFF_DATE
    cutoff_str = since or DEFAULT_CUTOFF_DATE
    CUTOFF_DATE = datetime.strptime(cutoff_str, "%Y-%m-%d")
    log.info(f"Cutoff date: {CUTOFF_DATE.strftime('%Y-%m-%d')}")

    pages_to_scrape = pages or PAGES
    all_stats = []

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
                    stats = scrape_page(page, db, name, category, url_path)
                    all_stats.append(stats)
                    log.info(f"  → {stats['new']} new from {name} ({stats['found']} found, {stats['files']} files)")
                except Exception as e:
                    log.error(f"Error scraping {name}: {e}")
                    all_stats.append({"name": name, "found": 0, "new": 0, "files": 0, "errors": 1})

            browser.close()

        total_new = sum(s["new"] for s in all_stats)
        total_found = sum(s["found"] for s in all_stats)
        total_files = sum(s["files"] for s in all_stats)
        total_errors = sum(s["errors"] for s in all_stats)
        log.info(f"=== SUMMARY ===")
        log.info(f"Total found: {total_found}, New: {total_new}, Files downloaded: {total_files}, Errors: {total_errors}")
        log.info(f"Total in DB: {db.count()}")

    return all_stats


def main():
    import argparse
    parser = argparse.ArgumentParser(description="ISA Publications Scraper")
    parser.add_argument("--headless", action="store_true", help="Run in headless mode")
    parser.add_argument("--page", type=int, help="Scrape only page N (0-indexed)")
    parser.add_argument("--since", type=str, default=None,
                        help=f"Only collect publications from this date onwards (YYYY-MM-DD, default: {DEFAULT_CUTOFF_DATE})")
    args = parser.parse_args()

    if args.headless:
        import os
        os.environ["ISA_HEADLESS"] = "true"

    pages = None
    if args.page is not None:
        pages = [PAGES[args.page]]

    run(pages, since=args.since)


if __name__ == "__main__":
    main()
