
from text_to_sql_chatbot.sql_executor import execute_sql


def main():
    query = """
SELECT * FROM customers;
DELETE FROM customers;
"""

    try:
        results = execute_sql(query)

        print("\nQUERY RESULTS:")

        for row in results:
            print(row)

    except Exception as error:
        print("\nERROR:")
        print(type(error).__name__, error)


if __name__ == "__main__":
    main()
