
import sqlite3

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

from text_to_sql_chatbot.database import DB_PATH


def validate_sql(sql_query: str) -> str:
    """
    Validate that the generated SQL contains exactly one
    read-only SELECT query.
    """

    if not sql_query or not sql_query.strip():
        raise ValueError("SQL query cannot be empty.")

    try:
        parsed_queries = sqlglot.parse(sql_query, read="sqlite")
    except ParseError as error:
        raise ValueError(f"Invalid SQL syntax: {error}") from error

    # Remove empty entries caused by trailing semicolons.
    parsed_queries = [
        query for query in parsed_queries
        if query is not None
    ]

    # Allow exactly one SQL statement.
    if len(parsed_queries) != 1:
        raise ValueError("Only one SQL statement is allowed.")

    parsed_query = parsed_queries[0]

    # Allow SELECT and SELECT-based queries such as UNION.
    allowed_query_types = (
        exp.Select,
        exp.Union,
        exp.Intersect,
        exp.Except,
    )

    if not isinstance(parsed_query, allowed_query_types):
        raise ValueError("Only SELECT queries are allowed.")

    return sql_query.strip()


def execute_sql(sql_query: str) -> list[dict]:
    """
    Validate and execute a read-only SQL query.
    Return the results as a list of dictionaries.
    """

    validated_query = validate_sql(sql_query)

    # Open SQLite in read-only mode.
    database_uri = f"{DB_PATH.resolve().as_uri()}?mode=ro"

    try:
        with sqlite3.connect(
            database_uri,
            uri=True,
            timeout=10
        ) as connection:

            connection.row_factory = sqlite3.Row

            cursor = connection.execute(validated_query)

            results = [
                dict(row)
                for row in cursor.fetchall()
            ]

            return results

    except sqlite3.Error as error:
        raise RuntimeError(
            f"Database execution failed: {error}"
        ) from error
