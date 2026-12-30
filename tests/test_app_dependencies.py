import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class StreamlitAppTests(unittest.TestCase):
    def run_app(self, page="Defect prediction"):
        app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
        if page != "Defect prediction":
            app.radio[0].set_value(page).run()
        self.assertEqual(len(app.exception), 0)
        return app

    def test_prediction_page_has_all_project_metrics(self):
        app = self.run_app()

        self.assertEqual(
            [field.label for field in app.number_input],
            [
                "Lines of Code",
                "Cyclomatic Complexity",
                "Developer Experience (Years)",
                "Number of Developers",
                "Past Defects",
                "Static Analysis Warnings",
            ],
        )

    def test_prediction_form_returns_a_result(self):
        app = self.run_app()
        app.button[0].click().run()

        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.success) + len(app.warning), 1)

    def test_accessibility_and_chat_pages_render_without_submitting(self):
        accessibility = self.run_app("Accessibility scanner")
        self.assertEqual(accessibility.text_input[0].label, "Website URL")
        self.assertEqual(accessibility.button[0].label, "Start Scan")

        chatbot = self.run_app("Chatbot")
        self.assertEqual(len(chatbot.chat_input), 1)
        self.assertIn(
            "Ask a question and continue the conversation here.",
            [element.value for element in chatbot.markdown],
        )
