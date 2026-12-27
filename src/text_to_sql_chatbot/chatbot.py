import re

from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    RateLimitError,
)
from text_to_sql_chatbot.conversation_handler import ConversationHandler
from text_to_sql_chatbot.database import get_schema
from text_to_sql_chatbot.intent_controller import IntentController
from text_to_sql_chatbot.sql_generator import SQLGenerator
from text_to_sql_chatbot.sql_executor import execute_sql


class TextToSQLChatbot:

    CONVERSATIONAL_INTENTS = {
        "GREETING",
        "THANKS",
        "ACKNOWLEDGEMENT",
        "GENERAL_CONVERSATION",
        "UNCLEAR",
    }

    def __init__(self):
        self.intent_controller = IntentController()
        self.conversation_handler = ConversationHandler()
        self.generator = SQLGenerator()
        self.max_retries = 1

    @staticmethod
    def _api_error_response(
        question: str,
        error: APIError,
        sql: str | None = None,
        retry_attempted: bool = False,
    ) -> dict:

        if isinstance(error, RateLimitError):
            message = (
                "The Groq API rate limit was reached. "
                "Please try again shortly."
            )
            error_type = "rate_limit_error"

        elif isinstance(error, APITimeoutError):
            message = (
                "The request to Groq timed out. Please try again."
            )
            error_type = "timeout_error"

        elif isinstance(error, APIConnectionError):
            message = (
                "Could not connect to the Groq API. Please try again."
            )
            error_type = "connection_error"

        else:
            message = (
                "The Groq API request failed. Please try again later."
            )
            error_type = "api_error"

        return {
            "question": question,
            "intent": "DATABASE_QUERY",
            "sql": sql,
            "results": [],
            "message": message,
            "retry_attempted": retry_attempted,
            "error_type": error_type,
        }

    @staticmethod
    def _previous_query_returned_no_rows(
        conversation_history=None
    ) -> bool:
        """
        Check the latest database query in the conversation.

        Returns True only when that query executed without an error
        but returned no records.
        """

        history = conversation_history or []

        for item in reversed(history):

            if (
                item.get("role") == "assistant"
                and item.get("intent") == "DATABASE_QUERY"
            ):

                return (
                    item.get("sql") is not None
                    and not item.get("results")
                    and not item.get("error_type")
                )

        return False

    @staticmethod
    def _latest_database_context(conversation_history=None) -> dict:
        """Return the latest database attempt and its paired user question.

        The latest database attempt is authoritative: a failed or empty
        attempt is never skipped in favour of an older successful query.
        Result data is reduced to metadata; row values are never included.
        """

        history = conversation_history or []

        for index in range(len(history) - 1, -1, -1):
            item = history[index]
            if not (
                item.get("role") == "assistant"
                and item.get("intent") == "DATABASE_QUERY"
            ):
                continue

            previous_question = None
            for prior_item in reversed(history[:index]):
                if prior_item.get("role") == "user":
                    previous_question = prior_item.get("content")
                    break

            sql = item.get("sql")
            results = item.get("results") or []
            if item.get("error_type") or not sql:
                status = "failed"
            elif results:
                status = "success_with_rows"
            else:
                status = "success_with_zero_rows"

            columns = list(results[0].keys()) if results else []

            return {
                "status": status,
                "previous_question": previous_question,
                "previous_sql": sql,
                "result_metadata": {
                    "row_count": len(results),
                    "columns": columns[:30],
                },
            }

        return {
            "status": "no_previous_query",
            "previous_question": None,
            "previous_sql": None,
            "result_metadata": {
                "row_count": 0,
                "columns": [],
            },
        }

    @staticmethod
    def _what_about_subject_matches_database(
        question: str,
        database_context: dict,
    ) -> bool:
        """Check whether a ``what about X`` subject is grounded in the
        previous query's referenced text columns and current database.
        """

        if database_context.get("status") not in {
            "success_with_rows", "success_with_zero_rows"
        }:
            return False

        match = re.fullmatch(
            r"\s*what\s+about\s+(.+?)\s*[?.!]*\s*",
            question,
            flags=re.IGNORECASE,
        )
        if not match:
            return False

        subject = match.group(1).strip().strip("\\\"'` ")
        if not subject or len(subject) > 100:
            return False

        previous_sql = database_context.get("previous_sql") or ""
        sql_lower = previous_sql.lower()
        schema = get_schema()

        for table, columns in schema.items():
            if not re.search(rf"(?<!\w){re.escape(table.lower())}(?!\w)", sql_lower):
                continue

            for column_info in columns:
                column = column_info.get("column", "")
                data_type = str(column_info.get("type", "")).upper()
                if not column or not re.search(
                    rf"(?<!\w){re.escape(column.lower())}(?!\w)",
                    sql_lower,
                ):
                    continue
                if not any(
                    text_type in data_type
                    for text_type in ("TEXT", "CHAR", "CLOB")
                ):
                    continue

                quoted_table = table.replace('"', '""')
                quoted_column = column.replace('"', '""')
                quoted_subject = subject.replace("'", "''")
                lookup_sql = (
                    f'SELECT 1 FROM "{quoted_table}" '
                    f'WHERE "{quoted_column}" = \'{quoted_subject}\' '
                    "COLLATE NOCASE LIMIT 1;"
                )
                try:
                    if execute_sql(lookup_sql):
                        return True
                except (ValueError, RuntimeError):
                    continue

        return False

    @staticmethod
    def _follow_up_without_context_response(status: str) -> dict:
        if status == "success_with_zero_rows":
            message = (
                "The previous query returned no records. Tell me which "
                "filter or condition you would like to change, and I can "
                "run a new query."
            )
        elif status == "failed":
            message = (
                "The previous query did not complete successfully. Please "
                "restate the query you would like me to run."
            )
        else:
            message = (
                "Which query or metric would you like to change? Please "
                "include the data you want to explore."
            )

        return {
            "intent": "UNCLEAR",
            "sql": None,
            "results": [],
            "message": message,
            "retry_attempted": False,
            "error_type": None,
        }

    def ask(
        self,
        question: str,
        conversation_history=None
    ) -> dict:

        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

        # Keep lightweight __new__-based test or embedding instances usable.
        if not hasattr(self, "intent_controller"):
            self.intent_controller = IntentController()

        intent = self.intent_controller.classify(question)
        latest_context = self._latest_database_context(
            conversation_history
        )
        is_follow_up = self.intent_controller.is_contextual_follow_up(
            question
        )

        if re.match(r"^\s*what\s+about\b", question, flags=re.IGNORECASE):
            is_follow_up = self._what_about_subject_matches_database(
                question,
                latest_context,
            )

        if is_follow_up and not str(
            latest_context.get("previous_question") or ""
        ).strip():
            response = self._follow_up_without_context_response(
                "no_previous_query"
            )
            return {"question": question, **response}

        if is_follow_up and latest_context["status"] in {
            "no_previous_query", "failed"
        }:
            response = self._follow_up_without_context_response(
                latest_context["status"]
            )
            return {"question": question, **response}

        if is_follow_up and latest_context["status"] == "success_with_zero_rows":
            if not self.intent_controller.is_filter_change_follow_up(question):
                response = self._follow_up_without_context_response(
                    "success_with_zero_rows"
                )
                return {"question": question, **response}

        if is_follow_up:
            intent = "DATABASE_QUERY"

        # --------------------------------------------------
        # OUT OF SCOPE
        # --------------------------------------------------

        if intent == "OUT_OF_SCOPE":

            return {
                "question": question,
                "intent": intent,
                "sql": None,
                "results": [],
                "message": self.intent_controller.respond(intent),
                "retry_attempted": False,
                "error_type": None,
            }

        # --------------------------------------------------
        # FOLLOW-UP AFTER AN EMPTY DATABASE RESULT
        # --------------------------------------------------

        previous_query_empty = (
            self._previous_query_returned_no_rows(
                conversation_history
            )
        )

        if (
            previous_query_empty
            and intent == "ACKNOWLEDGEMENT"
        ):

            return {
                "question": question,
                "intent": intent,
                "sql": None,
                "results": [],
                "message": (
                    "The previous query didn't find any matching "
                    "records, so there isn't data to expand or "
                    "summarise for that request. You can try a "
                    "different date range or change the filters "
                    "to look for other records."
                ),
                "retry_attempted": False,
                "error_type": None,
            }

        # --------------------------------------------------
        # CONVERSATION
        # --------------------------------------------------

        if intent in self.CONVERSATIONAL_INTENTS:

            try:

                answer = self.conversation_handler.generate_response(
                    message=question,
                    conversation_history=conversation_history,
                )

                return {
                    "question": question,
                    "intent": intent,
                    "sql": None,
                    "results": [],
                    "message": answer,
                    "retry_attempted": False,
                    "error_type": None,
                }

            except APIError:

                return {
                    "question": question,
                    "intent": intent,
                    "sql": None,
                    "results": [],
                    "message": self.intent_controller.respond(intent),
                    "retry_attempted": False,
                    "error_type": "conversation_api_error",
                }

        # --------------------------------------------------
        # DATABASE QUERY
        # --------------------------------------------------

        try:

            if is_follow_up:
                sql_query = self.generator.generate_sql(
                    question,
                    follow_up_context=latest_context,
                )
            else:
                sql_query = self.generator.generate_sql(question)

        except APIError as error:

            return self._api_error_response(
                question,
                error
            )

        if sql_query.strip().upper() == "CANNOT_ANSWER":

            return {
                "question": question,
                "intent": "DATABASE_QUERY",
                "sql": None,
                "results": [],
                "message": (
                    "I couldn't answer that using the available "
                    "database tables and columns. Try rephrasing "
                    "your question using customers, products, "
                    "orders or sales."
                ),
                "retry_attempted": False,
                "error_type": None,
            }

        # --------------------------------------------------
        # SQL EXECUTION AND AUTOMATIC CORRECTION
        # --------------------------------------------------

        for attempt in range(self.max_retries + 1):

            try:

                results = execute_sql(sql_query)

                return {
                    "question": question,
                    "intent": "DATABASE_QUERY",
                    "sql": sql_query,
                    "results": results,
                    "message": None,
                    "retry_attempted": attempt > 0,
                    "error_type": None,
                }

            except (ValueError, RuntimeError) as error:

                if attempt >= self.max_retries:

                    return {
                        "question": question,
                        "intent": "DATABASE_QUERY",
                        "sql": sql_query,
                        "results": [],
                        "message": str(error),
                        "retry_attempted": attempt > 0,
                        "error_type": "sql_error",
                    }

                try:
                    correction_arguments = {
                        "question": question,
                        "previous_sql": sql_query,
                        "error_message": str(error),
                    }
                    if is_follow_up:
                        correction_arguments["follow_up_context"] = latest_context
                    corrected_sql = self.generator.generate_sql(
                        **correction_arguments
                    )

                except APIError as api_error:

                    return self._api_error_response(
                        question,
                        api_error,
                        sql=sql_query,
                        retry_attempted=True,
                    )

                sql_query = corrected_sql

                if sql_query.strip().upper() == "CANNOT_ANSWER":

                    return {
                        "question": question,
                        "intent": "DATABASE_QUERY",
                        "sql": None,
                        "results": [],
                        "message": (
                            "I couldn't answer that using the "
                            "available database tables and columns."
                        ),
                        "retry_attempted": True,
                        "error_type": None,
                    }

        return {
            "question": question,
            "intent": "DATABASE_QUERY",
            "sql": sql_query,
            "results": [],
            "message": "Unable to execute the query.",
            "retry_attempted": True,
            "error_type": "sql_error",
        }
