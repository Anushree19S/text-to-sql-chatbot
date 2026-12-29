"""Mocked end-to-end conversation sequence tests for TextToSQLChatbot."""

import unittest
from unittest.mock import Mock, patch

from text_to_sql_chatbot.chatbot import TextToSQLChatbot


class MultiTurnConversationTests(unittest.TestCase):
    def setUp(self):
        self.chatbot = TextToSQLChatbot.__new__(TextToSQLChatbot)
        self.chatbot.conversation_handler = Mock()
        self.chatbot.conversation_handler.generate_response.return_value = (
            "You're welcome!"
        )
        self.chatbot.generator = Mock()
        self.chatbot.max_retries = 1
        self.history = []

    def ask_turn(self, question, sql_results=None):
        """Ask a turn and append the same user/assistant shape the UI stores."""
        if sql_results is None:
            sql_results = [{"value": 1}]
        with patch(
            "text_to_sql_chatbot.chatbot.execute_sql", return_value=sql_results
        ):
            response = self.chatbot.ask(
                question, conversation_history=list(self.history)
            )
        self.history.extend(
            [
                {"role": "user", "content": question},
                {
                    "role": "assistant",
                    "content": response.get("message"),
                    "sql": response.get("sql"),
                    "results": response.get("results", []),
                    "intent": response.get("intent"),
                    "error_type": response.get("error_type"),
                },
            ]
        )
        return response

    def assert_follow_up_context(self, call_index, question, previous_question, previous_sql):
        generation_call = self.chatbot.generator.generate_sql.call_args_list[call_index]
        self.assertEqual(generation_call.args, (question,))
        self.assertEqual(
            generation_call.kwargs["follow_up_context"]["previous_question"],
            previous_question,
        )
        self.assertEqual(
            generation_call.kwargs["follow_up_context"]["previous_sql"],
            previous_sql,
        )

    def test_refines_top_five_to_top_three(self):
        first_sql = "SELECT customer_id FROM customers ORDER BY spending DESC LIMIT 5;"
        self.chatbot.generator.generate_sql.side_effect = [first_sql, "SELECT customer_id FROM customers ORDER BY spending DESC LIMIT 3;"]

        first = self.ask_turn("Show me the top 5 customers by total spending.")
        second = self.ask_turn("Show only the top 3.")

        self.assertEqual(first["intent"], "DATABASE_QUERY")
        self.assertEqual(second["intent"], "DATABASE_QUERY")
        self.assert_follow_up_context(
            1,
            "Show only the top 3.",
            "Show me the top 5 customers by total spending.",
            first_sql,
        )

    def test_changes_galway_to_dublin_using_original_query_context(self):
        first_sql = "SELECT customer_name FROM customers WHERE city = 'Galway';"
        self.chatbot.generator.generate_sql.side_effect = [first_sql, "SELECT customer_name FROM customers WHERE city = 'Dublin';"]

        self.ask_turn("Show me customers from Galway.")
        with patch.object(
            TextToSQLChatbot,
            "_what_about_subject_matches_database",
            return_value=True,
        ):
            response = self.ask_turn("What about Dublin?")

        self.assertEqual(response["intent"], "DATABASE_QUERY")
        self.assert_follow_up_context(
            1,
            "What about Dublin?",
            "Show me customers from Galway.",
            first_sql,
        )

    def test_adds_city_breakdown(self):
        first_sql = "SELECT SUM(total_amount) FROM orders;"
        self.chatbot.generator.generate_sql.side_effect = [first_sql, "SELECT city, SUM(total_amount) FROM orders GROUP BY city;"]

        self.ask_turn("What are the total sales?")
        response = self.ask_turn("Break it down by city.")

        self.assertEqual(response["intent"], "DATABASE_QUERY")
        self.assert_follow_up_context(
            1, "Break it down by city.", "What are the total sales?", first_sql
        )

    def test_multiple_consecutive_follow_ups_use_latest_database_turn(self):
        sqls = [
            "SELECT customer_id FROM customers LIMIT 5;",
            "SELECT customer_id FROM customers LIMIT 3;",
            "SELECT city, COUNT(*) FROM customers GROUP BY city LIMIT 3;",
        ]
        self.chatbot.generator.generate_sql.side_effect = sqls

        self.ask_turn("Show me the top 5 customers.")
        self.ask_turn("Show only the top 3.")
        third = self.ask_turn("Break it down by city.")

        self.assertEqual(third["intent"], "DATABASE_QUERY")
        self.assert_follow_up_context(
            2, "Break it down by city.", "Show only the top 3.", sqls[1]
        )

    def test_thanks_interruptions_do_not_replace_database_context(self):
        original_sql = "SELECT customer_name FROM customers WHERE city = 'Galway';"
        self.chatbot.generator.generate_sql.side_effect = [
            original_sql,
            "SELECT customer_name FROM customers WHERE city = 'Dublin';",
        ]
        self.ask_turn("Show me customers from Galway.")
        thanks = self.ask_turn("Thanks!")
        self.assertEqual(thanks["intent"], "THANKS")
        self.assertEqual(self.chatbot.generator.generate_sql.call_count, 1)

        with patch.object(
            TextToSQLChatbot,
            "_what_about_subject_matches_database",
            return_value=True,
        ):
            response = self.ask_turn("What about Dublin?")

        self.assertEqual(response["intent"], "DATABASE_QUERY")
        self.assert_follow_up_context(
            1,
            "What about Dublin?",
            "Show me customers from Galway.",
            original_sql,
        )

    def test_weather_question_is_an_interruption_and_later_follow_up_works(self):
        original_sql = "SELECT customer_name FROM customers WHERE city = 'Galway';"
        self.chatbot.generator.generate_sql.side_effect = [
            original_sql,
            "SELECT customer_name FROM customers WHERE city = 'Dublin';",
        ]
        self.ask_turn("Show me customers from Galway.")
        weather = self.ask_turn("What is the weather today?")
        self.assertEqual(weather["intent"], "OUT_OF_SCOPE")
        self.assertEqual(self.chatbot.generator.generate_sql.call_count, 1)

        with patch.object(
            TextToSQLChatbot,
            "_what_about_subject_matches_database",
            return_value=True,
        ):
            follow_up = self.ask_turn("What about Dublin?")

        self.assertEqual(follow_up["intent"], "DATABASE_QUERY")
        self.assert_follow_up_context(
            1,
            "What about Dublin?",
            "Show me customers from Galway.",
            original_sql,
        )

    def test_follow_up_without_previous_query_context_asks_for_restatement(self):
        response = self.chatbot.ask(
            "Show only the top 3.", conversation_history=[]
        )
        self.assertEqual(response["intent"], "UNCLEAR")
        self.assertIsNone(response["sql"])
        self.chatbot.generator.generate_sql.assert_not_called()

    def test_empty_previous_results_reject_unsupported_top_n_expansion(self):
        history = [
            {"role": "user", "content": "Show me the top 5 customers."},
            {
                "role": "assistant",
                "intent": "DATABASE_QUERY",
                "sql": "SELECT customer_id FROM customers LIMIT 5;",
                "results": [],
                "error_type": None,
            },
        ]
        response = self.chatbot.ask("Show only the top 3.", history)
        self.assertEqual(response["intent"], "UNCLEAR")
        self.assertIn("returned no records", response["message"])
        self.chatbot.generator.generate_sql.assert_not_called()

    def test_failed_previous_sql_execution_requires_restatement(self):
        history = [
            {"role": "user", "content": "Show customers from Galway."},
            {
                "role": "assistant",
                "intent": "DATABASE_QUERY",
                "sql": "SELECT missing_column FROM customers;",
                "results": [],
                "error_type": "sql_error",
            },
        ]
        response = self.chatbot.ask("Show only the top 3.", history)
        self.assertEqual(response["intent"], "UNCLEAR")
        self.assertIn("did not complete successfully", response["message"])
        self.chatbot.generator.generate_sql.assert_not_called()

    def test_standalone_database_question_uses_generator_without_context(self):
        self.chatbot.generator.generate_sql.return_value = "SELECT COUNT(*) FROM customers;"
        with patch(
            "text_to_sql_chatbot.chatbot.execute_sql", return_value=[{"count": 7}]
        ):
            response = self.chatbot.ask("How many customers are there?")

        self.assertEqual(response["intent"], "DATABASE_QUERY")
        self.assertEqual(response["results"], [{"count": 7}])
        self.chatbot.generator.generate_sql.assert_called_once_with(
            "How many customers are there?"
        )

    def test_sql_correction_retries_failed_execution(self):
        bad_sql = "SELECT missing_column FROM customers;"
        fixed_sql = "SELECT customer_name FROM customers;"
        self.chatbot.generator.generate_sql.side_effect = [bad_sql, fixed_sql]
        with patch(
            "text_to_sql_chatbot.chatbot.execute_sql",
            side_effect=[ValueError("no such column: missing_column"), [{"customer_name": "A"}]],
        ):
            response = self.chatbot.ask("Show customer names.")

        self.assertEqual(response["sql"], fixed_sql)
        self.assertTrue(response["retry_attempted"])
        self.assertEqual(response["results"], [{"customer_name": "A"}])
        self.assertEqual(self.chatbot.generator.generate_sql.call_count, 2)
        self.assertEqual(
            self.chatbot.generator.generate_sql.call_args_list[1].kwargs,
            {
                "question": "Show customer names.",
                "previous_sql": bad_sql,
                "error_message": "no such column: missing_column",
            },
        )


if __name__ == "__main__":
    unittest.main()
