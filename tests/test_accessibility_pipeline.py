import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from selenium.common.exceptions import WebDriverException

from services.accessibility_pipeline import AccessibilityScanError
from services.accessibility_pipeline.reporting.report_generator import generate_html
from services.accessibility_pipeline.scanner import scan_accessibility_website


class _FakeDriver:
    def set_page_load_timeout(self, _timeout):
        pass

    def quit(self):
        pass


class AccessibilityPipelineTests(unittest.TestCase):
    def test_html_report_identifies_an_unscored_limited_scan(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            report_path = generate_html(
                {
                    "pages": [
                        {
                            "page": "https://example.test/",
                            "score": None,
                            "scan_note": "HTML-only fallback scan.",
                            "issues": [],
                        }
                    ]
                },
                temp_dir,
            )

            report = Path(report_path).read_text(encoding="utf-8")

        self.assertIn("Not calculated for this scan method.", report)
        self.assertIn("HTML-only fallback scan.", report)
        self.assertNotIn("Accessibility Score: -/100", report)

    def test_missing_dependency_error_identifies_active_interpreter(self):
        with patch(
            "services.accessibility_pipeline.scanner._validate_start_url"
        ):
            with patch.dict("sys.modules", {"selenium": None}):
                with self.assertRaises(AccessibilityScanError) as raised:
                    scan_accessibility_website("https://example.test/", "reports")

        self.assertIn("selenium", str(raised.exception))
        self.assertIn(sys.executable, str(raised.exception))

    def test_report_contains_annotated_screenshot_and_findings(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            screenshot = Path(temp_dir, "page_1.png")
            screenshot.write_bytes(b"source-image")
            annotated = Path(temp_dir, "annotated_page_1.png")
            annotated.write_bytes(b"annotated-image")
            driver = _FakeDriver()

            with (
                patch(
                    "services.accessibility_pipeline.scanner._validate_start_url"
                ),
                patch(
                    "selenium.webdriver.Chrome",
                    return_value=driver,
                ) as chrome,
                patch(
                    "services.accessibility_pipeline.crawler.autonomous_crawler.crawl_website",
                    return_value=[
                        "https://example.test/",
                        "https://example.test/child",
                    ],
                ),
                patch(
                    "services.accessibility_pipeline.selenium_runner.capture.capture",
                    side_effect=[
                        [str(screenshot)],
                        WebDriverException("ERR_CONNECTION_CLOSED"),
                    ],
                ),
                patch(
                    "services.accessibility_pipeline.detector.ui_detector.detect",
                    return_value={
                        "detections": [],
                        "annotated_image": str(annotated),
                    },
                ),
                patch(
                    "services.accessibility_pipeline.checks.engine.validate",
                    return_value={"score": 90, "issues": []},
                ),
                patch(
                    "services.accessibility_pipeline.checks.html_analyzer.analyze_html",
                    return_value=[{"issue": "Missing alt attribute"}],
                ),
                patch(
                    "services.accessibility_pipeline.checks.axe_checker.run_axe",
                    return_value=[],
                ),
                patch(
                    "services.accessibility_pipeline.checks.contrast_checker.check_contrast",
                    return_value=[],
                ),
                patch(
                    "services.accessibility_pipeline.checks.ocr_checker.extract_text",
                    return_value="sample page text",
                ),
            ):
                report_path = scan_accessibility_website(
                    "https://example.test/",
                    Path(temp_dir, "reports"),
                )

                chrome_options = chrome.call_args.kwargs["options"]
                self.assertIn(
                    "--disable-dev-shm-usage",
                    chrome_options.arguments,
                )

            report_html = Path(report_path).read_text(encoding="utf-8")
            self.assertIn("Accessibility Score: 90/100", report_html)
            self.assertIn("Missing alt attribute", report_html)
            self.assertIn("Annotated Screenshot", report_html)
            self.assertIn("data:image/png;base64,", report_html)
            self.assertIn("sample page text", report_html)
            self.assertIn("https://example.test/child", report_html)
            self.assertIn(
                "Browser navigation failed: ERR_CONNECTION_CLOSED",
                report_html,
            )
            self.assertLess(
                report_html.index("Accessibility Issues"),
                report_html.index("Annotated Screenshot"),
            )
            self.assertIn("max-height: 65vh", report_html)
