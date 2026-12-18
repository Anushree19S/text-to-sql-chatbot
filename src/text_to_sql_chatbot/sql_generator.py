
import os
import re

from dotenv import load_dotenv
from google import genai

from text_to_sql_chatbot.database import get_schema_description


# Load environment variables
load_dotenv()


class SQLGenerator:
    """
    Converts natural language questions into SQLite queries
    using Google's Gemini model.
    """

    def __init__(self):

        api_key = os.getenv("GEMINI_API_KEY")
        self.model = os.getenv("GEMINI_MODEL")

        if not api_key:
            raise ValueError("Gemini API key not found!")

        if not self.model:
            raise ValueError("Gemini model not configured!")

        self.client = genai.Client(api_key=api_key)

    def build_prompt(self, question, schema):
        """
        Construct the prompt using the database schema
        and user's natural language question.
        """

        prompt = f"""
You are an expert SQLite SQL query generator.

Your task is to convert natural language questions
into valid SQLite SQL queries.

DATABASE SCHEMA:

{schema}

USER QUESTION:

{question}

INSTRUCTIONS:

1. Generate SQL compatible with SQLite.
2. Use only the tables and columns in the schema.
3. Use correct JOIN conditions.
4. Use appropriate aggregate functions when required.
5. Use GROUP BY when necessary.
6. Use ORDER BY and LIMIT when requested.
7. Generate only one SELECT statement.
8. Do not generate INSERT, UPDATE, DELETE, DROP,
   ALTER, CREATE or other modification statements.
9. Do not execute the query.
10. If the question cannot be answered using the schema,
    return exactly: CANNOT_ANSWER.
11. Return only the SQL query without explanations
    or Markdown code fences.

SQL QUERY:
"""

        return prompt

    def clean_sql(self, response):
        """
        Remove Markdown formatting from Gemini's response.
        """

        response = response.strip()

        response = re.sub(
            r"^```(?:sql)?\s*",
            "",
            response,
            flags=re.IGNORECASE
        )

        response = re.sub(
            r"\s*```$",
            "",
            response
        )

        return response.strip()

    def generate_sql(self, question):
        """
        Generate SQL from a natural language question.
        """

        if not question or not question.strip():
            raise ValueError("Question cannot be empty!")

        # Retrieve the current database schema
        schema = get_schema_description()

        # Construct the Gemini prompt
        prompt = self.build_prompt(question, schema)

        # Send request to Gemini
        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt
        )

        if not response.text:
            raise RuntimeError("Gemini returned an empty response!")

        # Clean and return generated SQL
        sql_query = self.clean_sql(response.text)

        return sql_query
