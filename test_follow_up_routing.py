"""Mocked tests for standalone routing and contextual SQL follow-ups."""

import unittest
from unittest.mock import Mock, patch

from text_to_sql_chatbot.chatbot import TextToSQLChatbot
from text_to_sql_chatbot.intent_controller import IntentController
from text_to_sql_chatbot.sql_generator import SQLGenerator


class CurrentBehaviourTests(unittest.TestCase):
    """Lock down standalone question classification and routing."""

    def setUp(self):
        self.controller = IntentController()

    def test_standalone_database_questions_are_classified_as_database(self):
        questions = (
            "Show me the top 5 customers by total spending.",
            "Show me customers from Galway.",
            "What are the total sales?",
            "Which city has the highest number of customers?",
        )

        for question in questions:
            with self.subTest(question=question):
                self.assertEqual(
                    self.controller.classify(question), "DATABASE_QUERY"
                )

    def test_standalone_database_question_uses_sql_generator(self):
        chatbot = TextToSQLChatbot.__new__(TextToSQLChatbot)
        chatbot.intent_controller = self.controller
        chatbot.conversation_handler = Mock()
        chatbot.generator = Mock()
        chatbot.generator.generate_sql.return_value = (
            "SELECT customer_id FROM customers;"
        )
        chatbot.max_retries = 1

        with patch(
            "text_to_sql_chatbot.chatbot.execute_sql",
            return_value=[{"customer_id": 1}],
        ):
            response = chatbot.ask("Show me customers from Galway.")

        self.assertEqual(response["intent"], "DATABASE_QUERY")
        self.assertEqual(response["results"], [{"customer_id": 1}])
        chatbot.generator.generate_sql.assert_called_once_with(
            "Show me customers from Galway."
        )
        chatbot.conversation_handler.generate_response.assert_not_called()


class ExpectedFollowUpBehaviourTests(unittest.TestCase):
    """Define expected database routing for contextual follow-ups."""

    CASES = (
        (
            "Show me the top 5 customers by total spending.",
            "Show only the top 3.",
        ),
        (
            "Show me customers from Galway.",
            "What about Dublin?",
        ),
        (
            "What are the total sales?",
            "Break it down by city.",
        ),
    )

    PREVIOUS_SQL = (
        "SELECT customer_id, SUM(total_amount) AS spending "
        "FROM customers JOIN orders USING (customer_id) "
        "GROUP BY customer_id ORDER BY spending DESC LIMIT 5;",
        "SELECT customer_name FROM customers WHERE city = 'Galway';",
        "SELECT SUM(total_amount) AS total_sales FROM orders;",
    )

    def assert_follow_up_routes_to_database(self, previous_question, follow_up):
        history = [
            {"role": "user", "content": previous_question},
            {
                "role": "assistant",
                "content": "Your query was executed successfully.",
                "sql": self.PREVIOUS_SQL[
                    next(i for i, case in enumerate(self.CASES)
                         if case == (previous_question, follow_up))
                ],
                "results": [{"metric": 10, "city": "Galway"}],
                "intent": "DATABASE_QUERY",
                "error_type": None,
            },
        ]
        chatbot = TextToSQLChatbot.__new__(TextToSQLChatbot)
        chatbot.intent_controller = IntentController()
        chatbot.conversation_handler = Mock()
        chatbot.generator = Mock()
        chatbot.generator.generate_sql.return_value = "SELECT 1;"
        chatbot.max_retries = 1

        relevance_patch = patch.object(
            TextToSQLChatbot,
            "_what_about_subject_matches_database",
            return_value=True,
        ) if follow_up.lower().startswith("what about") else patch(
            "text_to_sql_chatbot.chatbot.execute_sql",
            return_value=[{"value": 1}],
        )
        with relevance_patch, patch(
            "text_to_sql_chatbot.chatbot.execute_sql",
            return_value=[{"value": 1}],
        ):
            response = chatbot.ask(follow_up, conversation_history=history)

        self.assertEqual(response["intent"], "DATABASE_QUERY")
        chatbot.generator.generate_sql.assert_called_once()
        generation_question = chatbot.generator.generate_sql.call_args.args[0]
        generation_args = chatbot.generator.generate_sql.call_args.kwargs
        self.assertEqual(generation_question, follow_up)
        self.assertEqual(
            generation_args["follow_up_context"]["previous_question"],
            previous_question,
        )
        self.assertEqual(
            generation_args["follow_up_context"]["previous_sql"],
            self.PREVIOUS_SQL[
                next(i for i, case in enumerate(self.CASES)
                     if case == (previous_question, follow_up))
            ],
        )
        chatbot.conversation_handler.generate_response.assert_not_called()

    def test_top_three_follow_up_routes_to_database(self):
        self.assert_follow_up_routes_to_database(*self.CASES[0])

    def test_dublin_follow_up_routes_to_database(self):
        self.assert_follow_up_routes_to_database(*self.CASES[1])

    def test_city_breakdown_follow_up_routes_to_database(self):
        self.assert_follow_up_routes_to_database(*self.CASES[2])


class DatabaseHistoryContextTests(unittest.TestCase):
    def test_pairs_latest_database_response_with_its_preceding_user_question(self):
        history = [
            {"role": "user", "content": "Earlier question"},
            {
                "role": "assistant", "intent": "DATABASE_QUERY",
                "sql": "SELECT 1;", "results": [{"old": 1}],
                "error_type": None,
            },
            {"role": "user", "content": "Most recent question"},
            {
                "role": "assistant", "intent": "DATABASE_QUERY",
                "sql": "SELECT city FROM customers;",
                "results": [{"city": "Dublin"}], "error_type": None,
            },
        ]

        context = TextToSQLChatbot._latest_database_context(history)

        self.assertEqual(context["status"], "success_with_rows")
        self.assertEqual(context["previous_question"], "Most recent question")
        self.assertEqual(context["previous_sql"], "SELECT city FROM customers;")
        self.assertEqual(context["result_metadata"]["row_count"], 1)

    def test_latest_failed_attempt_does_not_fall_back_to_older_success(self):
        history = [
            {"role": "user", "content": "Successful old query"},
            {
                "role": "assistant", "intent": "DATABASE_QUERY",
                "sql": "SELECT 1;", "results": [{"value": 1}],
                "error_type": None,
            },
            {"role": "user", "content": "Failed latest query"},
            {
                "role": "assistant", "intent": "DATABASE_QUERY",
                "sql": "SELECT missing;", "results": [],
                "error_type": "sql_error",
            },
        ]

        context = TextToSQLChatbot._latest_database_context(history)

        self.assertEqual(context["status"], "failed")
        self.assertEqual(context["previous_question"], "Failed latest query")
        self.assertEqual(context["previous_sql"], "SELECT missing;")

    def test_distinguishes_empty_success_from_failure_and_no_query(self):
        empty_history = [
            {"role": "user", "content": "No match"},
            {
                "role": "assistant", "intent": "DATABASE_QUERY",
                "sql": "SELECT city FROM customers WHERE city = 'X';",
                "results": [], "error_type": None,
            },
        ]
        failed_history = [
            {"role": "user", "content": "Broken query"},
            {
                "role": "assistant", "intent": "DATABASE_QUERY",
                "sql": "SELECT missing;", "results": [],
                "error_type": "sql_error",
            },
        ]

        self.assertEqual(
            TextToSQLChatbot._latest_database_context(empty_history)["status"],
            "success_with_zero_rows",
        )
        self.assertEqual(
            TextToSQLChatbot._latest_database_context(failed_history)["status"],
            "failed",
        )
        self.assertEqual(
            TextToSQLChatbot._latest_database_context([])["status"],
            "no_previous_query",
        )

    def test_result_context_contains_metadata_without_sample_values(self):
        rows = [
            {
                "customer_name": "PRIVATE CUSTOMER NAME",
                "email": "private@example.test",
                "city": "Dublin",
            }
            for _ in range(8)
        ]
        history = [
            {"role": "user", "content": "Query"},
            {
                "role": "assistant", "intent": "DATABASE_QUERY",
                "sql": "SELECT label, value FROM sample;",
                "results": rows, "error_type": None,
            },
        ]

        metadata = TextToSQLChatbot._latest_database_context(
            history
        )["result_metadata"]

        self.assertEqual(metadata["row_count"], 8)
        self.assertEqual(
            metadata["columns"], ["customer_name", "email", "city"]
        )
        self.assertNotIn("sample_rows", metadata)
        self.assertNotIn("PRIVATE CUSTOMER NAME", str(metadata))
        self.assertNotIn("private@example.test", str(metadata))

    def test_sql_generator_context_is_optional_and_bounded_in_prompt(self):
        standalone_prompt = SQLGenerator.__new__(SQLGenerator).build_prompt(
            "What are total sales?", "orders schema"
        )
        self.assertNotIn("PREVIOUS DATABASE QUERY CONTEXT", standalone_prompt)

        prompt = SQLGenerator.__new__(SQLGenerator).build_prompt(
            "What about Dublin?",
            "customers schema",
            follow_up_context={
                "status": "success_with_rows",
                "previous_question": "Show customers from Galway",
                "previous_sql": "SELECT * FROM customers;",
                "result_metadata": {
                    "row_count": 999,
                    "columns": [f"column_{i}" for i in range(50)],
                    "sample_rows": [{
                        "customer_name": "PRIVATE CUSTOMER NAME",
                        "email": "private@example.test",
                        "value": "x" * 5000,
                    } for _ in range(8)],
                },
            },
        )

        self.assertIn("Show customers from Galway", prompt)
        self.assertIn("SELECT * FROM customers;", prompt)
        self.assertNotIn("sample_rows", prompt)
        self.assertNotIn("PRIVATE CUSTOMER NAME", prompt)
        self.assertNotIn("private@example.test", prompt)
        self.assertNotIn("x" * 1000, prompt)
        self.assertIn("Preserve its tables, joins, filters", prompt)

    def test_no_previous_query_and_failed_query_ask_for_restatement(self):
        for history, expected_status in (
            ([], "UNCLEAR"),
            (
                [
                    {"role": "user", "content": "Old successful query"},
                    {
                        "role": "assistant", "intent": "DATABASE_QUERY",
                        "sql": "SELECT 1;", "results": [{"value": 1}],
                        "error_type": None,
                    },
                    {"role": "user", "content": "Latest failed query"},
                    {
                        "role": "assistant", "intent": "DATABASE_QUERY",
                        "sql": "SELECT missing;", "results": [],
                        "error_type": "sql_error",
                    },
                ],
                "UNCLEAR",
            ),
        ):
            chatbot = TextToSQLChatbot.__new__(TextToSQLChatbot)
            chatbot.intent_controller = IntentController()
            chatbot.conversation_handler = Mock()
            chatbot.generator = Mock()
            chatbot.max_retries = 1

            response = chatbot.ask(
                "Show only the top 3.", conversation_history=history
            )

            self.assertEqual(response["intent"], expected_status)
            self.assertIsNone(response["sql"])
            chatbot.generator.generate_sql.assert_not_called()

    def test_empty_result_allows_explicit_filter_change(self):
        history = [
            {"role": "user", "content": "Show me customers from Galway."},
            {
                "role": "assistant", "intent": "DATABASE_QUERY",
                "sql": "SELECT * FROM customers WHERE city = 'Galway';",
                "results": [], "error_type": None,
            },
        ]
        chatbot = TextToSQLChatbot.__new__(TextToSQLChatbot)
        chatbot.intent_controller = IntentController()
        chatbot.conversation_handler = Mock()
        chatbot.generator = Mock()
        chatbot.generator.generate_sql.return_value = "SELECT 1;"
        chatbot.max_retries = 1

        with patch.object(
            TextToSQLChatbot,
            "_what_about_subject_matches_database",
            return_value=True,
        ), patch(
            "text_to_sql_chatbot.chatbot.execute_sql",
            return_value=[{"value": 1}],
        ):
            response = chatbot.ask(
                "What about Dublin?", conversation_history=history
            )

        self.assertEqual(response["intent"], "DATABASE_QUERY")
        context = chatbot.generator.generate_sql.call_args.kwargs[
            "follow_up_context"
        ]
        self.assertEqual(context["status"], "success_with_zero_rows")
        self.assertEqual(context["result_metadata"]["row_count"], 0)

    def test_empty_result_does_not_claim_rows_exist_for_top_n_refinement(self):
        history = [
            {"role": "user", "content": "Show top customers."},
            {
                "role": "assistant", "intent": "DATABASE_QUERY",
                "sql": "SELECT * FROM customers LIMIT 5;",
                "results": [], "error_type": None,
            },
        ]
        chatbot = TextToSQLChatbot.__new__(TextToSQLChatbot)
        chatbot.intent_controller = IntentController()
        chatbot.conversation_handler = Mock()
        chatbot.generator = Mock()
        chatbot.max_retries = 1

        response = chatbot.ask(
            "Show only the top 3.", conversation_history=history
        )

        self.assertEqual(response["intent"], "UNCLEAR")
        self.assertIn("returned no records", response["message"])
        chatbot.generator.generate_sql.assert_not_called()

    def test_what_about_subject_is_checked_against_query_schema_and_data(self):
        context = {
            "status": "success_with_rows",
            "previous_question": "Show customers from Galway",
            "previous_sql": (
                "SELECT customer_name FROM customers WHERE city = 'Galway';"
            ),
        }
        schema = {
            "customers": [
                {"column": "customer_name", "type": "TEXT"},
                {"column": "city", "type": "TEXT"},
            ],
        }

        with patch(
            "text_to_sql_chatbot.chatbot.get_schema", return_value=schema
        ), patch(
            "text_to_sql_chatbot.chatbot.execute_sql",
            side_effect=[[], [{"1": 1}]],
        ) as execute:
            relevant = TextToSQLChatbot._what_about_subject_matches_database(
                "What about Dublin?", context
            )

        self.assertTrue(relevant)
        lookup_sql = execute.call_args.args[0]
        self.assertIn('FROM "customers"', lookup_sql)
        self.assertIn('"city"', lookup_sql)
        self.assertIn("Dublin", lookup_sql)

        with patch(
            "text_to_sql_chatbot.chatbot.get_schema", return_value=schema
        ), patch(
            "text_to_sql_chatbot.chatbot.execute_sql", return_value=[]
        ):
            irrelevant = TextToSQLChatbot._what_about_subject_matches_database(
                "What about the weather?", context
            )

        self.assertFalse(irrelevant)

    def test_thanks_exchange_keeps_follow_up_paired_with_database_question(self):
        history = [
            {"role": "user", "content": "Show me customers from Galway."},
            {
                "role": "assistant", "content": "Results found.",
                "sql": "SELECT customer_name FROM customers WHERE city = 'Galway';",
                "results": [{"customer_name": "Aoife Example"}],
                "intent": "DATABASE_QUERY", "error_type": None,
            },
            {"role": "user", "content": "Thanks!"},
            {
                "role": "assistant", "content": "You're welcome!",
                "sql": None, "results": [], "intent": "THANKS",
                "error_type": None,
            },
        ]
        chatbot = TextToSQLChatbot.__new__(TextToSQLChatbot)
        chatbot.intent_controller = IntentController()
        chatbot.conversation_handler = Mock()
        chatbot.generator = Mock()
        chatbot.generator.generate_sql.return_value = "SELECT 1;"
        chatbot.max_retries = 1

        with patch.object(
            TextToSQLChatbot,
            "_what_about_subject_matches_database",
            return_value=True,
        ), patch(
            "text_to_sql_chatbot.chatbot.execute_sql",
            return_value=[{"value": 1}],
        ):
            response = chatbot.ask(
                "What about Dublin?", conversation_history=history
            )

        self.assertEqual(response["intent"], "DATABASE_QUERY")
        follow_up_context = chatbot.generator.generate_sql.call_args.kwargs[
            "follow_up_context"
        ]
        self.assertEqual(
            follow_up_context["previous_question"],
            "Show me customers from Galway.",
        )
        self.assertIn("city = 'Galway'", follow_up_context["previous_sql"])

    def test_what_about_weather_does_not_invoke_sql_generator(self):
        history = [
            {"role": "user", "content": "Show me customers from Galway."},
            {
                "role": "assistant", "content": "Results found.",
                "sql": "SELECT customer_name FROM customers WHERE city = 'Galway';",
                "results": [{"customer_name": "Aoife Example"}],
                "intent": "DATABASE_QUERY", "error_type": None,
            },
        ]
        chatbot = TextToSQLChatbot.__new__(TextToSQLChatbot)
        chatbot.intent_controller = IntentController()
        chatbot.conversation_handler = Mock()
        chatbot.generator = Mock()
        chatbot.max_retries = 1

        with patch.object(
            TextToSQLChatbot,
            "_what_about_subject_matches_database",
            return_value=False,
        ):
            response = chatbot.ask(
                "What about the weather?", conversation_history=history
            )

        self.assertNotEqual(response["intent"], "DATABASE_QUERY")
        chatbot.generator.generate_sql.assert_not_called()

    def test_missing_or_blank_previous_question_requests_clarification(self):
        for preceding_user in (None, "   "):
            history = []
            if preceding_user is not None:
                history.append({"role": "user", "content": preceding_user})
            history.append({
                "role": "assistant", "content": "Results found.",
                "sql": "SELECT customer_name FROM customers WHERE city = 'Galway';",
                "results": [{"customer_name": "Aoife Example"}],
                "intent": "DATABASE_QUERY", "error_type": None,
            })
            chatbot = TextToSQLChatbot.__new__(TextToSQLChatbot)
            chatbot.intent_controller = IntentController()
            chatbot.conversation_handler = Mock()
            chatbot.generator = Mock()
            chatbot.max_retries = 1

            with self.subTest(previous_question=preceding_user), patch.object(
                TextToSQLChatbot,
                "_what_about_subject_matches_database",
                return_value=True,
            ):
                response = chatbot.ask(
                    "What about Dublin?", conversation_history=history
                )

            self.assertEqual(response["intent"], "UNCLEAR")
            self.assertIn("Which query or metric", response["message"])
            chatbot.generator.generate_sql.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
