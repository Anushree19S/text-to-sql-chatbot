import unittest
from unittest.mock import Mock, patch, sentinel

from openai import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    RateLimitError,
)

from text_to_sql_chatbot.chatbot import TextToSQLChatbot
from text_to_sql_chatbot.sql_generator import SQLGenerator


class GroqGeneratorTests(unittest.TestCase):

    def test_uses_groq_chat_completions_and_cleans_sql(self):
        with (
            patch(
                "text_to_sql_chatbot.sql_generator.os.getenv",
                side_effect=lambda name: (
                    sentinel.groq_api_key
                    if name == "GROQ_API_KEY"
                    else "test-model"
                ),
            ),
            patch(
                "text_to_sql_chatbot.sql_generator.get_schema_description",
                return_value="CREATE TABLE customers (id INTEGER);",
            ),
            patch("text_to_sql_chatbot.sql_generator.OpenAI") as openai_client,
        ):
            client = Mock()
            client.chat.completions.create.return_value.choices = [
                Mock(message=Mock(content="```sql\nSELECT id FROM customers;\n```"))
            ]
            openai_client.return_value = client

            generator = SQLGenerator()
            result = generator.generate_sql("Show customer IDs")

        self.assertEqual(result, "SELECT id FROM customers;")
        openai_client.assert_called_once_with(
            api_key=sentinel.groq_api_key,
            base_url="https://api.groq.com/openai/v1",
            max_retries=0,
        )
        call = client.chat.completions.create.call_args.kwargs
        self.assertEqual(call["model"], "test-model")
        self.assertEqual(call["messages"][0]["role"], "user")
        self.assertIn("CREATE TABLE customers", call["messages"][0]["content"])

    def test_retries_temporary_server_errors(self):
        server_error = APIStatusError.__new__(APIStatusError)
        Exception.__init__(server_error, "temporary server error")
        server_error.status_code = 503

        client = Mock()
        client.chat.completions.create.side_effect = [
            server_error,
            Mock(),
        ]
        generator = SQLGenerator.__new__(SQLGenerator)
        generator.client = client
        generator.model = "test-model"

        with patch("text_to_sql_chatbot.sql_generator.time.sleep"):
            response = generator.generate_with_retry("prompt")

        self.assertIsNotNone(response)
        self.assertEqual(client.chat.completions.create.call_count, 2)

    def test_correction_prompt_includes_failed_sql_and_error(self):
        generator = SQLGenerator.__new__(SQLGenerator)

        prompt = generator.build_prompt(
            question="Show customer IDs",
            schema="CREATE TABLE customers (id INTEGER);",
            previous_sql="SELECT missing FROM customers;",
            error_message="no such column: missing",
        )

        self.assertIn("SELECT missing FROM customers;", prompt)
        self.assertIn("no such column: missing", prompt)


class GroqChatbotErrorTests(unittest.TestCase):

    @staticmethod
    def _api_error(error_class, message):
        error = error_class.__new__(error_class)
        Exception.__init__(error, message)
        return error

    def test_api_rate_limit_timeout_and_other_errors_are_distinguished(self):
        cases = (
            (RateLimitError, "rate_limit_error"),
            (APITimeoutError, "timeout_error"),
            (APIConnectionError, "connection_error"),
            (APIError, "api_error"),
        )

        for error_class, expected_type in cases:
            with self.subTest(error=error_class.__name__):
                chatbot = TextToSQLChatbot.__new__(TextToSQLChatbot)
                chatbot.generator = Mock()
                chatbot.generator.generate_sql.side_effect = self._api_error(
                    error_class,
                    "mock API failure",
                )

                response = chatbot.ask("Show customer IDs")

                self.assertEqual(response["error_type"], expected_type)
                self.assertEqual(response["results"], [])
                self.assertNotIn("mock API failure", response["message"])

    def test_sql_error_triggers_correction_with_previous_sql_and_error(self):
        chatbot = TextToSQLChatbot.__new__(TextToSQLChatbot)
        chatbot.generator = Mock()
        chatbot.max_retries = 1
        chatbot.generator.generate_sql.side_effect = [
            "SELECT missing FROM customers;",
            "SELECT id FROM customers;",
        ]

        with patch(
            "text_to_sql_chatbot.chatbot.execute_sql",
            side_effect=[
                ValueError("no such column: missing"),
                [{"id": 1}],
            ],
        ):
            response = chatbot.ask("Show customer IDs")

        self.assertIsNone(response["message"])
        self.assertTrue(response["retry_attempted"])
        self.assertEqual(response["results"], [{"id": 1}])
        correction_args = chatbot.generator.generate_sql.call_args_list[1].kwargs
        self.assertEqual(
            correction_args["previous_sql"],
            "SELECT missing FROM customers;",
        )
        self.assertEqual(
            correction_args["error_message"],
            "no such column: missing",
        )

    def test_exhausted_sql_correction_is_reported_as_sql_error(self):
        chatbot = TextToSQLChatbot.__new__(TextToSQLChatbot)
        chatbot.generator = Mock()
        chatbot.max_retries = 1
        chatbot.generator.generate_sql.return_value = "SELECT missing FROM customers;"

        with patch(
            "text_to_sql_chatbot.chatbot.execute_sql",
            side_effect=ValueError("no such column: missing"),
        ):
            response = chatbot.ask("Show customer IDs")

        self.assertEqual(response["error_type"], "sql_error")
        self.assertEqual(response["message"], "no such column: missing")


if __name__ == "__main__":
    unittest.main()
