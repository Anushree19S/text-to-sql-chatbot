
from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    RateLimitError,
)

from text_to_sql_chatbot.conversation_handler import ConversationHandler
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

    def ask(
        self,
        question: str,
        conversation_history=None
    ) -> dict:

        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

        intent = self.intent_controller.classify(question)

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

                    corrected_sql = self.generator.generate_sql(
                        question=question,
                        previous_sql=sql_query,
                        error_message=str(error),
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
