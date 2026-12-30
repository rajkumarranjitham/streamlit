import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from services.chatbot import (
    ChatbotConfigurationError,
    ChatbotDependencyError,
    get_response,
)


class ChatbotServiceTests(unittest.TestCase):
    def test_service_sends_conversation_history_to_openai(self):
        messages = [
            {"role": "user", "content": "First question"},
            {"role": "assistant", "content": "First answer"},
            {"role": "user", "content": "Follow-up"},
        ]
        openai_client = Mock()
        completions = openai_client.return_value.chat.completions
        completions.create.return_value = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="Next answer")
                )
            ]
        )
        fake_openai = SimpleNamespace(OpenAI=openai_client, OpenAIError=Exception)

        with patch.dict("sys.modules", {"openai": fake_openai}):
            with patch("services.chatbot.OPENAI_API_KEY", "test-key"):
                result = get_response(messages)

        self.assertEqual(result, "Next answer")
        openai_client.assert_called_once_with(api_key="test-key")
        self.assertEqual(
            completions.create.call_args.kwargs["messages"],
            [
                {
                    "role": "system",
                    "content": "Answer the user's questions helpfully and clearly.",
                },
                *messages,
            ],
        )

    def test_service_reports_missing_api_key(self):
        with patch("services.chatbot.OPENAI_API_KEY", None):
            with self.assertRaises(ChatbotConfigurationError):
                get_response([])

    def test_service_reports_missing_openai_package(self):
        with patch("services.chatbot.OPENAI_API_KEY", "test-key"):
            with patch.dict("sys.modules", {"openai": None}):
                with self.assertRaises(ChatbotDependencyError):
                    get_response([])
