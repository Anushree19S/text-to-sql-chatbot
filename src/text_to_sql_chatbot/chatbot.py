
from text_to_sql_chatbot.sql_generator import SQLGenerator
from text_to_sql_chatbot.sql_executor import execute_sql


class TextToSQLChatbot:

    def __init__(self):
        self.generator = SQLGenerator()
        self.max_retries = 1

    def ask(self, question: str) -> dict:
        """
        Generate SQL, execute it and retry once if execution fails.
        """

        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

        # Step 1: Generate the initial SQL query
        sql_query = self.generator.generate_sql(question)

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
                "retry_attempted": False
            }

        # Step 3: Attempt execution
        for attempt in range(self.max_retries + 1):

            try:
                results = execute_sql(sql_query)

                return {
                    "question": question,
                    "sql": sql_query,
                    "results": results,
                    "message": None,
                    "retry_attempted": attempt > 0
                }

            except (ValueError, RuntimeError) as error:

                # No more retries available
                if attempt >= self.max_retries:
                    return {
                        "question": question,
                        "sql": sql_query,
                        "results": [],
                        "message": str(error),
                        "retry_attempted": attempt > 0
                    }

                # Step 4: Ask Gemini to correct the failed SQL
                sql_query = self.generator.generate_sql(
                    question=question,
                    previous_sql=sql_query,
                    error_message=str(error)
                )

                # Check whether Gemini can answer
                if sql_query.strip().upper() == "CANNOT_ANSWER":
                    return {
                        "question": question,
                        "sql": None,
                        "results": [],
                        "message": (
                            "I cannot answer this question "
                            "using the available database."
                        ),
                        "retry_attempted": True
                    }

        return {
            "question": question,
            "sql": sql_query,
            "results": [],
            "message": "Unable to execute the query.",
            "retry_attempted": True
        }
