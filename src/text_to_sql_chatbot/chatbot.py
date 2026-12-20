
from text_to_sql_chatbot.sql_generator import SQLGenerator
from text_to_sql_chatbot.sql_executor import execute_sql


class TextToSQLChatbot:

    def __init__(self):
        # Initialize the Gemini SQL generator
        self.generator = SQLGenerator()

    def ask(self, question: str) -> dict:
        """
        Convert a natural-language question into SQL,
        execute it, and return the results.
        """

        # Step 1: Generate SQL using Gemini
        sql_query = self.generator.generate_sql(question)

        # Step 2: Handle questions the model cannot answer
        if sql_query.strip().upper() == "CANNOT_ANSWER":
            return {
                "question": question,
                "sql": None,
                "results": [],
                "message": "I cannot answer this question using the available database."
            }

        # Step 3: Validate and execute the generated SQL
        results = execute_sql(sql_query)

        # Step 4: Return everything to the caller
        return {
            "question": question,
            "sql": sql_query,
            "results": results,
            "message": None
        }
