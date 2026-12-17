
import sqlite3
from pathlib import Path

# Resolve database path relative to the project root
BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH = BASE_DIR / "data" / "ecommerce.db"


print("Project directory:", BASE_DIR)
print("Database path:", DB_PATH)
print("Database exists:", DB_PATH.exists())

def get_connection():
    """
    Establish a connection to the SQLite database.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_tables():
    """
    Retrieve all user-defined tables from the database.
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name NOT LIKE 'sqlite_%'
        ORDER BY name;
    """)

    tables = [row[0] for row in cursor.fetchall()]
    conn.close()

    return tables


def get_schema():
    """
    Retrieve column information for every table.
    """
    conn = get_connection()
    cursor = conn.cursor()

    schema = {}

    tables = get_tables()

    for table in tables:

        cursor.execute(f'PRAGMA table_info("{table}")')
        columns = cursor.fetchall()

        schema[table] = []

        for column in columns:

            column_name = column[1]
            data_type = column[2]
            is_primary_key = bool(column[5])

            schema[table].append({
                "column": column_name,
                "type": data_type,
                "primary_key": is_primary_key
            })

    conn.close()

    return schema


def get_foreign_keys():
    """
    Retrieve foreign key relationships between tables.
    """
    conn = get_connection()
    cursor = conn.cursor()

    relationships = []

    for table in get_tables():

        cursor.execute(f'PRAGMA foreign_key_list("{table}")')

        foreign_keys = cursor.fetchall()

        for fk in foreign_keys:

            relationships.append({
                "from_table": table,
                "from_column": fk[3],
                "to_table": fk[2],
                "to_column": fk[4]
            })

    conn.close()

    return relationships


def get_schema_description():
    """
    Convert database schema into a readable text description.
    This will later be passed to the LLM.
    """

    schema = get_schema()
    relationships = get_foreign_keys()

    description = "DATABASE SCHEMA:\n\n"

    for table, columns in schema.items():

        description += f"Table: {table}\n"

        for column in columns:

            description += (
                f"- {column['column']} "
                f"({column['type']})"
            )

            if column["primary_key"]:
                description += " PRIMARY KEY"

            description += "\n"

        description += "\n"

    description += "TABLE RELATIONSHIPS:\n"

    for relationship in relationships:

        description += (
            f"- {relationship['from_table']}."
            f"{relationship['from_column']} -> "
            f"{relationship['to_table']}."
            f"{relationship['to_column']}\n"
        )

    return description
