import unittest

from services.accessibility_pipeline.crawler.autonomous_crawler import (
    crawl_website,
    extract_internal_links,
    ensure_page_reachable,
)
from services.accessibility_pipeline import AccessibilityScanError


class AccessibilityCrawlerTests(unittest.TestCase):
    def test_internal_links_are_read_without_stale_web_elements(self):
        class DynamicPageDriver:
            current_url = "https://example.test/"

            def execute_script(self, _script):
                return [
                    "/next#section",
                    "https://example.test/other",
                    "https://external.test/",
                ]

        self.assertEqual(
            extract_internal_links(
                DynamicPageDriver(),
                "https://example.test/",
            ),
            ["https://example.test/next", "https://example.test/other"],
        )

    def test_crawl_rejects_a_browser_network_error_page(self):
        class ErrorPageDriver:
            current_url = "chrome-error://chromewebdata/"

            def get(self, _url):
                pass

            def execute_script(self, script):
                if "document.readyState" in script:
                    return "complete"
                return ""

        with self.assertRaisesRegex(AccessibilityScanError, "Could not reach"):
            crawl_website(ErrorPageDriver(), "https://example.test/")

    def test_reachability_check_detects_browser_error_content(self):
        class ErrorPageDriver:
            current_url = "https://example.test/"

            def execute_script(self, script):
                if "document.body" in script:
                    return (
                        "This site can’t be reached. "
                        "ERR_HTTP2_PROTOCOL_ERROR"
                    )
                return False

        with self.assertRaisesRegex(
            AccessibilityScanError,
            "Could not reach.*ERR_HTTP2_PROTOCOL_ERROR",
        ):
            ensure_page_reachable(ErrorPageDriver(), "https://example.test/")
