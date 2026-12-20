
from text_to_sql_chatbot.chatbot import TextToSQLChatbot


def main():

    chatbot = TextToSQLChatbot()

    # Track how many times SQL generation is called
    generation_count = 0

    # Simulate Gemini's initial response and correction
    def mock_generate_sql(
        question,
        previous_sql=None,
        error_message=None
    ):
        nonlocal generation_count

        generation_count += 1

        # First attempt: deliberately incorrect SQL
        if previous_sql is None:

            print("\nGenerating initial SQL...")

            return """
            SELECT customer_name
            FROM customers
            ORDER BY total_spending DESC;
            """

        # Second attempt: corrected SQL
        print("\nSQL execution failed.")
        print("Error received:", error_message)
        print("\nGenerating corrected SQL...")

        return """
        SELECT c.customer_name,
               SUM(o.total_amount) AS total_spending
        FROM customers c
        JOIN orders o
            ON c.customer_id = o.customer_id
        GROUP BY c.customer_id, c.customer_name
        ORDER BY total_spending DESC
        LIMIT 5;
        """

    # Replace Gemini generation temporarily with our test function
    chatbot.generator.generate_sql = mock_generate_sql

    question = "Show me the top 5 customers by total spending."

    print("USER QUESTION:")
    print(question)

    # Run the actual chatbot workflow
    response = chatbot.ask(question)

    print("\nFINAL SQL:")
    print(response["sql"])

    print("\nFINAL RESULTS:")

    for row in response["results"]:
        print(row)

    print("\nRETRY INFORMATION:")
    print("Generation calls:", generation_count)
    print("Retry attempted:", response["retry_attempted"])
    print("Error message:", response["message"])

    # Verify the automatic retry worked
    assert response["message"] is None
    assert len(response["results"]) == 5
    assert response["retry_attempted"] is True
    assert generation_count == 2

    print("\nSUCCESS: Automatic SQL correction test passed!")


if __name__ == "__main__":
    main()
