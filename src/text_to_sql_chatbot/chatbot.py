
from google.genai.errors import APIError

from text_to_sql_chatbot.sql_generator import SQLGenerator
from text_to_sql_chatbot.sql_executor import execute_sql


class TextToSQLChatbot:

    def __init__(self):
        self.generator = SQLGenerator()
        self.max_retries = 1

    def ask(self, question: str) -> dict:
        """
        Generate SQL, execute it and retry once if execution fails.
        Handle Gemini API errors without crashing the chatbot.
        """

        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

        # Step 1: Generate the initial SQL query
        try:
            sql_query = self.generator.generate_sql(question)

        except APIError as error:
            return {
                "question": question,
                "sql": None,
                "results": [],
                "message": (
                    "Gemini API is temporarily unavailable. "
                    "Please try again later. "
                    f"Details: {error}"
                ),
                "retry_attempted": False,
                "error_type": "api_error"
            }

        # Step 2: Check if the question can be answered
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

        # Step 3: Attempt SQL execution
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

                # No more SQL correction attempts available
                if attempt >= self.max_retries:
                    return {
                        "question": question,
                        "sql": sql_query,
                        "results": [],
                        "message": str(error),
                        "retry_attempted": attempt > 0,
                        "error_type": "sql_error"
                    }

                # Step 4: Ask Gemini to correct the failed SQL
                try:
                    corrected_sql = self.generator.generate_sql(
                        question=question,
                        previous_sql=sql_query,
                        error_message=str(error)
                    )

                except APIError as api_error:
                    return {
                        "question": question,
                        "sql": sql_query,
                        "results": [],
                        "message": (
                            "Gemini API became unavailable while "
                            "correcting the SQL. Please try again later. "
                            f"Details: {api_error}"
                        ),
                        "retry_attempted": True,
                        "error_type": "api_error"
                    }

                sql_query = corrected_sql

                # Step 5: Check whether Gemini can answer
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
