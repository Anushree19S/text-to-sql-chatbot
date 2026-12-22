
from openai import APIConnectionError, APIError, APITimeoutError, RateLimitError

from text_to_sql_chatbot.sql_generator import SQLGenerator
from text_to_sql_chatbot.sql_executor import execute_sql


class TextToSQLChatbot:

    def __init__(self):
        self.generator = SQLGenerator()
        self.max_retries = 1

    @staticmethod
    def _api_error_response(
        question: str,
        error: APIError,
        sql: str | None = None,
        retry_attempted: bool = False
    ) -> dict:
        if isinstance(error, RateLimitError):
            message = "The Groq API rate limit was reached. Please try again shortly."
            error_type = "rate_limit_error"
        elif isinstance(error, APITimeoutError):
            message = "The request to Groq timed out. Please try again."
            error_type = "timeout_error"
        elif isinstance(error, APIConnectionError):
            message = "Could not connect to the Groq API. Please try again."
            error_type = "connection_error"
        else:
            message = "The Groq API request failed. Please try again later."
            error_type = "api_error"

        return {
            "question": question,
            "sql": sql,
            "results": [],
            "message": message,
            "retry_attempted": retry_attempted,
            "error_type": error_type
        }

    def ask(self, question: str) -> dict:
        """
        Generate SQL, execute it and retry once if execution fails.
        Handle Groq API errors without crashing the chatbot.
        """

        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

        try:
            sql_query = self.generator.generate_sql(question)

        except APIError as error:
            return self._api_error_response(question, error)

        if sql_query.strip().upper() == "CANNOT_ANSWER":
            return {
                "question": question,
                "sql": None,
                "results": [],
                "message": (
                    "I cannot answer this question using "
                    "the available database."
                ),
                "retry_attempted": False,
                "error_type": None
            }

        for attempt in range(self.max_retries + 1):

            try:
                results = execute_sql(sql_query)

                return {
                    "question": question,
                    "sql": sql_query,
                    "results": results,
                    "message": None,
                    "retry_attempted": attempt > 0,
                    "error_type": None
                }

            except (ValueError, RuntimeError) as error:

                if attempt >= self.max_retries:
                    return {
                        "question": question,
                        "sql": sql_query,
                        "results": [],
                        "message": str(error),
                        "retry_attempted": attempt > 0,
                        "error_type": "sql_error"
                    }

                try:
                    corrected_sql = self.generator.generate_sql(
                        question=question,
                        previous_sql=sql_query,
                        error_message=str(error)
                    )

                except APIError as api_error:
                    return self._api_error_response(
                        question,
                        api_error,
                        sql=sql_query,
                        retry_attempted=True
                    )

                sql_query = corrected_sql

                if sql_query.strip().upper() == "CANNOT_ANSWER":
                    return {
                        "question": question,
                        "sql": None,
                        "results": [],
                        "message": (
                            "I cannot answer this question using "
                            "the available database."
                        ),
                        "retry_attempted": True,
                        "error_type": None
                    }

        return {
            "question": question,
            "sql": sql_query,
            "results": [],
            "message": "Unable to execute the query.",
            "retry_attempted": True,
            "error_type": "sql_error"
        }
