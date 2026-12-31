import re
from collections import deque
from urllib.parse import urldefrag, urljoin, urlsplit

from selenium.webdriver.support.ui import WebDriverWait

from services.accessibility_scanner import AccessibilityScanError


MAX_PAGES = 10
MAX_DEPTH = 3


def _origin(url):
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return None
    default_port = 443 if parsed.scheme == "https" else 80
    return parsed.scheme.lower(), parsed.hostname.lower(), parsed.port or default_port


def extract_internal_links(driver, start_url):
    start_origin = _origin(start_url)
    current_url = getattr(driver, "current_url", start_url)
    hrefs = driver.execute_script(
        "return Array.from("
        "document.querySelectorAll('a[href]'), "
        "anchor => anchor.getAttribute('href')"
        ");"
    ) or []
    links = set()

    for href in hrefs:
        link, _fragment = urldefrag(urljoin(current_url, href))
        if _origin(link) == start_origin:
            links.add(link)

    return sorted(links)


def ensure_page_reachable(driver, requested_url):
    current_url = getattr(driver, "current_url", "")
    if _origin(current_url) is None:
        raise AccessibilityScanError(
            f"Could not reach {requested_url}: the browser displayed a network "
            "error instead of the website.",
            status_code=502,
        )

    page_text = driver.execute_script(
        "return document.body ? document.body.innerText : '';"
    ) or ""
    normalized_text = re.sub(
        r"\s+",
        " ",
        page_text.lower().replace("\u2019", "'"),
    )
    browser_error_markers = (
        "this site can't be reached",
        "this site cannot be reached",
        "site cannot be reached",
        "can't reach this page",
        "we're having trouble finding that site",
        "err_name_not_resolved",
        "err_connection_refused",
        "err_connection_timed_out",
        "err_address_unreachable",
        "err_internet_disconnected",
        "err_network_changed",
    )
    has_browser_error = driver.execute_script(
        "return Boolean(document.querySelector('#main-frame-error, .neterror'));"
    )
    if has_browser_error or any(
        marker in normalized_text for marker in browser_error_markers
    ):
        error_code = re.search(r"\bERR_[A-Z0-9_]+\b", page_text.upper())
        error_detail = (
            f" Chromium reported {error_code.group(0)}."
            if error_code
            else ""
        )
        raise AccessibilityScanError(
            f"Could not reach {requested_url}: the browser displayed a network "
            f"error instead of the website.{error_detail}",
            status_code=502,
        )


def crawl_website(driver, start_url, max_pages=MAX_PAGES, max_depth=MAX_DEPTH):
    start_url, _fragment = urldefrag(start_url)
    start_origin = _origin(start_url)
    if start_origin is None:
        raise ValueError("The crawler requires an HTTP or HTTPS start URL.")

    max_pages = min(max(int(max_pages), 1), MAX_PAGES)
    max_depth = min(max(int(max_depth), 0), MAX_DEPTH)
    queue = deque([(start_url, 0)])
    visited = set()
    pages = []

    while queue and len(pages) < max_pages:
        current_url, depth = queue.popleft()
        if current_url in visited:
            continue

        driver.get(current_url)
        WebDriverWait(driver, 10).until(
            lambda browser: browser.execute_script(
                "return document.readyState"
            ) in {"interactive", "complete"},
            f"The page did not become interactive: {current_url}",
        )
        ensure_page_reachable(driver, current_url)
        visited.add(current_url)
        pages.append(current_url)

        if depth >= max_depth:
            continue

        for link in extract_internal_links(driver, start_url):
            if link not in visited and all(link != queued for queued, _ in queue):
                queue.append((link, depth + 1))

    return pages
