
import os
import json
import re
import time

from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    OpenAI,
    RateLimitError,
)

from text_to_sql_chatbot.database import get_schema_description


load_dotenv()


class SQLGenerator:

    def __init__(self):
        api_key = os.getenv("GROQ_API_KEY")
        self.model = os.getenv("GROQ_MODEL")

        if not api_key:
            raise ValueError("Groq API key is missing!")

        if not self.model:
            raise ValueError("Groq model is missing!")

        self.client = OpenAI(
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1",
            max_retries=0,
        )

    def build_prompt(
        self,
        question,
        schema,
        previous_sql=None,
        error_message=None,
        follow_up_context=None,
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

        if follow_up_context:
            raw_metadata = follow_up_context.get("result_metadata") or {}
            bounded_context = {
                "status": str(follow_up_context.get("status", "unknown"))[:40],
                "previous_question": str(
                    follow_up_context.get("previous_question") or ""
                )[:1000],
                "previous_sql": str(
                    follow_up_context.get("previous_sql") or ""
                )[:8000],
                "result_metadata": {
                    "row_count": raw_metadata.get("row_count", 0),
                    "columns": [
                        str(column)[:100]
                        for column in raw_metadata.get("columns", [])[:30]
                    ],
                },
            }
            prompt += f"""

PREVIOUS DATABASE QUERY CONTEXT (bounded):
{json.dumps(bounded_context, ensure_ascii=False)}

FOLLOW-UP RULES:
1. Treat the current user message as a change to the previous query.
2. Preserve its tables, joins, filters, conditions, and metric unless
   the user explicitly changes them.
3. Apply only the requested change. For a new location/filter, replace
   the corresponding old filter while retaining other conditions.
4. For a breakdown request, retain the previous measure and conditions,
   and add the requested dimension to the SELECT and GROUP BY clauses.
5. Result metadata contains no row values; do not invent records or
   assume any particular result values.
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
        """Remove Markdown code fences from a model response."""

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
        """Retry temporary Groq connection, timeout, and server errors."""

        max_attempts = 3

        retryable_status_codes = {500, 502, 503, 504}

        for attempt in range(max_attempts):

            try:
                print(f"Groq API request: attempt {attempt + 1}")

                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                )

                return response

            except RateLimitError:
                raise

            except (APITimeoutError, APIConnectionError):
                if attempt == max_attempts - 1:
                    raise

            except APIStatusError as error:
                if (
                    error.status_code not in retryable_status_codes
                    or attempt == max_attempts - 1
                ):
                    raise

            wait_time = 2 ** (attempt + 1)
            print(
                f"Groq request temporarily failed. "
                f"Retrying in {wait_time} seconds..."
            )
            time.sleep(wait_time)

        raise RuntimeError("Groq API request failed after all retry attempts.")

    def generate_sql(
        self,
        question,
        previous_sql=None,
        error_message=None,
        follow_up_context=None,
    ):
        """Generate SQL and optionally correct a previous query."""

        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

        schema = get_schema_description()

        prompt = self.build_prompt(
            question=question,
            schema=schema,
            previous_sql=previous_sql,
            error_message=error_message,
            follow_up_context=follow_up_context,
        )

        response = self.generate_with_retry(prompt)
        generated_sql = response.choices[0].message.content

        if not generated_sql:
            raise RuntimeError("Groq returned an empty response.")

        return self.clean_sql(generated_sql)
