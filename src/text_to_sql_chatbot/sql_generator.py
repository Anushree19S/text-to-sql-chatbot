
import os
import re
import time

from dotenv import load_dotenv
from google import genai
from google.genai.errors import APIError

from text_to_sql_chatbot.database import get_schema_description


load_dotenv()


class SQLGenerator:

    def __init__(self):
        # Load Gemini API configuration
        api_key = os.getenv("GEMINI_API_KEY")
        self.model = os.getenv("GEMINI_MODEL")

        if not api_key:
            raise ValueError("Gemini API key is missing!")

        if not self.model:
            raise ValueError("Gemini model is missing!")

        # Initialize Gemini client
        self.client = genai.Client(api_key=api_key)

    def build_prompt(
        self,
        question,
        schema,
        previous_sql=None,
        error_message=None
    ):
        """Build the SQL generation and correction prompt."""

        prompt = f"""
You are an expert SQLite SQL query generator.

DATABASE SCHEMA:
{schema}

USER QUESTION:
{question}

INSTRUCTIONS:
1. Generate SQLite-compatible SQL.
2. Use only tables and columns present in the schema.
3. Use correct JOIN conditions.
4. Use appropriate filtering and aggregation.
5. Generate only one SELECT statement.
6. Never generate INSERT, UPDATE, DELETE, DROP or other write operations.
7. If the question cannot be answered using the schema, return CANNOT_ANSWER.
8. Return only SQL without Markdown code fences.
"""

        if previous_sql and error_message:
            prompt += f"""

YOUR PREVIOUS SQL QUERY:
{previous_sql}

ERROR RECEIVED:
{error_message}

CORRECTION INSTRUCTIONS:
1. Understand why the previous query failed.
2. Correct the SQL using the provided database schema.
3. Do not repeat the same mistake.
4. Return only the corrected SQL.
"""

        return prompt

    def clean_sql(self, response):
        """Remove Markdown code fences from Gemini's response."""

        response = response.strip()

        response = re.sub(
            r"^```(?:sql)?\s*",
            "",
            response,
            flags=re.IGNORECASE
        )

        response = re.sub(r"\s*```$", "", response)

        return response.strip()

    def generate_with_retry(self, prompt):
        """Retry temporary Gemini server errors."""

        max_attempts = 3

        # Retry only temporary server errors.
        # Do not retry quota errors (429).
        retryable_errors = {500, 502, 503, 504}

        for attempt in range(max_attempts):

            try:
                print(f"Gemini API request: attempt {attempt + 1}")

                response = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt
                )

                return response

            except APIError as error:
                error_code = getattr(error, "code", None)

                if error_code == 429:
                    raise RuntimeError(
                        "Gemini API quota exceeded. "
                        "Check your Gemini API usage and try again "
                        "when your quota resets."
                    ) from error

                if error_code not in retryable_errors:
                    raise

                if attempt == max_attempts - 1:
                    raise

                wait_time = 2 ** (attempt + 1)

                print(
                    f"Gemini server temporarily unavailable. "
                    f"Retrying in {wait_time} seconds..."
                )

                time.sleep(wait_time)

        raise RuntimeError(
            "Gemini API request failed after all retry attempts."
        )

    def generate_sql(
        self,
        question,
        previous_sql=None,
        error_message=None
    ):
        """Generate SQL and optionally correct a previous query."""

        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

        schema = get_schema_description()

        prompt = self.build_prompt(
            question=question,
            schema=schema,
            previous_sql=previous_sql,
            error_message=error_message
        )

        response = self.generate_with_retry(prompt)

        if not response.text:
            raise RuntimeError("Gemini returned an empty response.")

        return self.clean_sql(response.text)
