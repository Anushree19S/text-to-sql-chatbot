"""Opt-in integration tests that use the configured Groq model and SQLite DB.

Run only when explicitly enabled:

    RUN_LIVE_GROQ_TESTS=1 PYTHONPATH=src .venv/bin/python -m unittest -v groq_live_integration

This module intentionally does not match unittest's default ``test*.py``
discovery pattern. Database reads go through the project's read-only executor.
"""

import math
import os
import unittest
from unittest.mock import patch

from text_to_sql_chatbot.chatbot import TextToSQLChatbot
from text_to_sql_chatbot.sql_executor import execute_sql, validate_sql


TOP_FIVE_BASELINE = """
SELECT customer_id, SUM(total_amount) AS spending
FROM orders
GROUP BY customer_id
ORDER BY spending DESC, customer_id
LIMIT 5;
"""

GALWAY_BASELINE = """
SELECT customer_id, customer_name
FROM customers
WHERE city = 'Galway'
ORDER BY customer_id;
"""

DUBLIN_BASELINE = """
SELECT customer_id, customer_name
FROM customers
WHERE city = 'Dublin'
ORDER BY customer_id;
"""

CITY_SALES_BASELINE = """
SELECT c.city, SUM(o.total_amount) AS sales
FROM orders AS o
JOIN customers AS c ON c.customer_id = o.customer_id
GROUP BY c.city
ORDER BY c.city;
"""


def normalized_key(row, wanted):
    """Find a result key without assuming the model's alias spelling."""
    keys = {str(key).lower(): key for key in row}
    for candidate in wanted:
        if candidate in keys:
            return keys[candidate]
    return None


def customer_identity_set(rows):
    if not rows:
        return set()
    id_key = normalized_key(rows[0], ("customer_id", "id"))
    if id_key is None:
        raise AssertionError("Customer query must return customer IDs.")
    return {row[id_key] for row in rows}


def city_sales_map(rows):
    result = {}
    for row in rows:
        city_key = normalized_key(row, ("city",))
        sales_key = normalized_key(
            row, ("sales", "total_sales", "total_amount", "revenue")
        )
        if city_key is None or sales_key is None:
            raise AssertionError(f"City sales row has unexpected columns: {list(row)}")
        result[row[city_key]] = float(row[sales_key] or 0)
    return result


class LiveGroqIntegrationTests(unittest.TestCase):
    """Real-model conversation checks; skipped unless explicitly enabled."""

    @classmethod
    def setUpClass(cls):
        if os.getenv("RUN_LIVE_GROQ_TESTS") != "1":
            raise unittest.SkipTest(
                "Set RUN_LIVE_GROQ_TESTS=1 to run live Groq integration tests."
            )
        cls.chatbot = TextToSQLChatbot()
        cls.chatbot.max_retries = 1

    def setUp(self):
        self.history = []

    def ask_and_record(self, question):
        response = self.chatbot.ask(
            question, conversation_history=list(self.history)
        )
        if response.get("sql"):
            validate_sql(response["sql"])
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

    def require_successful_query(self, response):
        self.assertEqual(response.get("intent"), "DATABASE_QUERY")
        self.assertIsNotNone(response.get("sql"), response.get("message"))
        self.assertIsNone(response.get("error_type"), response.get("message"))

    def report(self, label, responses):
        print(f"\n[LIVE SQL] {label}")
        for index, response in enumerate(responses, start=1):
            print(f"Turn {index} question: {response['question']}")
            print(f"Turn {index} SQL:\n{response.get('sql')}")
            rows = response.get("results", [])
            print(f"Turn {index} result summary: {len(rows)} row(s)")
            if rows:
                summary_fields = {
                    "customer_id", "city", "spending", "total_spending",
                    "total_spent", "total_sales", "sales", "total_amount",
                    "revenue",
                }
                safe_rows = [
                    {
                        key: value
                        for key, value in row.items()
                        if str(key).lower() in summary_fields
                    }
                    for row in rows
                ]
                print(f"Turn {index} result values: {safe_rows}")

    def test_top_five_customers_then_top_three_matches_baseline(self):
        baseline = execute_sql(TOP_FIVE_BASELINE)
        self.assertEqual(len(baseline), 5, "Database baseline must have five rows")

        first = self.ask_and_record(
            "Show me the top 5 customers by total spending."
        )
        self.require_successful_query(first)
        second = self.ask_and_record("Show only the top 3.")
        self.require_successful_query(second)
        self.report("top five to top three", [first, second])

        self.assertLessEqual(len(second["results"]), 3)
        actual_ids = customer_identity_set(second["results"])
        expected_ids = customer_identity_set(baseline[:3])
        self.assertEqual(actual_ids, expected_ids)

        actual_rows = second["results"]
        expected_by_id = {row["customer_id"]: float(row["spending"]) for row in baseline[:3]}
        for row in actual_rows:
            id_key = normalized_key(row, ("customer_id", "id"))
            spending_key = normalized_key(
                row, ("spending", "total_spending", "total_spent", "total_amount")
            )
            self.assertIsNotNone(id_key, f"Top-three results need customer IDs: {list(row)}")
            self.assertIsNotNone(spending_key, f"Top-three results need spending: {list(row)}")
            self.assertTrue(
                math.isclose(
                    float(row[spending_key]),
                    expected_by_id[row[id_key]],
                    rel_tol=1e-9,
                    abs_tol=0.01,
                ),
                f"Spending differs for customer {row[id_key]}",
            )

    def test_galway_to_dublin_matches_city_baseline(self):
        galway_expected = execute_sql(GALWAY_BASELINE)
        dublin_expected = execute_sql(DUBLIN_BASELINE)

        first = self.ask_and_record("Show me customers from Galway.")
        self.require_successful_query(first)
        second = self.ask_and_record("What about Dublin?")
        self.require_successful_query(second)
        self.report("Galway to Dublin", [first, second])

        self.assertEqual(
            customer_identity_set(first["results"]),
            customer_identity_set(galway_expected),
        )
        self.assertEqual(
            customer_identity_set(second["results"]),
            customer_identity_set(dublin_expected),
        )
        self.assertIn("dublin", second["sql"].lower())
        self.assertNotIn("galway", second["sql"].lower())

    def test_total_sales_breakdown_matches_city_baseline(self):
        expected = city_sales_map(execute_sql(CITY_SALES_BASELINE))
        expected_total = sum(expected.values())

        first = self.ask_and_record("What are the total sales?")
        self.require_successful_query(first)
        second = self.ask_and_record("Break it down by city.")
        self.require_successful_query(second)
        self.report("total sales to city breakdown", [first, second])

        actual = city_sales_map(second["results"])
        self.assertEqual(set(actual), set(expected))
        for city, expected_amount in expected.items():
            self.assertTrue(
                math.isclose(actual[city], expected_amount, rel_tol=1e-9, abs_tol=0.01),
                f"Sales mismatch for city {city!r}",
            )
        self.assertTrue(
            math.isclose(sum(actual.values()), expected_total, rel_tol=1e-9, abs_tol=0.01),
            "City sales do not reconcile to the baseline total",
        )

    def test_consecutive_follow_ups_use_latest_successful_query_context(self):
        expected_by_city = city_sales_map(execute_sql(CITY_SALES_BASELINE))
        questions = [
            "What are the total sales?",
            "Break it down by city.",
            "What about Dublin?",
            "What about Galway?",
        ]
        responses = []

        original_generate = self.chatbot.generator.generate_sql
        with patch.object(
            self.chatbot.generator,
            "generate_sql",
            wraps=original_generate,
        ) as generate_spy, patch.object(
            self.chatbot,
            "_what_about_subject_matches_database",
            wraps=self.chatbot._what_about_subject_matches_database,
        ):
            for question in questions:
                response = self.ask_and_record(question)
                self.require_successful_query(response)
                responses.append(response)

        self.report("consecutive sales follow-ups", responses)
        self.assertEqual(generate_spy.call_count, len(questions))
        for index in range(1, len(questions)):
            generation = generate_spy.call_args_list[index]
            self.assertEqual(generation.args[0], questions[index])
            context = generation.kwargs.get("follow_up_context")
            self.assertIsNotNone(context, f"Turn {index + 1} lacked follow-up context")
            self.assertEqual(context["previous_question"], questions[index - 1])
            self.assertEqual(context["previous_sql"], responses[index - 1]["sql"])

        for response, city in zip(responses[2:], ("Dublin", "Galway")):
            self.assertIn(city.lower(), response["sql"].lower())
            self.assertNotIn(
                "dublin" if city == "Galway" else "galway",
                response["sql"].lower(),
            )
            self.assertTrue(response["results"])
            result_sales = sum(city_sales_map(response["results"]).values())
            self.assertTrue(
                math.isclose(
                    result_sales,
                    expected_by_city[city],
                    rel_tol=1e-9,
                    abs_tol=0.01,
                ),
                f"{city} follow-up sales differ from baseline",
            )

    def test_unrelated_question_does_not_generate_sql(self):
        with patch.object(
            self.chatbot.generator,
            "generate_sql",
            wraps=self.chatbot.generator.generate_sql,
        ) as generate_spy:
            response = self.chatbot.ask("What is the weather today?")

        print("\n[LIVE SQL] unrelated weather question")
        print(f"Intent: {response['intent']}")
        print(f"Generated SQL: {response.get('sql')}")
        print(f"Message: {response.get('message')}")
        self.assertEqual(response["intent"], "OUT_OF_SCOPE")
        self.assertIsNone(response.get("sql"))
        generate_spy.assert_not_called()


if __name__ == "__main__":
    unittest.main()
