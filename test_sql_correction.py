
from text_to_sql_chatbot.chatbot import TextToSQLChatbot


def main():

    chatbot = TextToSQLChatbot()

    # Deliberately create an incorrect SQL query
    incorrect_sql = """
    SELECT customer_name
    FROM customers
    ORDER BY total_spending DESC;
    """

    question = "Show me the top 5 customers by total spending."

    print("ORIGINAL INCORRECT SQL:")
    print(incorrect_sql)

    try:
        # Ask the model to correct the incorrect SQL
        corrected_sql = chatbot.generator.generate_sql(
            question=question,
            previous_sql=incorrect_sql,
            error_message="no such column: total_spending"
        )

        print("\nCORRECTED SQL:")
        print(corrected_sql)

        # Execute the corrected query through our safe executor
        from text_to_sql_chatbot.sql_executor import execute_sql

        results = execute_sql(corrected_sql)

        print("\nCORRECTED QUERY RESULTS:")

        for row in results:
            print(row)

    except Exception as error:
        print("\nERROR:")
        print(type(error).__name__, error)


if __name__ == "__main__":
    main()
