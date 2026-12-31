import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.accessibility_pipeline.selenium_runner.capture import capture


class AccessibilityCaptureTests(unittest.TestCase):
    def test_capture_waits_for_rendered_content_before_screenshot(self):
        class LoadingDriver:
            current_url = "https://example.test/"

            def __init__(self):
                self.content_states = iter([False, True])
                self.screenshot_count = 0

            def set_page_load_timeout(self, _timeout):
                pass

            def get(self, _url):
                pass

            def execute_script(self, script, *_args):
                if "document.body.innerText.trim()" in script:
                    return next(self.content_states)
                if "document.body ?" in script:
                    return "Example page"
                if "document.querySelector" in script:
                    return False
                if "document.body.scrollHeight" in script:
                    return 800
                if "window.innerHeight" in script:
                    return 800
                return None

            def save_screenshot(self, path):
                self.screenshot_count += 1
                Path(path).write_bytes(b"screenshot")
                return True

        driver = LoadingDriver()
        with tempfile.TemporaryDirectory() as temp_dir:
            output_file = Path(temp_dir, "page.png")
            with patch(
                "services.accessibility_pipeline.selenium_runner.capture.time.sleep"
            ):
                screenshots = capture(
                    driver,
                    "https://example.test/",
                    output_file,
                )

            self.assertEqual(driver.screenshot_count, 1)
            self.assertEqual(len(screenshots), 1)
            self.assertTrue(Path(screenshots[0]).is_file())


if __name__ == "__main__":
    unittest.main()
